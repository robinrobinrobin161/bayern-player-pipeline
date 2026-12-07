import argparse
import json
import sys
from pathlib import Path
from .pipeline import Pipeline
from .store import SourceError


def main():
    parser = argparse.ArgumentParser(description='Bayern research pipeline using StatsBomb Open Data')
    parser.add_argument('--config', default='config.json')
    parser.add_argument('--offline', action='store_true', help='Replay cache without network')
    parser.add_argument('--refresh', action='store_true', help='Re-fetch all requested JSON')
    parser.add_argument('--as-of', help='Source calendar cutoff YYYY-MM-DD; default today UTC')
    parser.add_argument('--ref', help='Upstream commit SHA or branch')
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    if args.ref:
        config['upstream_ref'] = args.ref
    pipeline = None
    try:
        pipeline = Pipeline(config, args.offline, args.refresh)
        report = pipeline.run(args.as_of)
        return 2 if report['errors'] else 0
    except (SourceError, ValueError, KeyError, TypeError, OSError) as exc:
        output = Path(config['output_dir'])
        output.mkdir(parents=True, exist_ok=True)
        (output / 'last_failure.json').write_text(json.dumps({'error': str(exc), 'previous_exports_preserved': True}, indent=2) + '\n')
        print('Run failed; previous exports retained:', exc, file=sys.stderr)
        return 1
    finally:
        if pipeline:
            pipeline.store.db.close()


if __name__ == '__main__':
    sys.exit(main())
