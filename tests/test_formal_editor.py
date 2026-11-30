"""Synthetic editorial and permission regressions; no external content or calls."""
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.config import ContentSource
from src.fetchers.base import Article, FetchResult
from src.editorial.formal import select
from src.editorial.permissions import allowed, external_source_ids
from src.config import Config, TitleConfig

GRANTS = {k: True for k in ('personal_reading','automated_collection','storage','rule_analysis','full_text_extraction','local_model','external_ai')}
NOW = datetime(2026, 11, 30, 8, tzinfo=timezone.utc)


def src(name):
    return ContentSource(type='rss', src='https://example.test/'+name.replace(' ',''), title=name,
                         metadata={'permissions': dict(GRANTS), 'epub_language': 'en'})


def article(title, content, n):
    return Article(title, '<p>'+content+'</p>', f'https://example.test/{n}', metadata={'quality': {'status':'summary'}})


def flatten(results):
    return [a.title for result in results for a in result.articles]


def test_public_value_beats_bakery_and_isolated_tourist_incident():
    core, other = src('BBC World'), src('Other')
    a = [article('A tourist attacked in coastal resort', 'An isolated incident on holiday.', 'a'),
         article('Village bakery opens new shop', 'A local bakery adds a new oven.', 'b')]
    b = [article('Governments agree international trade treaty', 'The new treaty changes trade policy across several economies.', 'c'),
         article('Parliament debates inflation policy', 'The government proposes a public economic response.', 'd')]
    output = select([FetchResult(core,a), FetchResult(other,b)], {'BBC World': 1}, capacity=2, now=NOW)
    assert set(flatten(output)) == {x.title for x in b}


def test_sport_context_and_regional_floors():
    source = src('Other')
    items = [article('Ghana football championship result', 'The local team wins a match.', 'f'),
             article('Olympics racism protest changes sporting policy', 'Athletes demand rights after discrimination.', 's'),
             article('Yemen Houthi attack interrupts Red Sea trade', 'The conflict affects international shipping and security.', 'm'),
             article('Kenya parliament debates inflation policy', 'Government plans a public response to rising prices.', 'a')]
    chosen = flatten(select([FetchResult(source,items)], capacity=3, now=NOW))
    assert items[1].title in chosen and items[2].title in chosen and items[3].title in chosen
    only_sport = flatten(select([FetchResult(source, [items[0]])], capacity=1, now=NOW))
    assert not only_sport


def test_core_source_can_supply_more_than_two_and_cap_is_18():
    source = src('BBC World')
    items = [article(f'Government policy and trade treaty {i}', f'Parliament debates trade sanctions and inflation {i}.', str(i)) for i in range(22)]
    chosen = flatten(select([FetchResult(source,items)], {'BBC World': 1}, now=NOW))
    assert len(chosen) == 18


def test_unknown_permissions_deny_all_use_categories():
    source = src('BBC World')
    source.metadata['permissions'] = {}
    for category in GRANTS:
        assert not allowed(source, category)
    assert not external_source_ids(Config(TitleConfig('x'), [source]))
    assert not flatten(select([FetchResult(source,[article('Yemen war', 'Houthi attack in Yemen.', '1')])], now=NOW))


def test_source_permission_blocks_fetch_before_network(tmp_path):
    from src.main import _fetch_source_task
    from src.dedup.tracker import DedupTracker
    source = src('No permission')
    source.metadata['permissions']['automated_collection'] = False
    with patch('src.main.get_fetcher', side_effect=AssertionError('network must not be reached')):
        result, _ = _fetch_source_task(source, DedupTracker(str(tmp_path/'history')), 2)
    assert result.articles == []


def test_ai_send_rechecks_source_permission(tmp_path, monkeypatch):
    import json
    from src.ai.__main__ import main
    from src.editorial.permissions import source_id
    source = src('Allowed')
    source.metadata['permissions']['external_ai'] = False
    monkeypatch.chdir(tmp_path)
    (tmp_path/'output').mkdir()
    (tmp_path/'output/.ai-candidates.json').write_text(json.dumps([{'source_id':source_id(source),'title':'private'}]))
    observed = []
    with patch('src.config.load_config', return_value=Config(TitleConfig('x'), [source])), \
         patch('src.ai.__main__.run', side_effect=lambda rows: observed.extend(rows) or {'mode':'off'}):
        main()
    assert observed == []


