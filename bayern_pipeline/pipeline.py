import csv
import hashlib
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from .store import Client, SourceError, Store, now
from .stats import METRICS, aggregate, minutes_played

PLAYER_FIELDS = 'source player_id name nationality positions roster_team_ids roster_basis roster_last_observed date_of_birth age_at_fetch height_cm market_value market_value_currency preferred_foot missing_fields source_url fetched_at source_sha256'.split()
APPEARANCE_FIELDS = 'source player_id match_id window_rank match_date kickoff_source kickoff_timezone competition_id competition season team_id team opponent_id opponent venue started minutes minutes_method stats_status lineup_source_url lineup_fetched_at match_source_url match_fetched_at source_version'.split()
STAT_FIELDS = 'source player_id match_id category stat_key label value unit derivation source_url fetched_at source_sha256'.split()


def write_csv(path, fields, records):
    with path.open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for r in records:
            writer.writerow({k: json.dumps(r[k], ensure_ascii=False) if isinstance(r.get(k), (list, dict)) else r.get(k) for k in fields})


def window(records, size):
    keys, groups = set(), defaultdict(list)
    for r in records:
        key = (r['player_id'], r['match_id'])
        if key in keys:
            raise ValueError('Duplicate player-match in source scope')
        keys.add(key)
        groups[r['player_id']].append(r)
    result = []
    for pid in sorted(groups):
        ordered = sorted(groups[pid], key=lambda r: (r['match_date'], r['kickoff_source'], r['match_id']), reverse=True)
        result.extend(dict(r, window_rank=i) for i, r in enumerate(ordered[:size], 1))
    return result


def validate(players, appearances, stats, size):
    ids = {p['player_id'] for p in players}
    if len(ids) != len(players):
        raise ValueError('Duplicate player')
    keys, groups = set(), defaultdict(list)
    for a in appearances:
        key = (a['player_id'], a['match_id'])
        if a['player_id'] not in ids or key in keys:
            raise ValueError('Appearance key/foreign key failure')
        keys.add(key)
        groups[a['player_id']].append(a)
        if a['minutes'] is not None and not 0 <= a['minutes'] <= 160:
            raise ValueError('Minutes outside plausible range')
    for group in groups.values():
        if len(group) > size or [a['window_rank'] for a in group] != list(range(1, len(group) + 1)):
            raise ValueError('Window/rank failure')
        times = [(a['match_date'], a['kickoff_source'], a['match_id']) for a in group]
        if times != sorted(times, reverse=True):
            raise ValueError('Chronology failure')
    skeys = set()
    for s in stats:
        key = (s['player_id'], s['match_id'], s['stat_key'])
        if key[:2] not in keys or key in skeys:
            raise ValueError('Statistic key/foreign key failure')
        skeys.add(key)


