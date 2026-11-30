"""Bounded, explainable baseline for opt-in formal selection.

Evidence is heuristic, not a factual classification or semantic verifier.
"""
import re
from copy import copy
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from hashlib import sha256
from bs4 import BeautifulSoup
from scripts.editorial_v2.b3 import features, impact_evidence, relation
from .permissions import allowed

SPORT = re.compile(r'\b(football|soccer|rugby|tennis|basketball|olympic|olympics|fifa|sport|sports|match|tournament|championship|coupe du monde|sportif)\b', re.I)
PUBLIC = re.compile(r'\b(government|parliament|policy|public|rights|racism|discrimination|corruption|culture|community rights|health|politique|droits|racisme|culturel|gouvernement|sanctions|war|guerre|protest)\b', re.I)
TRIVIAL = re.compile(r'\b(bakery|baker|boulangerie|tourist|touriste|curious|bizarre|insolite|lottery|loterie)\b', re.I)
AFRICA = re.compile(r'\b(africa|afrique|african|africain\w*|nigeria|nigerian|niger|sudan|soudan|congo|kenya|kenyan|ethiopia|éthiopie|somalia|somalie|ghana|mali|senegal|sénégal|tchad|chad|burkina|uganda|libya|libye|algeria|algérie|tunisia|tunisie|egypt|égypte|mozambique)\b', re.I)
MIDEAST = re.compile(r'\b(yemen|yémen|yemeni|houthi\w*|houthiste\w*|gaza|palestin\w*|israel\w*|israël\w*|iran\w*|iraq\w*|irak\w*|syria\w*|syrie|lebanon|liban|saudi|saoud\w*|middle east|moyen.orient|proche.orient|jordan\w*|jordanie|red sea|mer rouge)\b', re.I)
PRIORITY_REGION = re.compile(r'\b(china|chinese|chine|japan|japon|korea|corée|taiwan|taïwan|united states|états.unis|american|américain\w*|european union|union européenne|european commission|commission européenne)\b', re.I)
CULTURE = re.compile(r'\b(culture|cultural|culturel\w*|history|historical|histoire|historique|language|languages|langue|patrimoine|heritage|museum|musée|archaeology|archéologie|scientific|research|recherche|society|société|social|education|éducation|literature|littérature)\b', re.I)
NEWS = re.compile(r'\b(election|élection|president|président|government|gouvernement|minister|ministre|parliament|parlement|trade|commerce|econom\w*|économ\w*|inflation|tariff\w*|sanction\w*|conflict|conflit|security|sécurité|attack\w*|attaque\w*|treaty|traité|policy|politique|climate|climat|health|santé|industry|industrie|technology|technologie|science|war|guerre|ceasefire|truce|peace|paix|strike|frappe|humanitarian|humanitaire|rebels?|rebelles?)\b', re.I)


def make_row(source, article, index):
    text = BeautifulSoup(article.content or '', 'html.parser').get_text(' ', strip=True)
    language = (source.metadata or {}).get('epub_language')
    language = language if isinstance(language, str) and language else 'unknown'
    return {'candidate_id': sha256((source.src+'\0'+article.url+'\0'+str(index)).encode()).hexdigest(),
            'source': source.title or source.src, 'url': article.url,
            'language': language,
            'published_at': article.published_date, 'title': article.title,
            'excerpt': text[:600], 'excerpt_permitted': True,
            'article': article, 'source_obj': source}


def parse_published(value, now):
    if not value:
        return None
    try:
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
            # The application's formatted article dates are Beijing local time.
            if parsed.tzinfo is None and re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}', str(value)):
                parsed = parsed.replace(tzinfo=ZoneInfo('Asia/Shanghai'))
        except ValueError:
            parsed = parsedate_to_datetime(str(value))
        if parsed is None or parsed.tzinfo is None:
            return None
        parsed = parsed.astimezone(timezone.utc)
        return parsed if parsed <= now else None
    except (ValueError, TypeError, OverflowError):
        return None


def score(row, priorities, now=None):
    f = features(row); text = f['text']; sport = bool(SPORT.search(text)); public = bool(PUBLIC.search(text))
    importance = len(impact_evidence(row))*2 + (2 if NEWS.search(text) else 0)
    culture = bool(CULTURE.search(text))
    value = 0.35 + importance + (2 if public else 0) + (1 if culture else 0) - (1.4 if sport and not public and not culture else 0) - (2 if TRIVIAL.search(text) and not public and not culture else 0)
    # A small bounded source preference cannot turn a trivial story into a major one.
    priority = priorities.get(row['source'], 0)
    language_bonus = 0.15 if row['language'].lower().startswith(('en', 'fr')) else 0
    region_bonus = 0.25 if importance >= 2 and PRIORITY_REGION.search(text) else 0
    now = now or datetime.now(timezone.utc)
    published = parse_published(row.get('published_at'), now)
    recency = max(0, 0.5 * (1 - (now - published).total_seconds() / (7 * 86400))) if published else 0
    information = min(len(row.get('excerpt') or '') / 600, 1) * 0.4
    return value + max(-1, min(1, priority)) + language_bonus + region_bonus + recency + information, sport, importance


