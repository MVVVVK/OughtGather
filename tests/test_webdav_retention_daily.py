"""Retention and preservation of dated downloads on the fake WebDAV server."""
import io
import zipfile
from datetime import datetime
from unittest.mock import patch

import httpx
import pytest

from tests.test_webdav_delivery import dav, edition

ROOT = '/reader/news/'


def publish(uploader, tmp_path, content, timestamp):
    book = tmp_path / 'issue.epub'
    book.write_bytes(content)
    return uploader.upload_epub(str(book), edition(content, timestamp))


def add_old(server, day, content=b'old'):
    name = edition(content, day + 'T063000')
    server.files[ROOT + 'archive/' + name] = content
    server.files[ROOT + 'OughtGather_' + day + '.epub'] = content
    return name


def epub_bytes(content=b'history'):
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip')
        z.writestr('EPUB/content.xhtml', content)
    return target.getvalue()


def test_default_three_beijing_days_and_strict_cleanup(dav, tmp_path, monkeypatch):
    uploader, server = dav
    monkeypatch.delenv('WEBDAV_RETENTION_DAYS', raising=False)
    expired = add_old(server, '2026-11-27')
    boundary = add_old(server, '2026-11-28', b'boundary')
    server.files[ROOT + 'OughtGather_2026-11-27.epub.bak'] = b'user'
    server.files[ROOT + 'OughtGather_2026-11-26.epub'] = b'user unmatched'
    server.files[ROOT + 'archive/2026-11-27T063000-' + '0'*64 + '.epub'] = b'user unmatched'
    server.files[ROOT + 'archive/2026-99-99T063000-' + '0'*64 + '.epub'] = b'user invalid date'
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30, 0, 1)):
        assert publish(uploader, tmp_path, b'new', '2026-11-29T235959')
    assert ROOT + 'archive/' + expired not in server.files
    assert ROOT + 'OughtGather_2026-11-27.epub' not in server.files
    assert ROOT + 'archive/' + boundary in server.files
    assert ROOT + 'OughtGather_2026-11-28.epub' in server.files
    assert server.files[ROOT + 'OughtGather_2026-11-27.epub.bak'] == b'user'
    assert server.files[ROOT + 'OughtGather_2026-11-26.epub'] == b'user unmatched'
    assert ROOT + 'archive/2026-11-27T063000-' + '0'*64 + '.epub' in server.files
    assert uploader.last_result['cleanup_warning']


def test_config_override_one_day(dav, tmp_path, monkeypatch):
    uploader, server = dav
    monkeypatch.setenv('WEBDAV_RETENTION_DAYS', '1')
    old = add_old(server, '2026-11-29')
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30, 6)):
        assert publish(uploader, tmp_path, b'new', '2026-11-30T060000')
    assert ROOT + 'archive/' + old not in server.files
    assert ROOT + 'OughtGather_2026-11-29.epub' not in server.files


def test_old_retry_preserves_new_daily_and_never_cleans(dav, tmp_path):
    uploader, server = dav
    add_old(server, '2026-11-26')
    newer = edition(b'newer', '2026-11-29T070000')
    server.files[ROOT + 'archive/' + newer] = b'newer'
    server.files[ROOT + 'OughtGather_2026-11-29.epub'] = b'newer'
    server.files[ROOT + 'latest.epub'] = b'newer'
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
        assert publish(uploader, tmp_path, b'older', '2026-11-29T060000')
    assert server.files[ROOT + 'OughtGather_2026-11-29.epub'] == b'newer'
    assert server.files[ROOT + 'latest.epub'] == b'newer'
    assert ROOT + 'OughtGather_2026-11-26.epub' in server.files
    assert uploader.last_result['daily_status'] == 'verified'


