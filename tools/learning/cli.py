"""Generate, publish or retrieve immutable mShogi training datasets."""
import argparse
import json
import time
from pathlib import Path
from tools.experiments.core import decode
from .assets import Dataset, cloud, fetch, publish
from .generate import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    gen = subs.add_parser('generate')
    gen.add_argument('--openings', required=True, type=Path)
    gen.add_argument('--reserved', required=True, type=Path)
    gen.add_argument('--settings', required=True, type=Path)
    gen.add_argument('--seed', required=True, type=int)
    gen.add_argument('--parent', action='append', default=[])
    gen.add_argument('--parent-generation')
    gen.add_argument('--batch-size', type=int, default=8)
    pub = subs.add_parser('publish')
    get = subs.add_parser('fetch')
    get.add_argument('--game', default='chess')
    get.add_argument('--profile', default='mshogi.chess.match.v1')
    for sub in (pub, get):
        sub.add_argument('dataset_id')
    for sub in (gen, pub, get):
        sub.add_argument('--root', required=True, type=Path, help='local directory of content-addressed datasets')
    args = parser.parse_args()
    if args.command == 'generate':
        start = time.monotonic()
        dataset_id = generate(args.root, args.openings, args.reserved, decode(args.settings.read_bytes()),
                              args.seed, args.parent, args.parent_generation, args.batch_size)
        m = Dataset(args.root, dataset_id).manifest
        print(json.dumps(dict(dataset_id=dataset_id, seconds=time.monotonic()-start, counts=m['counts'], skips=m['skips'])))
    elif args.command == 'publish':
        m = Dataset(args.root, args.dataset_id).manifest
        publish(args.root, args.dataset_id, cloud(m['game'], m['profile']))
    else:
        fetch(args.root, args.dataset_id, cloud(args.game, args.profile))


if __name__ == '__main__':
    main()
