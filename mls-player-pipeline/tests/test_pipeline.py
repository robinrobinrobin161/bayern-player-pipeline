import datetime as dt
import gzip
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from mls_pipeline.client import Client, SourceError, BASE, utcnow
from mls_pipeline.pipeline import flatten, select_appearances, unit_for


class SelectionTests(unittest.TestCase):
    def test_latest_across_seasons_clubs_and_bench_excluded(self):
        games, records = {}, {}
        for i in range(13):
            gid = str(i)
            games[gid] = {'date_time_utc': ('2025-12-%02d 18:00:00 UTC' % (20+i)) if i < 10 else '2026-01-%02d 18:00:00 UTC' % (i-9),
                          'home_team_id': 'former' if i < 10 else 'current', 'away_team_id': 'other', 'status': 'FullTime'}
            records[('player', gid, games[gid]['home_team_id'])] = [('xg', {'minutes_played': 0 if i == 12 else 30}, {})]
        cutoff = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        selected = select_appearances({'player'}, records, games, 10, cutoff)
        self.assertEqual(len(selected), 10)
        self.assertEqual(selected[0][1][1], '11')
        self.assertEqual(selected[-1][1][1], '2')
        self.assertTrue(any(x[1][2] == 'former' for x in selected))

    def test_missing_game_aborts_instead_of_wrong_window(self):
        with self.assertRaises(SourceError):
            select_appearances({'p'}, {('p','g','t'): [('xg', {'minutes_played': 1}, {})]}, {}, 10, dt.datetime.now(dt.timezone.utc))

    def test_fewer_appearances_and_missing_stat_families_retained(self):
        games = {'g': {'date_time_utc': '2026-01-01 18:00:00 UTC', 'home_team_id': 't', 'away_team_id': 'o', 'status': 'FullTime'}}
        result = select_appearances({'p'}, {('p','g','t'): [('xg', {'minutes_played': 1}, {})]}, games, 10, dt.datetime.now(dt.timezone.utc))
        self.assertEqual(len(result), 1)

    def test_nested_goalkeeper_values_and_null_zero(self):
        fields = list(flatten({'data': [{'action_type': 'Claiming', 'count_actions': 0, 'missing': None}]}))
        self.assertIn(('/data/0/count_actions', 'Claiming', 0, 'number'), fields)
        self.assertIn(('/data/0/missing', 'Claiming', None, 'null'), fields)
        self.assertEqual(unit_for('unfamiliar_stat'), '')


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = Client(Path(self.tmp.name) / 'cache.db')

    def tearDown(self):
        self.client.db.close()
        self.tmp.cleanup()

    def test_cached_replay_and_zero_network(self):
        body = b'[{"minutes_played":0}]'
        self.client.db.execute('INSERT INTO responses VALUES (?,?,?,?)', (BASE+'mls/test', utcnow(), hashlib.sha256(body).hexdigest(), gzip.compress(body)))
        self.client.db.commit()
        self.client.offline = True
        with patch('urllib.request.urlopen', side_effect=AssertionError('network')):
            data, meta = self.client.get('mls/test')
        self.assertEqual(data[0]['minutes_played'], 0)
        self.assertEqual(self.client.requests, 0)
        self.assertIn('retrieved_at_utc', meta)

    def test_offline_miss(self):
        self.client.offline = True
        with self.assertRaises(SourceError):
            self.client.get('mls/missing')

    def test_rate_limit_stops_without_retry(self):
        error = urllib.error.HTTPError(BASE, 429, 'rate limit', {'Retry-After':'60'}, None)
        with patch('urllib.request.urlopen', side_effect=error) as request:
            with self.assertRaisesRegex(SourceError, 'Retry-After=60'):
                self.client.get('mls/test')
            self.assertEqual(request.call_count, 1)
        self.assertEqual(self.client.db.execute('SELECT count(*) FROM responses').fetchone()[0], 0)

    def test_incremental_replaces_overlap_and_preserves_old_games(self):
        params = {'player_id': 'p', 'split_by_games': 'true'}
        old_meta = {'source_url': 'old', 'retrieved_at_utc': '2026-01-01T00:00:00+00:00', 'source_sha256': 'old'}
        new_meta = {'source_url': 'delta', 'retrieved_at_utc': '2026-01-05T00:00:00+00:00', 'source_sha256': 'new'}
        games = {'old': {'date_time_utc': '2025-01-01 00:00:00 UTC'},
                 'recent': {'date_time_utc': '2025-12-30 00:00:00 UTC'}}
        with patch.object(self.client, 'get', return_value=([{'game_id': 'old', 'value': 1}, {'game_id': 'recent', 'value': 2}], old_meta)):
            self.client.history('mls/test', games, **params)
        self.client.ttl = 0
        with patch.object(self.client, 'get', return_value=([{'game_id': 'recent', 'value': 3}], new_meta)) as query:
            result = self.client.history('mls/test', games, **params)
            self.assertEqual(query.call_args.kwargs['start_date'], '2025-12-02')
            self.assertIn('end_date', query.call_args.kwargs)
        self.assertEqual({row['game_id']: row['value'] for row, _ in result}, {'old': 1, 'recent': 3})
        self.client.offline = True
        with patch.object(self.client, 'get', side_effect=AssertionError('network')):
            self.assertEqual(self.client.history('mls/test', games, **params), result)

    def test_http200_error_object_rejected(self):
        with patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"error":"blocked"}')):
            with self.assertRaises(SourceError):
                self.client.get('mls/test')


if __name__ == '__main__':
    unittest.main()