def test_basic_mode_expands_candidates_without_committing_unselected(tmp_path, monkeypatch):
    from src.main import _fetch_source_task, process_results, mark_epub_articles
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
    source = src('BBC World')
    source.metadata['limit'] = 2
    tracker = DedupTracker(str(tmp_path / 'history'))
    with patch.object(RSSFetcher, '_parse_feed', return_value=feed([item(i) for i in range(5)])):
        result, _ = _fetch_source_task(source, tracker, 2)
    assert len(result.articles) == 5
    processed = process_results([result], tracker)
    all_urls = [article.url for article in processed[0].articles]
    processed[0].articles = processed[0].articles[:3]
    selected_urls = {article.url for article in processed[0].articles}
    mark_epub_articles(processed, tracker)
    key = tracker.make_source_key(source)
    assert all(tracker.is_fetched(url, key) for url in selected_urls)
    assert all(not tracker.is_fetched(url, key) for url in set(all_urls) - selected_urls)


def test_external_denied_at_collection_even_if_reader_allowed(tmp_path):
    from src.main import _fetch_source_task
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    source = src('Read only')
    source.metadata['permissions']['external_ai'] = False
    observer = MagicMock()
    with patch.object(RSSFetcher, '_parse_feed', return_value=feed([item(1)])):
        result, _ = _fetch_source_task(source, DedupTracker(str(tmp_path/'history')), 2, observer)
    assert result.articles
    observer.collect.assert_not_called()


def test_extraction_denied_does_not_fetch_full_page():
    import feedparser
    from src.fetchers.rss_fetcher import RSSFetcher
    source = src('Summary only')
    source.metadata.update(full_text='Y')
    source.metadata['permissions']['full_text_extraction'] = False
    f = RSSFetcher(source)
    entry = feedparser.FeedParserDict({'title':'News', 'link':'https://example.test/a',
        'summary':'An independently written summary describes a trade treaty in sufficient detail.',
        'content':[{'value':'<p>Unpermitted full text that must not be copied.</p>'}]})
    with patch.object(f, '_fetch_full_text', side_effect=AssertionError('not permitted')):
        result = f.fetch_items([{'_entry':entry}])
    assert 'Unpermitted full text' not in result.articles[0].content


def test_group_validation_category_is_allowlisted_and_contains_no_provider_text(monkeypatch):
    from src.ai.editor import run
    from src.ai.client import DeepSeekClient
    import httpx, json
    monkeypatch.setenv('AI_EDITOR_MODE', 'shadow')
    monkeypatch.setattr('src.ai.editor.load_profile', lambda: ({}, None, 'not_loaded'))
    def handler(request):
        data = {'groups':[{'members':['c001','not-a-real-id-PRIVATE']}]}
        return httpx.Response(200, json={'status':'completed','usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2},
            'output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':json.dumps(data)}]}]})
    rows = [{'candidate_id':str(i),'title':'Synthetic story','source':'test','language':'en','published_at':'', 'rss_excerpt':'', 'traditional_selected':False} for i in range(2)]
    report = run(rows, DeepSeekClient('secret', transport=httpx.MockTransport(handler)))
    assert report['fallback_reason'] == 'invalid_model_output'
    assert report['validation_error_category'] == 'unknown_candidate_id'
    assert 'PRIVATE' not in json.dumps(report) and 'secret' not in json.dumps(report)


def test_basic_publication_finishes_before_ai_failure(tmp_path, monkeypatch):
    from src.main import main
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    from src.ai.editor import run
    from src.ai.client import DeepSeekClient
    import json, httpx
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
    monkeypatch.setenv('AI_EDITOR_MODE', 'shadow')
    monkeypatch.setenv('WEBDAV_ENABLED', 'false')
    source = src('BBC World')
    story = item(1)
    story['title'] = 'Government agrees international trade treaty'
    cfg = Config(TitleConfig('Test'), [source], limit=2)
    with patch('src.main.load_config', return_value=cfg), \
         patch('src.main.DedupTracker', return_value=DedupTracker(str(tmp_path/'history'))), \
         patch.object(RSSFetcher, '_parse_feed', return_value=feed([story])), \
         patch('src.main.EPUBGenerator') as generator, patch('src.main.SMTPSender') as sender:
        generator.return_value.generate.return_value = 'fictional.epub'
        sender.return_value.send_epub.return_value = True
        main([])
        sender.return_value.send_epub.assert_called_once()
    before = (tmp_path/'history').read_bytes()
    candidates = json.loads((tmp_path/'output/.ai-candidates.json').read_text())
    with patch('src.ai.editor.load_profile', return_value=({}, None, 'not_loaded')):
        report = run(candidates, DeepSeekClient('fake', transport=httpx.MockTransport(lambda request: httpx.Response(503))))
    assert report['status'] == 'degraded'
    assert (tmp_path/'history').read_bytes() == before


