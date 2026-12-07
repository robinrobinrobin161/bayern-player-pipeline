"""SQLite provenance cache; no secrets, scraping, or authentication required."""
import gzip
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


class SourceError(RuntimeError):
    pass


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS cache(cache_key TEXT PRIMARY KEY, url TEXT, fetched_at TEXT, sha256 TEXT, body BLOB);
        CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS requests(at TEXT, url TEXT, status TEXT);
        CREATE TABLE IF NOT EXISTS observations(player_id INTEGER, match_id INTEGER, source_version TEXT, body TEXT,
          PRIMARY KEY(player_id,match_id));
        CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, report TEXT);
        ''')

    def state(self, key, value=None):
        if value is not None:
            with self.db:
                self.db.execute('INSERT OR REPLACE INTO state VALUES(?,?)', (key, str(value)))
        row = self.db.execute('SELECT value FROM state WHERE key=?', (key,)).fetchone()
        return row[0] if row else None

    def observation(self, pid, mid, version, record):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO observations VALUES(?,?,?,?)', (pid, mid, version, json.dumps(record)))


class Client:
    def __init__(self, store, interval=1, max_requests=400, offline=False):
        self.store = store
        self.interval = max(1, interval)
        self.max_requests = max_requests
        self.offline = offline
        self.downloads = 0
        self.cache_hits = 0
        self.bytes_downloaded = 0

    def json(self, url, key, refresh=False):
        row = self.store.db.execute('SELECT url,fetched_at,sha256,body FROM cache WHERE cache_key=?', (key,)).fetchone()
        if row and (not refresh or self.offline):
            self.cache_hits += 1
            return json.loads(gzip.decompress(row[3])), {'source_url': row[0], 'fetched_at': row[1], 'source_sha256': row[2]}
        if self.offline:
            raise SourceError('Offline cache miss: ' + key)
        host = urllib.parse.urlparse(url).hostname
        if host not in ('raw.githubusercontent.com', 'api.github.com') or not url.startswith('https://'):
            raise SourceError('URL outside approved open-data hosts')
        blocked = float(self.store.state('blocked:' + host) or 0)
        if blocked > time.time():
            raise SourceError('Host circuit breaker active; inspect cache request log before retrying')
        if self.downloads >= self.max_requests:
            raise SourceError('Per-run request budget exhausted; rerun to resume using the cache')
        previous = float(self.store.state('last_request') or 0)
        time.sleep(max(0, self.interval - (time.time() - previous)))
        self.store.state('last_request', time.time())
        self.downloads += 1
        req = urllib.request.Request(url, headers={'User-Agent': 'BayernResearchPipeline/1.0', 'Accept': 'application/json', 'Accept-Encoding': 'gzip'})
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                raw = response.read(30_000_001)
                encoding = response.headers.get('Content-Encoding', '') if hasattr(response, 'headers') else ''
            transfer_size = len(raw)
            if encoding == 'gzip':
                raw = gzip.decompress(raw)
            if len(raw) > 30_000_000:
                raise SourceError('Response too large')
            data = json.loads(raw)
        except urllib.error.HTTPError as error:
            delay = 0
            if error.code == 429:
                delay = 3600
            elif error.code in (401, 403):
                # GitHub rate-limit errors may have an explicit reset time.
                delay = max(3600, float(error.headers.get('X-RateLimit-Reset', 0)) - time.time())
            elif error.code >= 500:
                delay = 300
            retry = error.headers.get('Retry-After')
            if retry:
                try:
                    delay = max(delay, float(retry))
                except ValueError:
                    try:
                        delay = max(delay, parsedate_to_datetime(retry).timestamp() - time.time())
                    except (ValueError, TypeError):
                        pass
            if delay:
                self.store.state('blocked:' + host, time.time() + delay)
            with self.store.db:
                self.store.db.execute('INSERT INTO requests VALUES(?,?,?)', (now(), url, str(error.code)))
            raise SourceError('HTTP %s; no retry or access-control workaround' % error.code) from error
        except (urllib.error.URLError, OSError, ValueError) as error:
            with self.store.db:
                self.store.db.execute('INSERT INTO requests VALUES(?,?,?)', (now(), url, 'transport_or_json_error'))
            raise SourceError(str(error)) from error
        stamp = now()
        digest = hashlib.sha256(raw).hexdigest()
        self.bytes_downloaded += transfer_size
        with self.store.db:
            self.store.db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?,?,?)', (key, url, stamp, digest, gzip.compress(raw)))
            self.store.db.execute('INSERT INTO requests VALUES(?,?,?)', (stamp, url, '200'))
        return data, {'source_url': url, 'fetched_at': stamp, 'source_sha256': digest}
