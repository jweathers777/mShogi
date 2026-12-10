"""Generate, publish or retrieve datasets, model exports and generation records."""
import argparse
import json
import time
from pathlib import Path
from tools.experiments.core import decode, encode
from . import lifecycle
from .assets import Dataset, cloud, fetch, publish
from .chess_template import synthetic
from .generate import generate


def _output(value):
    print(encode(value).decode(), flush=True)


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
    model = subs.add_parser('record-model', help='publish a format-2 model export')
    model.add_argument('--model', type=Path, required=True)
    model.add_argument('--training', type=Path, required=True,
                       help='JSON with datasets and config.parent_generation')
    model.add_argument('--selection', type=Path, required=True, help='JSON that records the selection')
    record = subs.add_parser('record-generation')
    record.add_argument('--record', type=Path, required=True)
    record.add_argument('--engine', type=Path)
    fetch_model = subs.add_parser('fetch-model')
    fetch_model.add_argument('model_id')
    fetch_model.add_argument('export_id')
    fetch_generation = subs.add_parser('fetch-generation')
    fetch_generation.add_argument('generation_id')
    fixture = subs.add_parser('synthetic', help='write the synthetic format-2 fixture')
    fixture.add_argument('--out', type=Path, required=True)
    for sub in (gen, pub, get, model, record, fetch_model, fetch_generation):
        sub.add_argument('--root', required=True, type=Path, help='local directory of content-addressed assets')
    for sub in (model, record):
        sub.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    remote = lifecycle.store() if getattr(args, 'publish', True) else None
    if args.command == 'generate':
        start = time.monotonic()
        dataset_id = generate(args.root, args.openings, args.reserved, decode(args.settings.read_bytes()),
                              args.seed, args.parent, args.parent_generation, args.batch_size)
        m = Dataset(args.root, dataset_id).manifest
        print(json.dumps(dict(dataset_id=dataset_id, seconds=time.monotonic()-start, counts=m['counts'], skips=m['skips'])))
    elif args.command == 'publish':
        m = Dataset(args.root, args.dataset_id).manifest
        publish(args.root, args.dataset_id, cloud(m['game'], m['profile']))
    elif args.command == 'fetch':
        fetch(args.root, args.dataset_id, cloud(args.game, args.profile))
    elif args.command == 'record-model':
        model_id, export_id = lifecycle.save_model(
            args.root, args.model.read_bytes(), decode(args.training.read_bytes()),
            decode(args.selection.read_bytes()), remote)
        _output(dict(model_id=model_id, export_id=export_id))
    elif args.command == 'record-generation':
        identity = lifecycle.save_generation(args.root, decode(args.record.read_bytes()),
                                             args.engine.read_bytes() if args.engine else None, remote)
        _output(dict(generation_id=identity))
    elif args.command == 'fetch-model':
        metadata, _ = lifecycle.read_model_export(args.root, args.model_id, args.export_id, remote)
        _output(metadata)
    elif args.command == 'fetch-generation':
        _output(lifecycle.read_generation(args.root, args.generation_id, remote))
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        data, vectors = synthetic()
        (args.out / 'synthetic.nnue').write_bytes(data)
        (args.out / 'synthetic-vectors.json').write_bytes(encode(vectors))


if __name__ == '__main__':
    main()
