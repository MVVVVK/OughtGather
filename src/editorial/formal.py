"""Bounded, explainable baseline for opt-in formal selection.

Evidence is heuristic, not a factual classification or semantic verifier.
"""
import re
from copy import copy
from datetime import datetime, timezone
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
NEWS = re.compile(r'\b(election|élection|president|président|government|gouvernement|minister|ministre|parliament|parlement|trade|commerce|econom\w*|économ\w*|inflation|tariff\w*|sanction\w*|conflict|conflit|security|sécurité|attack\w*|attaque\w*|treaty|traité|policy|politique|climate|climat|health|santé|industry|industrie|technology|technologie|science|war|guerre|ceasefire|truce|peace|paix|strike|frappe|humanitarian|humanitaire|rebels?|rebelles?)\b', re.I)


def make_row(source, article, index):
    text = BeautifulSoup(article.content or '', 'html.parser').get_text(' ', strip=True)
    return {'candidate_id': sha256((source.src+'\0'+article.url+'\0'+str(index)).encode()).hexdigest(),
            'source': source.title or source.src, 'url': article.url,
            'language': (source.metadata or {}).get('epub_language', 'unknown'),
            'published_at': article.published_date, 'title': article.title,
            'excerpt': text[:600], 'excerpt_permitted': True,
            'article': article, 'source_obj': source}


def score(row, priorities):
    f = features(row); text = f['text']; sport = bool(SPORT.search(text)); public = bool(PUBLIC.search(text))
    importance = len(impact_evidence(row))*2 + (2 if NEWS.search(text) else 0)
    value = importance + (2 if public else 0) - (3 if sport and not public else 0) - (2 if TRIVIAL.search(text) and not public else 0)
    # A small bounded source preference cannot turn a trivial story into a major one.
    priority = priorities.get(row['source'], 0)
    language_bonus = 0.15 if row['language'].lower().startswith(('en', 'fr')) else 0
    region_bonus = 0.25 if importance >= 2 and PRIORITY_REGION.search(text) else 0
    return value + max(-1, min(1, priority)) + language_bonus + region_bonus, sport, importance


def select(results, priorities=None, capacity=18, now=None):
    if type(capacity) is not int or not 0 <= capacity <= 18:
        raise ValueError('invalid editorial capacity')
    priorities = priorities or {}
    rows = []
    for result in results:
        if result.source.type != 'rss' or not allowed(result.source, 'rule_analysis'):
            continue
        for index, article in enumerate(result.articles):
            quality = article.metadata.get('quality', {}) if isinstance(article.metadata, dict) else {}
            if quality.get('status') in ('failed', 'rejected') or not article.title or not article.url:
                continue
            row = make_row(result.source, article, index)
            row['score'], row['sport'], row['importance'] = score(row, priorities)
            row['text'] = features(row)['text']
            rows.append(row)
    rows.sort(key=lambda r: (-r['score'], r['candidate_id']))
    now = now or datetime.now(timezone.utc)
    chosen = []
    def duplicate(a, b):
        # B3 relation is conservative; a clear explicit update with new content
        # stays eligible instead of being automatically merged.
        rel = relation(a, b, now)
        if rel not in ('same_item', 'same_event'): return False
        if (rel == 'same_event' and re.search(r'\b(update|updated|new evidence|new details|mise à jour|nouveaux éléments)\b', a['text'], re.I)
                and len(features(a)['words'] - features(b)['words']) >= 3):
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
        if row['score'] > 0 and (row['importance'] >= 2 or PUBLIC.search(row['text'])): add(row)
    selected = {id(row['article']) for row in chosen}
    output = []
    for result in results:
        clone = copy(result)
        clone.articles = [article for article in result.articles if id(article) in selected]
        output.append(clone)
    return output
