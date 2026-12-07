"""Transparent event aggregation, not a reconstruction of FotMob metrics.

Every output definition is exported in metric_dictionary.csv. Period 5
(penalty shoot-outs) is excluded. Zero means no matching event in this file.
"""
from collections import Counter

METRICS = [
    ('shots', 'Angriff', 'Shot', 'count', 'Count Shot events, excluding shoot-outs'),
    ('goals', 'Angriff', 'Shot / Goal', 'count', 'Shot outcome Goal; own goals excluded'),
    ('xg', 'Angriff', 'shot.statsbomb_xg', 'expected_goals', 'Sum shot.statsbomb_xg; NULL if any shot lacks xG'),
    ('passes', 'Hauptstatistiken', 'Pass', 'count', 'Count Pass events'),
    ('passes_completed', 'Hauptstatistiken', 'Pass / Complete', 'count', 'Pass with no outcome field'),
    ('pass_completion_pct', 'Hauptstatistiken', 'Pass completion', 'percent', '100 * completed / passes; NULL if no passes'),
    ('key_passes', 'Angriff', 'pass.shot_assist', 'count', 'Pass with shot_assist=true'),
    ('assists', 'Angriff', 'pass.goal_assist', 'count', 'Pass with goal_assist=true'),
    ('crosses', 'Angriff', 'pass.cross', 'count', 'Pass with cross=true'),
    ('carries', 'Angriff', 'Carry', 'count', 'Count Carry events'),
    ('dribbles', 'Zweikämpfe', 'Dribble', 'count', 'Count Dribble events'),
    ('dribbles_completed', 'Zweikämpfe', 'Dribble / Complete', 'count', 'Dribble outcome Complete'),
    ('duels', 'Zweikämpfe', 'Duel', 'count', 'Count Duel events; not all physical contests'),
    ('tackles', 'Verteidigung', 'Duel / Tackle', 'count', 'Duel type Tackle'),
    ('interceptions', 'Verteidigung', 'Interception', 'count', 'Count Interception events, all outcomes'),
    ('blocks', 'Verteidigung', 'Block', 'count', 'Count Block events'),
    ('clearances', 'Verteidigung', 'Clearance', 'count', 'Count Clearance events'),
    ('recoveries', 'Verteidigung', 'Ball Recovery', 'count', 'Count Ball Recovery events, all outcomes'),
    ('pressures', 'Verteidigung', 'Pressure', 'count', 'Count Pressure events'),
    ('fouls_committed', 'Zweikämpfe', 'Foul Committed', 'count', 'Count Foul Committed events'),
    ('fouls_won', 'Zweikämpfe', 'Foul Won', 'count', 'Count Foul Won events'),
    ('gk_actions', 'Torwart', 'Goal Keeper', 'count', 'Count Goal Keeper events; goalkeeper appearances only'),
    ('gk_saves', 'Torwart', 'Goal Keeper / Shot Saved', 'count', 'Goalkeeper type Shot Saved or Penalty Saved; not a provider rating'),
]


def aggregate(events, player_id, goalkeeper=False):
    own = [e for e in events if e.get('player', {}).get('id') == player_id and e.get('period', 1) <= 4]
    counts = Counter(e['type']['name'] for e in own)
    shots = [e['shot'] for e in own if e['type']['name'] == 'Shot']
    passes = [e['pass'] for e in own if e['type']['name'] == 'Pass']
    values = {
        'shots': counts['Shot'], 'goals': sum(s.get('outcome', {}).get('name') == 'Goal' for s in shots),
        'xg': round(sum(s['statsbomb_xg'] for s in shots), 8) if all(s.get('statsbomb_xg') is not None for s in shots) else None,
        'passes': counts['Pass'], 'passes_completed': sum('outcome' not in p for p in passes),
        'key_passes': sum(p.get('shot_assist') is True for p in passes),
        'assists': sum(p.get('goal_assist') is True for p in passes),
        'crosses': sum(p.get('cross') is True for p in passes),
        'carries': counts['Carry'], 'dribbles': counts['Dribble'],
        'dribbles_completed': sum(e.get('dribble', {}).get('outcome', {}).get('name') == 'Complete' for e in own),
        'duels': counts['Duel'], 'tackles': sum(e.get('duel', {}).get('type', {}).get('name') == 'Tackle' for e in own),
        'interceptions': counts['Interception'], 'blocks': counts['Block'], 'clearances': counts['Clearance'],
        'recoveries': counts['Ball Recovery'], 'pressures': counts['Pressure'],
        'fouls_committed': counts['Foul Committed'], 'fouls_won': counts['Foul Won'],
        'gk_actions': counts['Goal Keeper'] if goalkeeper else None,
        'gk_saves': sum(e.get('goalkeeper', {}).get('type', {}).get('name') in ('Shot Saved', 'Penalty Saved') for e in own) if goalkeeper else None,
    }
    values['pass_completion_pct'] = round(100 * values['passes_completed'] / values['passes'], 4) if values['passes'] else None
    return [dict(stat_key=key, category=category, label=label, unit=unit, value=values[key],
                 definition=definition, derivation='aggregated_from_statsbomb_events')
            for key, category, label, unit, definition in METRICS]


def seconds(value):
    parts = list(map(float, value.split(':')))
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def minutes_played(positions, events):
    """Union position intervals on elapsed playing clock, including stoppage time.

    Source lineup times use cumulative nominal minutes. Event timestamps are
    relative to each half. Period-aware conversion avoids losing first-half
    stoppage time or double-counting tactical position changes.
    """
    lengths = {}
    for e in events:
        if e['type']['name'] == 'Half End' and 1 <= e['period'] <= 4:
            lengths[e['period']] = max(lengths.get(e['period'], 0), seconds(e['timestamp']))
    if not lengths or not positions or any(p not in lengths for p in range(1, max(lengths) + 1)):
        return None
    offsets = {p: sum(lengths[q] for q in lengths if q < p) for p in lengths}
    nominal = {1: 0, 2: 45 * 60, 3: 90 * 60, 4: 105 * 60}
    total = sum(lengths.values())

    def elapsed(clock, period):
        if period not in lengths:
            raise ValueError('Missing period endpoint')
        relative = seconds(clock) - nominal[period]
        if relative < -1 or relative > lengths[period] + 1:
            raise ValueError('Position clock outside period')
        return offsets[period] + min(lengths[period], max(0, relative))

    try:
        intervals = sorted((elapsed(p['from'], p['from_period']),
                            elapsed(p['to'], p['to_period']) if p.get('to') is not None else total)
                           for p in positions if p.get('from_period', 5) <= 4)
    except (ValueError, KeyError, TypeError):
        return None
    if not intervals or any(end < start for start, end in intervals):
        return None
    merged = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return round(sum(end - start for start, end in merged) / 60, 3)