@pytest.mark.parametrize('existing,category', [(b'broken', 'daily_corrupt'), (epub_bytes(), 'daily_unknown')])
def test_unmatched_daily_is_preserved_and_reported(dav, tmp_path, existing, category):
    uploader, server = dav
    daily = ROOT + 'OughtGather_2026-11-30.epub'
    server.files[daily] = existing
    server.files[ROOT + 'latest.epub'] = b'old latest'
    old = add_old(server, '2026-11-25')
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
        assert not publish(uploader, tmp_path, b'new', '2026-11-30T060000')
    assert uploader.last_error == category
    assert uploader.last_result['daily_status'] == category
    assert server.files[daily] == existing
    assert server.files[ROOT + 'latest.epub'] == b'old latest'
    assert ROOT + 'archive/' + old in server.files


def test_failed_latest_preserves_existing_daily_and_no_cleanup(dav, tmp_path):
    uploader, server = dav
    add_old(server, '2026-11-25')
    previous = add_old(server, '2026-11-30', b'prior')
    server.files[ROOT + 'latest.epub'] = b'prior'
    server.fail_latest = True
    with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
        assert not publish(uploader, tmp_path, b'new', '2026-11-30T070000')
    assert server.files[ROOT + 'OughtGather_2026-11-30.epub'] == b'prior'
    assert ROOT + 'archive/' + previous in server.files
    assert ROOT + 'OughtGather_2026-11-25.epub' in server.files


def test_cleanup_delete_failure_reports_delivery_success_and_preserves_remaining(dav, tmp_path):
    uploader, server = dav
    old = add_old(server, '2026-11-25')
    original = server.__class__.__call__
    def fail_delete(self, request):
        if request.method == 'DELETE' and request.url.path == ROOT + 'OughtGather_2026-11-25.epub':
            return httpx.Response(403)
        return original(self, request)
    with patch.object(server.__class__, '__call__', fail_delete):
        # MockTransport captured the instance callable at construction, so replace it.
        uploader._client = httpx.Client(transport=httpx.MockTransport(server))
        with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
            assert publish(uploader, tmp_path, b'new', '2026-11-30T060000')
        uploader._client.close()
    assert uploader.last_result['cleanup_error'] == 'authentication'
    assert server.files[ROOT + 'latest.epub'] == b'new'
    assert ROOT + 'archive/' + old in server.files
    assert ROOT + 'OughtGather_2026-11-25.epub' in server.files


def test_unknown_daily_keeps_encrypted_retry_backup(dav, tmp_path):
    from src.delivery.service import deliver
    uploader, server = dav
    server.files[ROOT + 'OughtGather_2026-11-30.epub'] = epub_bytes()
    book = tmp_path / 'issue.epub'
    book.write_bytes(b'new')
    backup = tmp_path / 'delivery.enc'
    backup.write_bytes(b'protected backup')
    with patch('src.delivery.service.write_status'), patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
        status = deliver(str(book), edition(b'new', '2026-11-30T063000'), uploader=uploader, cleanup_backup=str(backup))
    assert status['webdav'] == 'failed' and status['error'] == 'daily_unknown'
    assert backup.read_bytes() == b'protected backup'


def test_daily_write_failure_keeps_existing_copy_and_does_not_clean(dav, tmp_path):
    uploader, server = dav
    add_old(server, '2026-11-25')
    add_old(server, '2026-11-30', b'prior')
    server.files[ROOT + 'latest.epub'] = b'prior'
    original = server.__class__.__call__
    def fail_daily_move(self, request):
        if request.method == 'MOVE' and request.headers['Destination'].endswith('/OughtGather_2026-11-30.epub'):
            return httpx.Response(403)
        return original(self, request)
    with patch.object(server.__class__, '__call__', fail_daily_move):
        uploader._client = httpx.Client(transport=httpx.MockTransport(server))
        with patch('src.uploader.webdav_uploader.get_now', return_value=datetime(2026, 11, 30)):
            assert not publish(uploader, tmp_path, b'new', '2026-11-30T070000')
        uploader._client.close()
    assert server.files[ROOT + 'OughtGather_2026-11-30.epub'] == b'prior'
    assert ROOT + 'OughtGather_2026-11-25.epub' in server.files
