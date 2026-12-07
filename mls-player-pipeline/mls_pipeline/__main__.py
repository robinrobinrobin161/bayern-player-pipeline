import argparse
import json
from pathlib import Path
from .pipeline import run
from .client import SourceError

parser = argparse.ArgumentParser(description='Export last actual MLS appearances using the public ASA API.')
parser.add_argument('--config', default='config.json')
parser.add_argument('--offline', action='store_true')
parser.add_argument('--refresh', action='store_true', help='Refresh cached requests, including historical source corrections.')
args = parser.parse_args()
if args.offline and args.refresh:
    parser.error('--offline and --refresh cannot be combined')
try:
    run(json.loads(Path(args.config).read_text()), args.offline, args.refresh)
except (SourceError, ValueError, KeyError) as exc:
    parser.exit(1, 'Export stopped: %s\n' % exc)
