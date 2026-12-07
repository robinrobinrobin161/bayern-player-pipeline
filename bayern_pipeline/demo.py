"""Read the generated CSVs without an extra dependency: seminar terminal demo."""
import argparse
import csv
import json
from pathlib import Path


def read(path):
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--player', default='Harry Kane')
    parser.add_argument('--output-dir', default='data/exports')
    args = parser.parse_args()
    root = Path(args.output_dir)
    report = json.loads((root / 'run_report.json').read_text())
    people = [p for p in read(root / 'players.csv') if args.player.casefold() in p['name'].casefold()]
    if len(people) != 1:
        raise SystemExit('Specify one player; matches: ' + ', '.join(p['name'] for p in people))
    player = people[0]
    stats = {(s['match_id'], s['stat_key']): s['value'] for s in read(root / 'match_stats.csv') if s['player_id'] == player['player_id']}
    print('StatsBomb Open Data | HISTORICAL / PARTIAL SOURCE COVERAGE')
    print(player['name'], '| newest observed match in dataset:', report['newest_observed_match'])
    print('Date       Competition           Team                Min     Goals   xG      Passes')
    for a in read(root / 'appearances.csv'):
        if a['player_id'] == player['player_id']:
            vals = [stats.get((a['match_id'], key), '') or 'NULL' for key in ('goals', 'xg', 'passes')]
            print('%-10s %-21s %-19s %-7s %-7s %-7s %s' % (a['match_date'], a['competition'], a['team'], a['minutes'] or 'NULL', *vals))
    print('Window = latest AVAILABLE appearances in configured source, not latest actual matches.')


if __name__ == '__main__':
    main()
