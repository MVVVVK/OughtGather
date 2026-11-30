"""Offline EPUB and WebDAV regression coverage for dated editions."""
import hashlib
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from unittest.mock import patch

import pytest

from src.config import Config, TitleConfig, ContentSource
from src.epub.generator import EPUBGenerator
from src.fetchers.base import Article, FetchResult
from tests.test_webdav_delivery import dav, edition


def build(day, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PUBLICATION_DAY', day)
    source = ContentSource(type='rss', src='https://example.com/feed')
    articles = [Article('English summary', '<p>Summary text</p>', 'https://example.com/a?x=1&y=two', metadata={'language': 'en'}),
                Article('Français', '<p>Texte complet</p>', 'https://example.org/été?q=bonjour&x=2', metadata={'language': 'fr'}),
                Article('Unsafe', '<p>Text</p>', 'https://user@example.com/a')]
    generator = EPUBGenerator(Config(TitleConfig('test'), [source]))
    with patch.object(generator, '_add_cover'):
        path = generator.generate([FetchResult(source, articles)])
    return tmp_path / path


def test_epub_dates_and_links(tmp_path, monkeypatch):
    paths = [build(day, tmp_path, monkeypatch) for day in ('2026-11-29', '2026-11-30')]
    ids = []
    for path, day in zip(paths, ('2026-11-29', '2026-11-30')):
        assert path.name == f'OughtGather_{day}.epub'
        with zipfile.ZipFile(path) as book:
            opf = ET.fromstring(book.read('EPUB/content.opf'))
            ns = {'dc': 'http://purl.org/dc/elements/1.1/'}
            assert opf.find('.//dc:title', ns).text == f'OughtGather 国际新闻 {day}'
            ids.append(opf.find('.//dc:identifier', ns).text)
            docs = [ET.fromstring(book.read(n)) for n in book.namelist() if n.startswith('EPUB/chapter_') and n.endswith('.xhtml')]
            links = [a for doc in docs for a in doc.findall('.//{http://www.w3.org/1999/xhtml}a') if a.text in ('Read the full article', 'Lire l’article complet')]
            assert [(a.text, a.get('href')) for a in links] == [('Read the full article', 'https://example.com/a?x=1&y=two'), ('Lire l’article complet', 'https://example.org/%C3%A9t%C3%A9?q=bonjour&x=2')]
            assert all('underline' in a.get('style', '') for a in links)
    assert ids[0] != ids[1]


def test_daily_copy_old_retry_and_same_day_republication(dav, tmp_path):
    uploader, server = dav
    path = tmp_path / 'x.epub'
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30, 8)):
        for content, stamp in [(b'first', '2026-11-30T063000'), (b'second', '2026-11-30T070000'), (b'first', '2026-11-30T063000')]:
            path.write_bytes(content)
            assert uploader.upload_epub(str(path), edition(content, stamp))
        assert server.files['/reader/news/OughtGather_2026-11-30.epub'] == b'second'
        assert server.files['/reader/news/latest.epub'] == b'second'
        assert server.files['/reader/news/latest.previous.epub'] == b'first'
