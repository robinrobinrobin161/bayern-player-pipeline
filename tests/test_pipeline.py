"""All fixtures here are synthetic test inputs, never production data."""
import contextlib
import copy
import csv
import io
import gzip
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from bayern_pipeline.pipeline import Pipeline, validate, window
from bayern_pipeline.stats import aggregate, minutes_played
from bayern_pipeline.store import Client, SourceError, Store


def event(kind, period=1, **fields):
    return dict(type={'name': kind}, period=period, player={'id': 1}, **fields)


def endpoints():
    return [event('Half End', 1, timestamp='00:47:00.000'), event('Half End', 2, timestamp='00:49:00.000')]


def position(start='00:00', end=None, first=1, last=None, reason='Starting XI', role='Goalkeeper'):
    return dict(position=role, **{'from': start, 'to': end, 'from_period': first, 'to_period': last, 'start_reason': reason})


class MetricsTests(unittest.TestCase):
    def test_minutes_include_first_half_stoppage(self):
        self.assertEqual(minutes_played([position()], endpoints()), 96)
        self.assertEqual(minutes_played([position('60:00', first=2, reason='Substitution')], endpoints()), 34)

    def test_tactical_intervals_are_merged(self):
        p = [position(end='60:00', last=2), position('60:00', first=2)]
        self.assertEqual(minutes_played(p, endpoints()), 96)

    def test_extra_time_not_shootout(self):
        e = endpoints() + [event('Half End', 3, timestamp='00:16:00'), event('Half End', 4, timestamp='00:17:00'), event('Half End', 5, timestamp='00:10:00')]
        self.assertEqual(minutes_played([position()], e), 129)

    def test_bad_or_missing_clock_is_null(self):
        self.assertIsNone(minutes_played([position()], []))
        self.assertIsNone(minutes_played([position('12:00', first=2)], endpoints()))

    def test_zero_and_null_and_goalkeeper(self):
        values = {s['stat_key']: s['value'] for s in aggregate([], 1)}
        self.assertEqual(values['shots'], 0)
        self.assertIsNone(values['pass_completion_pct'])
        self.assertIsNone(values['gk_saves'])
        self.assertEqual(next(s['value'] for s in aggregate([], 1, True) if s['stat_key'] == 'gk_saves'), 0)

    def test_shootout_excluded_and_missing_xg_not_zero(self):
        e = [event('Shot', shot={'outcome': {'name': 'Goal'}, 'statsbomb_xg': 0.2}),
             event('Shot', 5, shot={'outcome': {'name': 'Goal'}, 'statsbomb_xg': 0.8})]
        values = {s['stat_key']: s['value'] for s in aggregate(e, 1)}
        self.assertEqual((values['shots'], values['goals'], values['xg']), (1, 1, 0.2))
        e.append(event('Shot', shot={}))
        self.assertIsNone(next(s['value'] for s in aggregate(e, 1) if s['stat_key'] == 'xg'))

    def test_completed_passes_and_saves(self):
        e = [event('Pass', **{'pass': {}}), event('Pass', **{'pass': {'outcome': {'name': 'Incomplete'}}}),
             event('Goal Keeper', goalkeeper={'type': {'name': 'Shot Saved'}})]
        values = {s['stat_key']: s['value'] for s in aggregate(e, 1, True)}
        self.assertEqual(values['pass_completion_pct'], 50)
        self.assertEqual(values['gk_saves'], 1)

    def test_window_across_teams_and_seasons(self):
        records = [dict(player_id=1, match_id=i, match_date='2024-01-%02d' % i, kickoff_source='12:00', team_id=i % 2, competition_id=i % 3) for i in range(1, 13)]
        selected = window(records, 10)
        self.assertEqual([r['match_id'] for r in selected], list(range(12, 2, -1)))
        with self.assertRaises(ValueError):
            window(records + [records[0]], 10)


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.temp.name) / 'cache.db'))

    def tearDown(self):
        self.store.db.close()
        self.temp.cleanup()

    def test_persistent_cache_and_offline(self):
        c = Client(self.store)
        with patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"real": false}')) as request:
            data, meta = c.json('https://raw.githubusercontent.com/test.json', 'test')
            c2 = Client(self.store, offline=True)
            self.assertEqual(c2.json('https://raw.githubusercontent.com/test.json', 'test'), (data, meta))
            self.assertEqual(request.call_count, 1)
            with self.assertRaises(SourceError):
                c2.json('https://raw.githubusercontent.com/other.json', 'missing')

    def test_compressed_http_response(self):
        c = Client(self.store)
        response = io.BytesIO(gzip.compress(b'{"compressed": true}'))
        response.headers = {'Content-Encoding': 'gzip'}
        with patch('urllib.request.urlopen', return_value=response):
            value, meta = c.json('https://raw.githubusercontent.com/compressed.json', 'gzip-test')
            self.assertTrue(value['compressed'])
        self.assertEqual(Client(self.store, offline=True).json('', 'gzip-test')[0], value)

    def test_429_and_403_stop_followup(self):
        url = 'https://raw.githubusercontent.com/test.json'
        for code in (429, 403):
            self.store.state('blocked:raw.githubusercontent.com', 0)
            c = Client(self.store)
            error = urllib.error.HTTPError(url, code, 'stop', {'Retry-After': '7200'}, None)
            with patch('urllib.request.urlopen', side_effect=error) as request, patch('time.sleep'):
                with self.assertRaises(SourceError):
                    c.json(url, 'missing')
                with self.assertRaises(SourceError):
                    c.json(url, 'missing')
                self.assertEqual(request.call_count, 1)

    def test_request_budget_and_host_allowlist(self):
        c = Client(self.store, max_requests=0)
        with self.assertRaises(SourceError):
            c.json('https://raw.githubusercontent.com/test.json', 'test')
        with self.assertRaises(SourceError):
            c.json('https://not-approved.invalid/test', 'test')


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = dict(database=str(self.root / 'db.sqlite3'), output_dir=str(self.root / 'out'),
                           team_ids=[169], roster_competition_id=9, roster_season_id=281,
                           history_competitions=[[9, 281], [55, 282]], window_size=10)
        self.pipeline = Pipeline(self.config)
        self.fail_events = False
        self.bench_only = False

    def tearDown(self):
        self.pipeline.store.db.close()
        self.temp.cleanup()

    def fetch(self, path, version=None):
        meta = dict(source_url='https://raw.githubusercontent.com/synthetic/' + path, fetched_at='2024-07-01T00:00:00Z', source_sha256='test')
        if path == 'data/competitions.json':
            return [dict(competition_id=9, season_id=281), dict(competition_id=55, season_id=282)], meta
        if path.startswith('data/matches/'):
            national = '/55/' in path
            home_id = 100 if national else 169
            return [dict(match_id=2 if national else 1, match_date='2024-06-01' if national else '2024-02-01', kick_off='12:00:00',
                         competition=dict(competition_id=55 if national else 9, competition_name='Synthetic National' if national else 'Synthetic League'),
                         season=dict(season_id=282 if national else 281, season_name='2024'),
                         home_team=dict(home_team_id=home_id, home_team_name='Synthetic Home'),
                         away_team=dict(away_team_id=200, away_team_name='Synthetic Away'), match_status='available', last_updated='v1')], meta
        if path.startswith('data/lineups/'):
            return [dict(team_id=100 if path.endswith('/2.json') else 169, team_name='Synthetic Team', lineup=[
                dict(player_id=1, player_name='SYNTHETIC Keeper', country={'name': 'Synthetic'}, positions=[] if self.bench_only else [position()]),
                dict(player_id=2, player_name='SYNTHETIC Unused Bench', country={'name': 'Synthetic'}, positions=[])])], meta
        if self.fail_events and path.endswith('/2.json'):
            raise SourceError('Synthetic missing file')
        return endpoints() + [event('Shot', shot={'statsbomb_xg': 0.2, 'outcome': {'name': 'Off T'}})], meta

    def run_pipeline(self):
        def resolve():
            self.pipeline.commit = 'a' * 40
        with patch.object(self.pipeline, 'resolve', resolve), patch.object(self.pipeline, 'fetch', self.fetch), contextlib.redirect_stdout(io.StringIO()):
            return self.pipeline.run('2024-07-01')

    def test_end_to_end_and_idempotent(self):
        first = self.run_pipeline()
        second = self.run_pipeline()
        self.assertEqual(first['csv_sha256'], second['csv_sha256'])
        self.assertEqual(first['counts']['players'], 2)
        self.assertEqual(first['counts']['exported_appearances'], 2)
        self.assertEqual(first['counts']['players_without_appearance'], 1)
        self.assertEqual(first['counts']['exported_match_stats'], 46)
        self.assertEqual(self.pipeline.store.db.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 2)

    def test_missing_stats_preserves_latest_appearance(self):
        self.fail_events = True
        report = self.run_pipeline()
        self.assertEqual(report['counts']['exported_appearances'], 2)
        self.assertEqual(report['counts']['appearances_missing_stats'], 1)
        self.assertEqual(report['counts']['exported_match_stats'], 23)

    def test_corrected_bench_removed_and_history_retained(self):
        self.run_pipeline()
        self.bench_only = True
        report = self.run_pipeline()
        self.assertEqual(report['counts']['exported_appearances'], 0)
        self.assertEqual(self.pipeline.store.db.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
