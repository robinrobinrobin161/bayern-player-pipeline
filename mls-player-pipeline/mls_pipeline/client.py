import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://app.americansocceranalysis.com/api/v1/'


def utcnow():
    return dt.datetime.now(dt.timezone.utc).isoformat()


class SourceError(RuntimeError):
    pass


class Client:
    """Versioned response cache; no bypass of access restrictions or rate limits."""
    def __init__(self, path, ttl_hours=24, interval=2, max_requests=40,
                 offline=False, refresh=False):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute('''CREATE TABLE IF NOT EXISTS responses (
            url TEXT NOT NULL, fetched_at TEXT NOT NULL, sha256 TEXT NOT NULL,
            body BLOB NOT NULL, PRIMARY KEY (url, fetched_at))''')
        self.db.execute('''CREATE TABLE IF NOT EXISTS histories (
            request_key TEXT PRIMARY KEY, checked_at TEXT NOT NULL, snapshot BLOB NOT NULL)''')
        self.ttl = ttl_hours * 3600
        self.interval = max(2, interval)
        self.max_requests = max_requests
        self.offline, self.refresh = offline, refresh
        self.requests = self.hits = 0
        self.last_request = 0
        self.sources = {}

    def history(self, endpoint, games, **params):
        """Initial full history, then refresh a 30-day overlap; --refresh reconciles all years."""
        key = json.dumps([endpoint, params], sort_keys=True)
        saved = self.db.execute('SELECT checked_at,snapshot FROM histories WHERE request_key=?', (key,)).fetchone()
        old = json.loads(gzip.decompress(saved[1])) if saved else None
        if saved:
            age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(saved[0])).total_seconds()
            if self.offline or (not self.refresh and age < self.ttl):
                self.hits += 1
                for meta in old['sources']:
                    self.sources[meta['source_url']] = meta
                return [(item['row'], item['meta']) for item in old['rows']]
        query = dict(params)
        retained = []
        if saved and not self.refresh:
            since = (dt.datetime.fromisoformat(saved[0]).date() - dt.timedelta(days=30)).isoformat()
            query['start_date'] = since
            query['end_date'] = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)).isoformat()
            for item in old['rows']:
                game = games.get(item['row']['game_id'])
                if game is None:
                    raise SourceError('Missing game in incremental history: ' + item['row']['game_id'])
                if game['date_time_utc'][:10] < since:
                    retained.append(item)
        rows, meta = self.get(endpoint, **query)
        merged = retained + [{'row': row, 'meta': meta} for row in rows]
        sources = {item['meta']['source_url']: item['meta'] for item in merged}
        sources[meta['source_url']] = meta
        snapshot = {'rows': merged, 'sources': list(sources.values())}
        self.db.execute('INSERT OR REPLACE INTO histories VALUES (?,?,?)',
                        (key, meta['retrieved_at_utc'], gzip.compress(json.dumps(snapshot).encode())))
        self.db.commit()
        for source in sources.values():
            self.sources[source['source_url']] = source
        return [(item['row'], item['meta']) for item in merged]

    def get(self, endpoint, **params):
        url = BASE + endpoint
        if params:
            url += '?' + urllib.parse.urlencode(sorted(params.items()))
        row = self.db.execute('SELECT fetched_at,sha256,body FROM responses '
                              'WHERE url=? ORDER BY fetched_at DESC LIMIT 1', (url,)).fetchone()
        if row:
            age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(row[0])).total_seconds()
            if self.offline or (not self.refresh and age < self.ttl):
                self.hits += 1
                return self._result(url, row[0], row[1], gzip.decompress(row[2]))
        if self.offline:
            raise SourceError('Offline cache miss: ' + url)
        if self.requests >= self.max_requests:
            raise SourceError('Request budget exhausted; rerun using the persisted cache.')
        time.sleep(max(0, self.interval - (time.monotonic() - self.last_request)))
        self.requests += 1
        self.last_request = time.monotonic()
        req = urllib.request.Request(url, headers={'User-Agent': 'MLSResearchPipeline/1.0', 'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                body = response.read(40_000_001)
            if len(body) > 40_000_000:
                raise SourceError('Response exceeds 40 MB safety limit: ' + url)
        except urllib.error.HTTPError as exc:
            retry = exc.headers.get('Retry-After', 'not supplied') if exc.headers else 'not supplied'
            raise SourceError('HTTP %s; stopped without retry/bypass. Retry-After=%s; %s' % (exc.code, retry, url)) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SourceError('Request failed: %s: %s' % (url, exc)) from exc
        try:
            data = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise SourceError('Non-JSON response: ' + url) from exc
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise SourceError('Unexpected response/error object: ' + url)
        fetched = utcnow()
        sha = hashlib.sha256(body).hexdigest()
        self.db.execute('INSERT INTO responses VALUES (?,?,?,?)', (url, fetched, sha, gzip.compress(body)))
        self.db.commit()
        print('%s: %s rows' % (endpoint, len(data)), flush=True)
        return self._result(url, fetched, sha, body)

    def _result(self, url, fetched, sha, body):
        meta = {'source_url': url, 'retrieved_at_utc': fetched, 'source_sha256': sha}
        self.sources[url] = meta
        return json.loads(body), meta
