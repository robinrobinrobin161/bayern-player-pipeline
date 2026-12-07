import csv
import datetime as dt
import json
from collections import defaultdict
from pathlib import Path

from .client import Client, SourceError, utcnow

FAMILIES = {
    'player_xgoals': ('mls/players/xgoals', {'minimum_shots': 0, 'minimum_key_passes': 0}),
    'player_xpass': ('mls/players/xpass', {'minimum_passes': 0}),
    'player_goals_added': ('mls/players/goals-added', {'above_replacement': 'false'}),
    'player_goals_added_replacement': ('mls/players/goals-added', {'above_replacement': 'true'}),
    'goalkeeper_xgoals': ('mls/goalkeepers/xgoals', {'minimum_shots_faced': 0}),
    'goalkeeper_goals_added': ('mls/goalkeepers/goals-added', {'above_replacement': 'false'}),
    'goalkeeper_goals_added_replacement': ('mls/goalkeepers/goals-added', {'above_replacement': 'true'}),
}
META = {'player_id', 'game_id', 'team_id', 'season_name', 'general_position'}


def parse_date(value):
    return dt.datetime.strptime(value, '%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=dt.timezone.utc)


def flatten(value, path='', category='summary'):
    """Retain every scalar, including null and zero; preserve action-type categories."""
    if isinstance(value, dict):
        category = value.get('action_type', category)
        for key in sorted(value):
            yield from flatten(value[key], path + '/' + key, category)
    elif isinstance(value, list):
        if not value:
            yield path, category, [], 'json'
        for index, item in enumerate(value):
            yield from flatten(item, path + '/' + str(index), category)
    else:
        kind = 'null' if value is None else ('boolean' if isinstance(value, bool) else
               'number' if isinstance(value, (int, float)) else 'string')
        yield path, category, value, kind


def unit_for(metric):
    if metric == 'minutes_played':
        return 'minutes'
    if metric.endswith('_yds'):
        return 'yards'
    if metric in {'shots', 'shots_on_target', 'goals', 'key_passes', 'primary_assists',
                  'goals_plus_primary_assists', 'attempted_passes', 'shots_faced',
                  'goals_conceded', 'saves', 'count_actions'}:
        return 'count'
    # Unspecified units are deliberately not invented.
    return ''


def select_appearances(cohort, records, games, window, cutoff):
    found = defaultdict(list)
    for key, entries in records.items():
        pid, gid, tid = key
        if pid not in cohort:
            continue
        minutes = [r.get('minutes_played') for _, r, _ in entries
                   if isinstance(r.get('minutes_played'), (int, float)) and r['minutes_played'] > 0]
        if not minutes:
            continue
        if gid not in games:
            raise SourceError('Missing game metadata prevents chronological selection: ' + gid)
        game = games[gid]
        timestamp = parse_date(game['date_time_utc'])
        if timestamp > cutoff:
            continue
        if game.get('status') != 'FullTime':
            continue
        if tid not in {game['home_team_id'], game['away_team_id']}:
            raise SourceError('Player team does not match game teams: ' + str(key))
        found[pid].append((timestamp, key, sorted(set(minutes))))
    selected = []
    for pid in sorted(cohort):
        history = sorted(found[pid], key=lambda x: (x[0], x[1][1]), reverse=True)
        seen = set()
        for rank, (_, key, minutes) in enumerate(history[:window], 1):
            if key[1] in seen:
                raise SourceError('Conflicting team records for one player/game: ' + str(key))
            seen.add(key[1])
            selected.append((rank, key, minutes))
    return selected


def csv_write(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(config, offline=False, refresh=False, root=Path('.')):
    root = Path(root)
    client = Client(root / 'data/cache.sqlite3', config.get('cache_ttl_hours', 24),
                    config.get('request_interval_seconds', 2), config.get('max_requests', 40), offline, refresh)
    out = root / 'data/exports'
    out.mkdir(parents=True, exist_ok=True)
    try:
        return build(config, client, out)
    except Exception as exc:
        (out / 'last_failure.json').write_text(json.dumps({'failed_at_utc': utcnow(), 'error': str(exc),
            'note': 'Existing completed export has not been replaced.'}, indent=2), encoding='utf-8')
        raise
    finally:
        client.db.close()


def build(config, client, out):
    teams, team_meta = client.get('mls/teams')
    profiles, profile_meta = client.get('mls/players')
    team_names = {r['team_id']: r['team_name'] for r in teams}
    profile_map = {r['player_id']: r for r in profiles}
    tid, season = config['team_id'], str(config['cohort_season'])
    if tid not in team_names:
        raise SourceError('Unknown configured team: ' + tid)
    cohort, cohort_sources = set(), []
    for family in ('player_xgoals', 'goalkeeper_xgoals'):
        endpoint, filters = FAMILIES[family]
        rows, meta = client.get(endpoint, team_id=tid, season_name=season,
            split_by_games='true', split_by_teams='true', minimum_minutes=0, **filters)
        cohort_sources.append(meta)
        cohort.update(r['player_id'] for r in rows if (r.get('minutes_played') or 0) > 0)
    if not cohort:
        raise SourceError('No observed players for configured team/season.')
    # One league-wide game catalogue provides actual timestamps across all seasons.
    game_rows, game_meta = client.get('mls/games')
    games = {r['game_id']: r for r in game_rows}
    records, failures = defaultdict(list), []
    ids = sorted(cohort)
    for family, (endpoint, filters) in FAMILIES.items():
        for start in range(0, len(ids), 40):
            rows = client.history(endpoint, games, player_id=','.join(ids[start:start + 40]),
                split_by_games='true', split_by_teams='true', minimum_minutes=0, **filters)
            for row, meta in rows:
                if row.get('player_id') not in cohort:
                    raise SourceError('API ignored player filter: ' + endpoint)
                if not all(row.get(k) for k in ('player_id', 'game_id', 'team_id')):
                    raise SourceError('API did not return per-game/per-team IDs: ' + endpoint)
                records[(row['player_id'], row['game_id'], row['team_id'])].append((family, row, meta))
    # Source snapshot time, so offline replay is byte-for-byte reproducible.
    snapshot_time = max(m['retrieved_at_utc'] for m in client.sources.values())
    cutoff = dt.datetime.fromisoformat(snapshot_time)
    selected = select_appearances(cohort, records, games, int(config['window']), cutoff)
    appearance_rows, stat_rows, counts = [], [], defaultdict(int)
    for rank, key, minute_values in selected:
        pid, gid, player_team = key
        game, entries = games[gid], records[key]
        families = {f for f, _, _ in entries}
        is_gk = any(f.startswith('goalkeeper_') for f in families)
        expected = {'player_xgoals', 'player_xpass'} | ({
            'goalkeeper_xgoals', 'goalkeeper_goals_added', 'goalkeeper_goals_added_replacement'
        } if is_gk else {'player_goals_added', 'player_goals_added_replacement'})
        aid = pid + ':' + gid
        counts[pid] += 1
        home = game['home_team_id'] == player_team
        appearance_rows.append({
            'appearance_id': aid, 'player_id': pid, 'game_id': gid, 'recency_rank': rank,
            'player_name': profile_map.get(pid, {}).get('player_name'),
            'match_positions': '|'.join(sorted({r['general_position'] for _, r, _ in entries if r.get('general_position')})),
            'date_time_utc': game['date_time_utc'], 'competition': 'MLS',
            'season': game['season_name'], 'knockout_game': game.get('knockout_game'),
            'team_id': player_team, 'team_name': team_names.get(player_team, ''),
            'opponent_id': game['away_team_id'] if home else game['home_team_id'],
            'opponent_name': team_names.get(game['away_team_id'] if home else game['home_team_id'], ''),
            'home_away': 'home' if home else 'away', 'minutes_played': max(minute_values),
            'minutes_values_json': json.dumps(minute_values), 'minutes_conflict': len(minute_values) > 1,
            'is_goalkeeper': is_gk, 'available_families': '|'.join(sorted(families)),
            'missing_families': '|'.join(sorted(expected - families)),
            'source_last_updated_utc': game.get('last_updated_utc'),
            'game_source_url': game_meta['source_url'], 'game_retrieved_at_utc': game_meta['retrieved_at_utc'],
            'stat_sources_json': json.dumps([dict(family=f, **m) for f, _, m in entries], sort_keys=True)
        })
        seen = set()
        for family, row, meta in entries:
            if family in seen:
                raise SourceError('Duplicate family/player/game: ' + str(key) + family)
            seen.add(family)
            for field, value in sorted(row.items()):
                if field in META:
                    continue
                for path, category, scalar, kind in flatten(value, '/' + field):
                    metric = path.split('/')[-1]
                    stat_rows.append({'appearance_id': aid, 'player_id': pid, 'game_id': gid,
                        'family': family, 'category': category, 'metric': metric, 'json_pointer': path,
                        'value': '' if scalar is None else (json.dumps(scalar) if kind in {'boolean', 'json'} else scalar),
                        'value_type': kind, 'is_missing': scalar is None, 'unit': unit_for(metric), **meta})
    player_rows = []
    for pid in sorted(cohort):
        p = profile_map.get(pid, {})
        birth, age = p.get('birth_date'), None
        if birth:
            born = dt.date.fromisoformat(birth)
            today = dt.datetime.fromisoformat(profile_meta['retrieved_at_utc']).date()
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        height = None
        if p.get('height_ft') is not None and p.get('height_in') is not None:
            height = round((p['height_ft'] * 12 + p['height_in']) * 2.54, 2)
        player_rows.append({'player_id': pid, 'player_name': p.get('player_name'), 'birth_date': birth,
            'age_at_profile_retrieval': age, 'height_cm': height, 'weight_lb': p.get('weight_lb'),
            'nationality': p.get('nationality'), 'position': p.get('primary_general_position'),
            'cohort_team_id': tid, 'cohort_season': season, 'cohort_basis': 'observed_season_appearances_not_current_roster',
            'selected_appearances': counts[pid], 'profile_json': json.dumps(p, ensure_ascii=False, sort_keys=True),
            **profile_meta})
    if not appearance_rows:
        raise SourceError('No completed actual appearances could be selected.')
    report = {'snapshot_at_utc': snapshot_time, 'team': team_names[tid], 'cohort_season': season,
        'cohort_definition': 'Players with positive minutes for the team in this MLS season; NOT a verified current roster.',
        'competition_scope': 'MLS only; all available seasons and MLS clubs; regular season and playoffs.',
        'players': len(player_rows), 'appearances': len(appearance_rows), 'statistic_rows': len(stat_rows),
        'goalkeepers': sum(any(a['player_id'] == p['player_id'] and a['is_goalkeeper'] for a in appearance_rows) for p in player_rows),
        'players_with_full_window': sum(n == int(config['window']) for n in counts.values()),
        'players_with_fewer': [{'player_id': p['player_id'], 'name': p['player_name'], 'appearances': p['selected_appearances']} for p in player_rows if p['selected_appearances'] < int(config['window'])],
        'latest_selected_game_utc': max(a['date_time_utc'] for a in appearance_rows),
        'earliest_selected_game_utc': min(a['date_time_utc'] for a in appearance_rows),
        'appearances_with_missing_families': sum(bool(a['missing_families']) for a in appearance_rows),
        'minutes_conflicts': sum(a['minutes_conflict'] for a in appearance_rows),
        'null_statistic_values': sum(s['is_missing'] for s in stat_rows),
        'numeric_statistic_rows': sum(s['value_type'] == 'number' for s in stat_rows),
        'missing_profile_fields': {field: sum(p[field] in (None, '') for p in player_rows)
            for field in ('birth_date', 'height_cm', 'weight_lb', 'nationality', 'position')},
        'other_club_appearances': sum(a['team_id'] != tid for a in appearance_rows),
        'distinct_metrics': sorted({s['family'] + ':' + s['category'] + ':' + s['metric'] for s in stat_rows}),
        'source_family_rows': dict((f, sum(s['family'] == f for s in stat_rows)) for f in FAMILIES),
        'blocked_sources': failures, 'cohort_sources': cohort_sources,
        'sources': list(client.sources.values()), 'license': 'CC BY-SA 4.0; American Soccer Analysis',
        'limitations': ['No verified current roster; unused squad players cannot be discovered.',
            'All available scalar fields from seven ASA player-statistic endpoint variants; not all football statistics exist in ASA.',
            'Positive ASA minutes define participation; no independent lineup audit.',
            'Minutes are source values and may include stoppage time; unknown units stay blank.',
            'Completeness is relative to ASA records, not an independent fixture/appearance ledger.']}
    # Validate relational integrity before replacing successful output files.
    aids = {a['appearance_id'] for a in appearance_rows}
    assert len(aids) == len(appearance_rows)
    assert all(s['appearance_id'] in aids for s in stat_rows)
    assert all(p['selected_appearances'] <= int(config['window']) for p in player_rows)
    for filename, rows in [('players.csv', player_rows), ('appearances.csv', appearance_rows), ('match_stats.csv', stat_rows)]:
        tmp = out / (filename + '.tmp')
        csv_write(tmp, rows, list(rows[0]))
    for filename in ('players.csv', 'appearances.csv', 'match_stats.csv'):
        (out / (filename + '.tmp')).replace(out / filename)
    (out / 'run_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (out / 'last_failure.json').unlink(missing_ok=True)
    print(json.dumps({k: report[k] for k in ('players', 'appearances', 'statistic_rows', 'goalkeepers', 'players_with_full_window', 'latest_selected_game_utc', 'appearances_with_missing_families')}, ensure_ascii=False, indent=2))
    print('Network requests: %s; cache hits: %s' % (client.requests, client.hits))
    return report