class Pipeline:
    def __init__(self, config, offline=False, refresh=False):
        self.config = config
        self.store = Store(config['database'])
        self.client = Client(self.store, config.get('request_interval_seconds', 1), config.get('max_requests', 400), offline)
        self.refresh = refresh
        self.repo = config.get('upstream_repository', 'statsbomb/open-data')
        if self.repo not in ('statsbomb/open-data', 'hudl/open-data'):
            raise ValueError('Only the official StatsBomb Open Data repository is supported')
        self.errors, self.used = [], {}

    def resolve(self):
        ref = self.config.get('upstream_ref', 'master')
        if re.fullmatch(r'[0-9a-f]{40}', ref):
            self.commit = ref
        else:
            data, _ = self.client.json('https://api.github.com/repos/%s/commits/%s' % (self.repo, ref), self.repo + ':ref:' + ref, refresh=True)
            self.commit = data['sha']
        self.base = 'https://raw.githubusercontent.com/%s/%s/' % (self.repo, self.commit)

    def fetch(self, path, version=None):
        key = self.repo + ':' + path + ':' + (version or self.commit)
        data, meta = self.client.json(self.base + path, key, refresh=self.refresh)
        self.used[path] = meta
        return data, meta

    def run(self, as_of=None):
        cutoff = as_of or datetime.now(timezone.utc).date().isoformat()
        datetime.strptime(cutoff, '%Y-%m-%d')
        size = self.config.get('window_size', 10)
        if type(size) is not int or size < 1:
            raise ValueError('window_size must be positive')
        self.resolve()
        print('Upstream commit:', self.commit, flush=True)
        competitions, _ = self.fetch('data/competitions.json')
        pairs = {tuple(p) for p in self.config['history_competitions']}
        roster_pair = (self.config['roster_competition_id'], self.config['roster_season_id'])
        pairs.add(roster_pair)
        available = {(c['competition_id'], c['season_id']) for c in competitions}
        if pairs - available:
            raise ValueError('Configured competitions unavailable: ' + str(pairs - available))
        matches = {}
        for competition, season in sorted(pairs):
            items, meta = self.fetch('data/matches/%s/%s.json' % (competition, season))
            for m in items:
                if m['match_date'] <= cutoff and m['match_status'] == 'available':
                    matches[m['match_id']] = dict(m, _provenance=meta)
        teams = set(self.config['team_ids'])
        roster_matches = sorted([m for m in matches.values() if (m['competition']['competition_id'], m['season']['season_id']) == roster_pair
                                 and any(m[s + '_team'][s + '_team_id'] in teams for s in ('home', 'away'))],
                                key=lambda m: (m['match_date'], m['kick_off'], m['match_id']))
        if not roster_matches:
            raise SourceError('No roster matches for configured teams and cutoff')
        players, roster_lineups = {}, {}
        for m in roster_matches:
            lineup, meta = self.fetch('data/lineups/%s.json' % m['match_id'], m['last_updated'])
            roster_lineups[m['match_id']] = (lineup, meta)
            for team in lineup:
                if team['team_id'] not in teams:
                    continue
                for p in team['lineup']:
                    pid = p['player_id']
                    previous = players.get(pid, {})
                    players[pid] = dict(source='statsbomb', player_id=pid, name=p['player_name'], nationality=p.get('country', {}).get('name'),
                        positions=sorted(set(previous.get('positions', []) + [x['position'] for x in p.get('positions', [])])),
                        roster_team_ids=sorted(set(previous.get('roster_team_ids', []) + [team['team_id']])),
                        roster_basis='observed_matchday_union_%s' % m['season']['season_name'], roster_last_observed=m['match_date'],
                        missing_fields='date_of_birth;age_at_fetch;height_cm;market_value;market_value_currency;preferred_foot', **meta)
        print('Historical Bayern cohort:', len(players), '| indexed matches:', len(matches), flush=True)
        records, scanned = [], 0
        for index, m in enumerate(sorted(matches.values(), key=lambda m: (m['match_date'], m['match_id'])), 1):
            try:
                lineup, meta = roster_lineups.get(m['match_id']) or self.fetch('data/lineups/%s.json' % m['match_id'], m['last_updated'])
            except SourceError as error:
                self.errors.append({'match_id': m['match_id'], 'stage': 'lineup', 'error': str(error)})
                continue
            scanned += 1
            for team in lineup:
                home = team['team_id'] == m['home_team']['home_team_id']
                side = 'away' if home else 'home'
                opp = m[side + '_team']
                for p in team['lineup']:
                    positions = [pos for pos in p.get('positions', []) if pos.get('from_period', 5) <= 4]
                    if p['player_id'] not in players or not positions:
                        continue
                    a = dict(source='statsbomb', player_id=p['player_id'], match_id=m['match_id'], match_date=m['match_date'],
                        kickoff_source=m['match_date'] + 'T' + m['kick_off'], kickoff_timezone='unspecified_by_source',
                        competition_id=m['competition']['competition_id'], competition=m['competition']['competition_name'], season=m['season']['season_name'],
                        team_id=team['team_id'], team=team['team_name'], opponent_id=opp[side + '_team_id'], opponent=opp[side + '_team_name'],
                        venue='home_designation' if home else 'away_designation', started=any(pos.get('start_reason') == 'Starting XI' for pos in positions),
                        minutes=None, minutes_method='position_intervals_including_stoppage_time', stats_status='not_loaded',
                        lineup_source_url=meta['source_url'], lineup_fetched_at=meta['fetched_at'],
                        match_source_url=m['_provenance']['source_url'], match_fetched_at=m['_provenance']['fetched_at'],
                        source_version=m['last_updated'], _positions=positions)
                    records.append(a)
                    self.store.observation(a['player_id'], a['match_id'], a['source_version'], a)
            if index % 20 == 0:
                print('Lineups scanned: %s/%s | appearances: %s' % (index, len(matches), len(records)), flush=True)
        selected = window(records, size)
        by_match = defaultdict(list)
        for a in selected:
            by_match[a['match_id']].append(a)
        stats, event_count = [], 0
        for index, (mid, appearances) in enumerate(sorted(by_match.items()), 1):
            m = matches[mid]
            try:
                events, meta = self.fetch('data/events/%s.json' % mid, m['last_updated'])
                if not events or not any(e['type']['name'] == 'Half End' and 2 <= e['period'] <= 4 for e in events):
                    raise SourceError('Empty/incomplete event file: no second-half endpoint')
            except SourceError as error:
                self.errors.append({'match_id': mid, 'stage': 'events', 'error': str(error)})
                for a in appearances:
                    a['stats_status'] = 'missing'
                continue
            event_count += len(events)
            for a in appearances:
                a['minutes'] = minutes_played(a['_positions'], events)
                a['stats_status'] = 'derived_from_events'
                gk = any(pos['position'] == 'Goalkeeper' for pos in a['_positions'])
                for metric in aggregate(events, a['player_id'], gk):
                    stats.append(dict(metric, source='statsbomb', player_id=a['player_id'], match_id=mid, **meta))
                self.store.observation(a['player_id'], mid, a['source_version'], a)
            if index % 10 == 0:
                print('Event files aggregated: %s/%s' % (index, len(by_match)), flush=True)
        player_rows = [players[pid] for pid in sorted(players)]
        for p in player_rows:
            if not p['positions']:
                p['missing_fields'] += ';positions'
            if not p.get('nationality'):
                p['missing_fields'] += ';nationality'
        validate(player_rows, selected, stats, size)
        by_player = defaultdict(list)
        for a in selected:
            by_player[a['player_id']].append(a)
        counts = dict(players=len(players), indexed_matches=len(matches), roster_matches=len(roster_matches), scanned_lineups=scanned,
            observed_appearances=len(records), exported_appearances=len(selected), exported_match_stats=len(stats),
            event_files_requested=len(by_match), events_processed=event_count,
            players_with_full_window=sum(len(v) == size for v in by_player.values()), players_without_appearance=sum(pid not in by_player for pid in players),
            goalkeeper_appearances=sum(any(p['position'] == 'Goalkeeper' for p in a['_positions']) for a in selected),
            appearances_missing_stats=sum(a['stats_status'] == 'missing' for a in selected), appearances_missing_minutes=sum(a['minutes'] is None for a in selected))
        report = dict(generated_at=now(), as_of=cutoff, source='StatsBomb Open Data', source_repository=self.repo, upstream_commit=self.commit,
            config=self.config, counts=counts, status='partial_source_coverage' if not self.errors else 'partial_with_fetch_errors', validation='passed',
            http=dict(downloads=self.client.downloads, cache_hits=self.client.cache_hits, bytes=self.client.bytes_downloaded),
            newest_observed_match=max((a['match_date'] for a in records), default=None), oldest_exported_match=min((a['match_date'] for a in selected), default=None),
            limitations=['Historical matchday roster union, not the current/full registered Bayern squad.',
                'Last 10 observed appearances in configured open competitions; not globally latest actual appearances.',
                'No guarantee of new weekly Bayern matches; updates ingest upstream additions/corrections only.',
                'Birth date, height, market value and preferred foot absent; NULL, never invented.',
                'Kickoff timezone unspecified; source calendar ordering, not proven UTC.',
                'Home/away is the source designation, including neutral tournament venues.',
                'Minutes derived including stoppage time; not rounded provider minutes.',
                'Event-derived metrics are documented aggregates, not FotMob ratings.'], errors=self.errors,
            players=[dict(player_id=p['player_id'], name=p['name'], appearances=len(by_player[p['player_id']]),
                latest_match=max((a['match_date'] for a in by_player[p['player_id']]), default=None),
                teams=sorted({a['team'] for a in by_player[p['player_id']]}), competitions=sorted({a['competition'] for a in by_player[p['player_id']]}),
                window_status='ten_observed' if len(by_player[p['player_id']]) == size else 'fewer_observed', missing_fields=p['missing_fields']) for p in player_rows], sources=self.used)
        self.publish(player_rows, selected, stats, report)
        return report

    def publish(self, players, appearances, stats, report):
        output = Path(self.config['output_dir'])
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        snapshot = output / 'runs' / run_id
        snapshot.mkdir(parents=True, exist_ok=True)
        datasets = [('players.csv', PLAYER_FIELDS, players), ('appearances.csv', APPEARANCE_FIELDS, appearances), ('match_stats.csv', STAT_FIELDS, stats),
            ('metric_dictionary.csv', ['stat_key', 'category', 'label', 'unit', 'definition'],
             [dict(zip(['stat_key', 'category', 'label', 'unit', 'definition'], m)) for m in METRICS])]
        report['run_id'], report['csv_sha256'] = run_id, {}
        for name, fields, rows in datasets:
            write_csv(snapshot / name, fields, rows)
            report['csv_sha256'][name] = hashlib.sha256((snapshot / name).read_bytes()).hexdigest()
        (snapshot / 'run_report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        for name in [d[0] for d in datasets] + ['run_report.json']:
            temp = output / (name + '.tmp')
            temp.write_bytes((snapshot / name).read_bytes())
            os.replace(temp, output / name)
        with self.store.db:
            self.store.db.execute('INSERT INTO runs VALUES(?,?)', (run_id, json.dumps(report)))
        print(json.dumps(report['counts'], indent=2), flush=True)