def test_duplicate_url_suppressed_but_explicit_new_details_can_remain():
    source = src('Other')
    original = article('Yemen Houthi attack disrupts Red Sea shipping', 'War and security threaten trade.', 'same')
    original.published_date = '2026-11-30T06:00:00+00:00'
    duplicate = article(original.title, 'War and security threaten trade.', 'same')
    duplicate.published_date = original.published_date
    update = article('Yemen Houthi attack updated with new evidence', 'War and security threaten trade. Officials announce a new ceasefire agreement after negotiations.', 'update')
    update.published_date = '2026-11-30T07:00:00+00:00'
    from scripts.editorial_v2.b3 import relation
    from src.editorial.formal import make_row
    assert relation(make_row(source, original, 0), make_row(source, update, 1), NOW) == 'same_event'
    chosen = select([FetchResult(source,[original, duplicate, update])], now=NOW)
    urls = [a.url for r in chosen for a in r.articles]
    assert urls.count(original.url) == 1
    assert update.url in urls


def test_empty_shadow_candidates_skip_provider_without_a_key(monkeypatch):
    from src.ai.editor import run
    monkeypatch.setenv('AI_EDITOR_MODE', 'shadow')
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    client = MagicMock()
    report = run([], client)
    assert report['status'] == 'ok' and report['fallback_reason'] == 'no_permitted_candidates'
    assert report['api_calls'] == 0
    client.analyze_batch.assert_not_called()


def test_missing_grants_warn_and_do_not_fetch(tmp_path, monkeypatch, capsys):
    from src.main import main
    from src.dedup.tracker import DedupTracker
    source = src('Not authorized')
    source.metadata.pop('permissions')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'legacy')
    monkeypatch.setenv('AI_EDITOR_MODE', 'off')
    monkeypatch.setenv('WEBDAV_ENABLED', 'false')
    cfg = Config(TitleConfig('Test'), [source], limit=2)
    with patch('src.main.load_config', return_value=cfg), \
         patch('src.main.DedupTracker', return_value=DedupTracker(str(tmp_path/'history'))), \
         patch('src.main.get_fetcher', side_effect=AssertionError('not authorized')), \
         patch('src.main.EPUBGenerator') as epub:
        main([])
    assert '1 source(s) lack required permission' in capsys.readouterr().out
    epub.assert_not_called()


def test_basic_budget_bounds_full_text_attempts(tmp_path, monkeypatch):
    from src.main import _fetch_source_task
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
    source = src('BBC World')
    source.metadata['full_text'] = 'Y'
    entries = [item(i) for i in range(20)]
    with patch.object(RSSFetcher, '_parse_feed', return_value=feed(entries)), \
         patch.object(RSSFetcher, '_parse_entry', return_value=None) as parse:
        _fetch_source_task(source, DedupTracker(str(tmp_path/'history')), 2)
    assert parse.call_count == 8


def test_culture_and_science_survive_without_political_keywords():
    source = src('Other')
    arts = article('Ancient languages rediscovered in museum archive',
                   'Researchers examine a collection of historical documents and explain their meaning.', 'culture')
    science = article('Astronomers map distant galaxies',
                      'A scientific research team describes a new way to observe distant galaxies.', 'science')
    chosen = flatten(select([FetchResult(source, [arts, science])], capacity=2, now=NOW))
    assert set(chosen) == {arts.title, science.title}


def test_basic_editor_failures_fall_back_to_original_source_quota(tmp_path, monkeypatch, capsys):
    import pytest
    from src.main import main
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    for reason in ('exception', 'invalid_configuration'):
        folder = tmp_path/reason
        folder.mkdir()
        monkeypatch.chdir(folder)
        monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
        monkeypatch.setenv('FORMAL_EDITOR_PRIORITIES', '{bad' if reason == 'invalid_configuration' else '{}')
        monkeypatch.setenv('AI_EDITOR_MODE', 'off')
        monkeypatch.setenv('WEBDAV_ENABLED', 'false')
        source = src('BBC World')
        source.metadata['limit'] = 2
        source.metadata['full_text'] = 'N'
        cfg = Config(TitleConfig('Test'), [source], limit=2)
        entries = [item(i) for i in range(6)]
        with patch('src.main.load_config', return_value=cfg), \
             patch('src.main.DedupTracker', return_value=DedupTracker(str(folder/'history'))), \
             patch.object(RSSFetcher, '_parse_feed', return_value=feed(entries)), \
             patch('src.editorial.formal.select', side_effect=RuntimeError('private text')), \
             patch('src.main.EPUBGenerator') as generator, patch('src.main.SMTPSender') as sender:
            generator.return_value.generate.return_value = 'test.epub'
            sender.return_value.send_epub.return_value = True
            main([])
        included = generator.return_value.generate.call_args.args[0][0].articles
        assert [a.url for a in included] == [entries[0]['link'], entries[1]['link']]
        output = capsys.readouterr().out
        assert 'fallback to legacy' in output
        assert ('invalid_editor_configuration' if reason == 'invalid_configuration' else 'editor_error') in output
        sender.return_value.send_epub.assert_called_once()