def select(results, priorities=None, capacity=18, now=None):
    if type(capacity) is not int or not 0 <= capacity <= 18:
        raise ValueError('invalid editorial capacity')
    priorities = priorities or {}
    now = now or datetime.now(timezone.utc)
    rows = []
    for result in results:
        if result.source.type != 'rss' or not allowed(result.source, 'rule_analysis'):
            continue
        for index, article in enumerate(result.articles):
            quality = article.metadata.get('quality', {}) if isinstance(article.metadata, dict) else {}
            if quality.get('status') in ('failed', 'rejected') or not article.title or not article.url:
                continue
            row = make_row(result.source, article, index)
            published = parse_published(row['published_at'], now)
            row['published_at'] = published.isoformat() if published else None
            row['score'], row['sport'], row['importance'] = score(row, priorities, now)
            row['text'] = features(row)['text']
            rows.append(row)
    rows.sort(key=lambda r: (-r['score'], r['candidate_id']))
    chosen = []
    def duplicate(a, b):
        # B3 relation is conservative; a clear explicit update with new content
        # stays eligible instead of being automatically merged.
        rel = relation(a, b, now)
        if rel not in ('same_item', 'same_event'): return False
        if rel == 'same_event':
            update_pattern = r'\b(update|updated|new evidence|new details|mise à jour|nouveaux éléments)\b'
            if any(re.search(update_pattern, newer['text'], re.I) and
                   len(features(newer)['words'] - features(older)['words']) >= 3
                   for newer, older in ((a, b), (b, a))):
                return False
        return True
    def add(row):
        if row not in chosen and not any(duplicate(row, old) for old in chosen): chosen.append(row)
    # A geography mention alone is insufficient: require reporting context and
    # reject ordinary sport even if a regional name is present.
    for pattern in (AFRICA, MIDEAST):
        eligible = [r for r in rows if pattern.search(r['title']) and NEWS.search(r['text'])
                    and r['importance'] >= 2 and (not r['sport'] or PUBLIC.search(r['text']))]
        for row in eligible:
            if len(chosen) >= capacity: break
            before = len(chosen)
            add(row)
            if len(chosen) > before: break
    for row in rows:
        if len(chosen) >= capacity: break
        # Do not force-fill slots with unrecognized or low-value material.
        if row['score'] > 0: add(row)
    selected = {id(row['article']) for row in chosen}
    output = []
    for result in results:
        clone = copy(result)
        clone.articles = [article for article in result.articles if id(article) in selected]
        output.append(clone)
    return output


def preselect_candidates(source, candidates, max_attempts=8, now=None):
    """Rank bounded RSS metadata only; preserve room for both regional leads."""
    from src.fetchers.base import Article
    now = now or datetime.now(timezone.utc)
    priorities = {'BBC World': 1, 'The Guardian World': 1, 'Le Monde Une': 1}
    ranked = []
    for index, candidate in enumerate(candidates[:50]):
        entry = candidate.get('_entry') or {}
        title = str(candidate.get('title') or '')
        url = str(candidate.get('url') or '')
        if not title or not url:
            continue
        summary = entry.get('summary') or entry.get('description') or ''
        article = Article(title=title, content=str(summary)[:5000], url=url,
                          published_date=candidate.get('published') or '')
        row = make_row(source, article, index)
        row['score'], row['sport'], row['importance'] = score(row, priorities, now)
        row['candidate'] = candidate
        ranked.append(row)
    ranked.sort(key=lambda row: (-row['score'], row['candidate_id']))
    selected = []
    for region in (AFRICA, MIDEAST):
        match = next((r for r in ranked if region.search(r['title']) and NEWS.search(features(r)['text'])
                      and r['importance'] >= 2 and (not r['sport'] or PUBLIC.search(features(r)['text']))), None)
        if match is not None and match not in selected and len(selected) < max_attempts:
            selected.append(match)
    for row in ranked:
        if len(selected) >= max_attempts:
            break
        if row not in selected:
            selected.append(row)
    return [row['candidate'] for row in selected]
