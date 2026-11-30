"""Transactional WebDAV delivery of dated EPUBs."""
import hashlib
import io
import os
import re
import time
import uuid
import zipfile
import zlib
from datetime import datetime, timedelta
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

import httpx
from src.config import get_webdav_config
from src.utils.helpers import get_now
from src.utils.logger import get_logger

ARCHIVE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{6}-[0-9a-f]{64}\.epub$')
DAILY_RE = re.compile(r'^OughtGather_(\d{4}-\d{2}-\d{2})\.epub$')


class DeliveryError(Exception):
    def __init__(self, category, message):
        self.category = category
        super().__init__(message)


class WebDavUploader:
    def __init__(self, client=None):
        self.logger = get_logger()
        self.config = get_webdav_config()
        self._client = client
        self.last_error = None
        self.last_result = {}

    def _request(self, method, url, *, allowed=(200, 201, 204), **kwargs):
        for attempt in range(3):
            try:
                response = self._client.request(method, url, **kwargs)
                code = response.status_code
                if code in allowed:
                    return response
                if code == 409:
                    raise DeliveryError('conflict', f'{method} HTTP 409 conflict')
                if code in (405, 501):
                    raise DeliveryError('unsupported', f'{method} is unsupported (HTTP {code})')
                if code in (401, 403):
                    raise DeliveryError('authentication', f'{method} HTTP {code} (authentication or permission denied)')
                if code in (429, 500, 502, 503, 504):
                    if attempt < 2:
                        time.sleep(0.2 * 2 ** attempt)
                        continue
                    raise DeliveryError('network', f'WebDAV HTTP {code}')
                if code == 507:
                    raise DeliveryError('quota', 'WebDAV storage quota exceeded')
                if 300 <= code < 400:
                    raise DeliveryError('redirect', 'WebDAV redirect refused')
                raise DeliveryError('remote', f'{method} HTTP {code}')
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise DeliveryError('network', 'WebDAV connection failed') from exc
                time.sleep(0.2 * 2 ** attempt)
        raise DeliveryError('network', 'WebDAV retry limit exceeded')

    def _setup(self):
        parsed = urlsplit(self.config.url or '')
        if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise DeliveryError('configuration', 'Invalid WebDAV base URL')
        parts = (self.config.remote_path or '/').strip('/').split('/')
        if any(p in ('.', '..') or '\\' in p for p in parts):
            raise DeliveryError('configuration', 'Invalid WebDAV remote directory')
        self.base = self.config.url.rstrip('/')
        for part in filter(None, parts):
            self.base += '/' + quote(part, safe='')
            self._ensure_collection(self.base)
        self.archive = self.base + '/archive'
        self._ensure_collection(self.archive)

    def _collection_exists(self, url):
        """Only an explicit 404 proves absence; ambiguous responses fail closed."""
        listing = self._request('PROPFIND', url + '/', headers={'Depth': '0', 'Content-Type': 'application/xml'},
                                content=b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>',
                                allowed=(207, 404))
        if listing.status_code == 404:
            return False
        try:
            root = ElementTree.fromstring(listing.content)
            expected = unquote(urlsplit(url).path).rstrip('/')
            exists = any(
                unquote(urlsplit(item.findtext('{DAV:}href', '')).path).rstrip('/') == expected
                and any(re.search(r'\s2\d\d(?:\s|$)', prop.findtext('{DAV:}status', ''))
                        and prop.find('{DAV:}prop/{DAV:}resourcetype/{DAV:}collection') is not None
                        for prop in item.findall('{DAV:}propstat'))
                for item in root.findall('{DAV:}response')
            )
        except ElementTree.ParseError as exc:
            raise DeliveryError('remote', 'Invalid PROPFIND collection response') from exc
        if not exists:
            raise DeliveryError('remote', 'PROPFIND HTTP 207 did not confirm the requested collection')
        return True

    def _ensure_collection(self, url):
        if self._collection_exists(url):
            return
        result = self._request('MKCOL', url, allowed=(201, 405))
        if result.status_code == 405:
            # Another client may have created the directory after the 404.
            if not self._collection_exists(url):
                raise DeliveryError('unsupported', 'MKCOL HTTP 405; collection remains absent')

    def _read(self, url):
        response = self._request('GET', url, allowed=(200, 404))
        return None if response.status_code == 404 else response.content

    def _put_verified(self, target, content):
        """Direct PUT is used only for a confirmed 409 fallback or restoration."""
        self._request('PUT', target, content=content)
        if self._read(target) != content:
            raise DeliveryError('verification', 'WebDAV PUT destination verification failed')

    def _write_verified(self, target, content, overwrite):
        """Stage and verify, then use MOVE; only a confirmed overwrite 409 allows PUT."""
        existing = self._read(target)
        if existing is not None and not overwrite:
            raise DeliveryError('conflict', 'MOVE target already exists')
        temp = target.rsplit('/', 1)[0] + '/.oughtgather-' + uuid.uuid4().hex + '.tmp'
        try:
            self._request('PUT', temp, content=content)
            if self._read(temp) != content:
                raise DeliveryError('verification', 'WebDAV staging verification failed')
            replacing = existing is not None
            response = self._request('MOVE', temp, allowed=(201, 204, 409),
                                     headers={'Destination': target, 'Overwrite': 'T' if replacing else 'F'})
            if response.status_code == 409:
                if not replacing or self._read(target) is None:
                    raise DeliveryError('conflict', 'MOVE HTTP 409; existing target not confirmed')
                self._overwrite_fallbacks.append({'operation': 'MOVE overwrite', 'status': 409,
                                                   'capability': 'overwrite_unsupported'})
                self.logger.warning('WebDAV MOVE overwrite returned HTTP 409; using verified PUT')
                self._put_verified(target, content)
        finally:
            try:
                self._request('DELETE', temp, allowed=(200, 204, 404))
            except DeliveryError as exc:
                self._cleanup_warning = str(exc)
        if self._read(target) != content:
            raise DeliveryError('verification', 'WebDAV destination verification failed')

    def _list_names(self, collection, pattern):
        response = self._request('PROPFIND', collection + '/', headers={'Depth': '1'}, allowed=(207,))
        try:
            root = ElementTree.fromstring(response.content)
            parent = unquote(urlsplit(collection).path).rstrip('/')
            names = set()
            for href in root.findall('.//{DAV:}href'):
                path = unquote(urlsplit(href.text or '').path).rstrip('/')
                directory, _, name = path.rpartition('/')
                if directory == parent and pattern.fullmatch(name):
                    names.add(name)
            return names
        except ElementTree.ParseError as exc:
            raise DeliveryError('remote', 'Invalid WebDAV directory listing') from exc

    def _list_archives(self):
        valid = set()
        for name in self._list_names(self.archive, ARCHIVE_RE):
            try:
                datetime.strptime(name[:17], '%Y-%m-%dT%H%M%S')
            except ValueError:
                continue
            valid.add(name)
        return valid

    @staticmethod
    def _daily_problem(content):
        # A structurally invalid EPUB is certainly damaged. A valid but
        # unmatched EPUB may be a newer edition whose archive was removed.
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as book:
                if sum(item.file_size for item in book.infolist()) > 100 * 1024 * 1024:
                    return 'daily_unknown'
                if book.read('mimetype') != b'application/epub+zip' or book.testzip() is not None:
                    return 'daily_corrupt'
        except (zipfile.BadZipFile, KeyError, OSError, RuntimeError, EOFError, NotImplementedError, zlib.error):
            return 'daily_corrupt'
        return 'daily_unknown'

    def _cleanup(self, names, cutoff, edition):
        """Delete only verified, strictly named direct children after delivery."""
        protected_days = set()
        daily_names = self._list_names(self.base, DAILY_RE)
        for name in sorted(daily_names):
            day = name[12:22]
            try:
                expired = datetime.strptime(day, '%Y-%m-%d').date() < cutoff
            except ValueError:
                continue
            if not expired or day == edition[:10]:
                continue
            daily_url = self.base + '/' + quote(name, safe='')
            data = self._read(daily_url)
            digest = hashlib.sha256(data).hexdigest() if data is not None else None
            matches = [n for n in names if n[:10] == day and n[-69:-5] == digest]
            verified = any(self._read(self.archive + '/' + quote(n, safe='')) == data for n in matches)
            if data is not None and verified:
                self._request('DELETE', daily_url, allowed=(200, 204, 404))
            elif data is not None:
                protected_days.add(day)
                self._cleanup_warning = 'Unverified expired daily copy retained: ' + name
        for name in sorted(names):
            try:
                date = datetime.strptime(name[:17], '%Y-%m-%dT%H%M%S').date()
            except ValueError:
                continue
            if date >= cutoff or name == edition or name[:10] in protected_days:
                continue
            url = self.archive + '/' + quote(name, safe='')
            data = self._read(url)
            if data is not None and hashlib.sha256(data).hexdigest() == name[-69:-5]:
                self._request('DELETE', url, allowed=(200, 204, 404))
            elif data is not None:
                self._cleanup_warning = 'Unverified expired archive retained: ' + name

    def upload_epub(self, epub_path: str, edition: str = None) -> bool:
        self.last_error, self.last_result = None, {}
        self._cleanup_warning = None
        self._overwrite_fallbacks = []
        self._recovery_status = None
        if not self.config or not self.config.enabled:
            self.last_error = 'disabled'
            self.logger.info('WebDAV is not enabled, skip pushing.')
            return False
        try:
            with open(epub_path, 'rb') as stream:
                content = stream.read()
            digest = hashlib.sha256(content).hexdigest()
            edition = edition or get_now().strftime('%Y-%m-%dT%H%M%S') + '-' + digest + '.epub'
            if not ARCHIVE_RE.fullmatch(edition) or not edition.endswith(digest + '.epub'):
                raise DeliveryError('configuration', 'Invalid edition identifier')
            retention = int(os.getenv('WEBDAV_RETENTION_DAYS') or '3')
            if not 1 <= retention <= 3650:
                raise DeliveryError('configuration', 'Invalid retention days')
            datetime.strptime(edition[:17], '%Y-%m-%dT%H%M%S')
            if self._client is None:
                self._client = httpx.Client(auth=(self.config.username, self.config.password), timeout=30.0, follow_redirects=False)
                owned = True
            else:
                owned = False
            try:
                self._setup()
                target = self.archive + '/' + quote(edition, safe='')
                existing = self._read(target)
                if existing is None:
                    self._write_verified(target, content, overwrite=False)
                elif existing != content:
                    # The name contains the full digest, so a mismatch is a corrupt
                    # copy of this edition. Repair it via the same verified staging path.
                    self._write_verified(target, content, overwrite=True)
                names = self._list_archives()
                # Use the newest verified archive, even when retrying an older edition.
                newest = max(names | {edition})
                newest_content = content if newest == edition else self._read(self.archive + '/' + quote(newest, safe=''))
                if newest_content is None or hashlib.sha256(newest_content).hexdigest() != newest[-69:-5]:
                    raise DeliveryError('verification', 'Newest archive verification failed')
                # Resolve the dated copy before changing latest. Unmatched copies
                # are never overwritten, even during a historical retry.
                day = edition[:10]
                daily = self.base + '/OughtGather_' + day + '.epub'
                daily_current = self._read(daily)
                day_newest = max(n for n in names | {edition} if n[:10] == day)
                daily_content = content if day_newest == edition else self._read(self.archive + '/' + quote(day_newest, safe=''))
                if daily_content is None or hashlib.sha256(daily_content).hexdigest() != day_newest[-69:-5]:
                    raise DeliveryError('verification', 'Daily archive verification failed')
                if daily_current is not None:
                    daily_digest = hashlib.sha256(daily_current).hexdigest()
                    matches = [n for n in names | {edition} if n[:10] == day and n[-69:-5] == daily_digest]
                    if not matches:
                        problem = self._daily_problem(daily_current)
                        raise DeliveryError(problem, 'Daily copy is damaged or has no matching retained archive; preserved')
                    matched = any((content if n == edition else self._read(self.archive + '/' + quote(n, safe=''))) == daily_current for n in matches)
                    if not matched:
                        raise DeliveryError('daily_corrupt', 'Matching daily archive failed verification; preserved')
                latest = self.base + '/latest.epub'
                previous = self._read(latest)
                update_latest = previous != newest_content
                if update_latest:
                    if previous is not None:
                        previous_path = self.base + '/latest.previous.epub'
                        if self._read(previous_path) != previous:
                            self._write_verified(previous_path, previous, overwrite=True)
                    try:
                        self._write_verified(latest, newest_content, overwrite=True)
                    except DeliveryError:
                        # A timeout or failed verification may follow a committed MOVE.
                        # Try to restore the old latest; the verified previous copy
                        # remains available even if the server is unreachable.
                        if previous is not None:
                            try:
                                if self._read(latest) != previous:
                                    self._put_verified(latest, previous)
                                    self._recovery_status = 'restored'
                                else:
                                    self._recovery_status = 'unchanged'
                            except DeliveryError:
                                self._recovery_status = 'failed'
                        raise
                if daily_current != daily_content:
                    try:
                        self._write_verified(daily, daily_content, overwrite=True)
                    except DeliveryError:
                        if daily_current is not None:
                            try:
                                if self._read(daily) != daily_current:
                                    self._put_verified(daily, daily_current)
                            except DeliveryError:
                                self._cleanup_warning = 'Daily copy recovery failed'
                        raise
                daily_status = 'verified'
                cutoff = get_now().date() - timedelta(days=retention - 1)
                cleanup_error = None
                # A historical or idempotent retry must not trigger retention.
                if edition == newest and update_latest:
                    try:
                        self._cleanup(names, cutoff, edition)
                    except DeliveryError as exc:
                        cleanup_error = exc.category
                        self._cleanup_warning = str(exc)
                self.last_result = {'archive': edition, 'sha256': digest, 'latest_updated': update_latest, 'latest_edition': newest, 'daily_status': daily_status, 'cleanup_error': cleanup_error, 'cleanup_warning': self._cleanup_warning, 'overwrite_fallbacks': self._overwrite_fallbacks}
                return True
            finally:
                if owned:
                    self._client.close()
                    self._client = None
        except FileNotFoundError:
            self.last_error = 'missing_file'
        except OSError:
            self.last_error = 'local_io'
        except (ValueError, TypeError):
            self.last_error = 'configuration'
        except DeliveryError as exc:
            self.last_error = exc.category
            self.last_result = {'error_detail': str(exc), 'daily_status': exc.category if exc.category in ('daily_unknown', 'daily_corrupt') else None, 'overwrite_fallbacks': self._overwrite_fallbacks, 'recovery': self._recovery_status}
        except httpx.HTTPError:
            self.last_error = 'network'
        self.logger.error('WebDAV delivery failed (%s)', self.last_error)
        return False