def test_simple_permission_bundle_and_explicit_legacy_deny():
    source = src('Sample')
    source.metadata['permissions'] = {'personal_use': True, 'automated_collection': True}
    assert allowed(source, 'personal_reading', 'automated_collection', 'storage', 'rule_analysis')
    assert not allowed(source, 'full_text_extraction') and not allowed(source, 'external_ai')
    source.metadata['permissions']['storage'] = False
    assert not allowed(source, 'storage')
    source.metadata['permissions'] = {'personal_use': False, 'personal_reading': True, 'storage': True, 'rule_analysis': True}
    assert not allowed(source, 'personal_reading', 'storage', 'rule_analysis')


def test_migration_example_is_valid_but_does_not_grant_unknown_rights():
    import json
    from pathlib import Path
    from src.config import _parse_config
    data = json.loads(Path('docs/data/nine-sources-migration.json').read_text(encoding='utf-8'))
    config = _parse_config(data)
    assert len(config.body) == 9 and all(s.metadata['limit'] == 2 for s in config.body)
    for source in config.body:
        assert not allowed(source, 'personal_reading')
        assert not allowed(source, 'automated_collection')
        assert not allowed(source, 'full_text_extraction')
        assert not allowed(source, 'external_ai')


def test_recency_and_information_are_modest_tiebreakers():
    from src.editorial.formal import make_row, score
    source = src('Other')
    recent = article('A community studies ancient languages', 'Researchers examine the history of words. ' * 12, 'recent')
    recent.published_date = '2026-11-30T07:00:00+00:00'
    old = article('A community studies ancient languages', 'Researchers examine words.', 'old')
    old.published_date = '2026-11-20T07:00:00+00:00'
    assert score(make_row(source, recent, 0), {}, NOW)[0] > score(make_row(source, old, 1), {}, NOW)[0]


def test_preselection_failure_reverts_to_legacy_without_expanded_pool(tmp_path, monkeypatch, capsys):
    from src.main import main
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    from tests.test_rss_publication_dedup import item, feed
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
    monkeypatch.setenv('AI_EDITOR_MODE', 'off')
    monkeypatch.setenv('WEBDAV_ENABLED', 'false')
    source = src('BBC World')
    source.metadata.update(limit=2, full_text='N')
    cfg = Config(TitleConfig('Test'), [source], limit=2)
    entries = [item(i) for i in range(6)]
    with patch('src.main.load_config', return_value=cfg), \
         patch('src.main.DedupTracker', return_value=DedupTracker(str(tmp_path/'history'))), \
         patch.object(RSSFetcher, '_parse_feed', return_value=feed(entries)), \
         patch('src.editorial.formal.preselect_candidates', side_effect=RuntimeError('sensitive text')), \
         patch('src.main.EPUBGenerator') as generator, patch('src.main.SMTPSender') as sender:
        generator.return_value.generate.return_value = 'test.epub'
        sender.return_value.send_epub.return_value = True
        main([])
    included = generator.return_value.generate.call_args.args[0][0].articles
    assert [a.url for a in included] == [entries[0]['link'], entries[1]['link']]
    assert 'metadata_preselection_failed' in capsys.readouterr().out
    sender.return_value.send_epub.assert_called_once()


def test_basic_feed_failure_does_not_use_unbounded_single_phase(tmp_path, monkeypatch):
    from src.main import _fetch_source_task
    from src.dedup.tracker import DedupTracker
    from src.fetchers.rss_fetcher import RSSFetcher
    monkeypatch.setenv('FORMAL_EDITOR_MODE', 'basic')
    source = src('No feed')
    with patch.object(RSSFetcher, 'fetch_list', return_value=None), \
         patch.object(RSSFetcher, 'fetch_with_retry', side_effect=AssertionError('unbounded fallback')) as retry:
        result, _ = _fetch_source_task(source, DedupTracker(str(tmp_path/'history')), 2)
    assert not result.success
    retry.assert_not_called()


def test_sport_penalty_is_soft_without_region_quota():
    source = src('BBC World')
    sport = article('Tennis championship final', 'A detailed account of a match. ' * 30, 'sports')
    sport.published_date = '2026-11-30T07:00:00+00:00'
    chosen = flatten(select([FetchResult(source, [sport])], {'BBC World': 1}, capacity=1, now=NOW))
    assert chosen == [sport.title]


def test_preselection_limits_metadata_window_and_attempts():
    from src.editorial.formal import preselect_candidates
    source = src('BBC World')
    candidates = [{'url':f'https://example.test/{i}', 'title':f'Neutral story {i}',
                   '_entry':{'summary':'A short description'}, 'published':''} for i in range(70)]
    selected = preselect_candidates(source, candidates, max_attempts=8, now=NOW)
    assert len(selected) == 8
    assert all(int(c['url'].rsplit('/', 1)[-1]) < 50 for c in selected)
