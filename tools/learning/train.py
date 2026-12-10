"""Train, export and retrieve learned Chess models locally or as a Batch worker."""
import argparse
import time
from pathlib import Path

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore, batch_config, parse_uri
from . import assets, lifecycle
from .chess_template import synthetic
from .trainer import configuration, train


def _output(value):
    print(encode(value).decode(), end='')


def _fit(root, raw, *, remote=None, resume=False, stop_at_step=None):
    config = configuration(raw)
    if remote is not None:
        store = assets.cloud('chess', 'mshogi.chess.match.v1')
        assets.fetch(root / 'datasets', config['dataset'], store)
        if config['validation_dataset'] and config['validation_dataset'] != config['dataset']:
            assets.fetch(root / 'datasets', config['validation_dataset'], store)
    start = time.monotonic()
    result = train(root, config, remote, resume=resume, stop_at_step=stop_at_step)
    _output(dict(result, seconds=time.monotonic() - start))


def make_batch_spec(settings, manifest_uri, image, cloud_config):
    configuration(decode(settings))
    return batch_config(manifest_uri, image, cloud_config, 1, [
        '-m', 'tools.learning.train', 'worker', '--manifest', manifest_uri,
        '--sha256', digest(settings), '--root', '/tmp/mshogi-learning'])


def worker_settings(uri, identity):
    bucket, key = parse_uri(uri)
    data = GCSStore(f'gs://{bucket}').get(key)
    if digest(data) != assets.checked_id(identity):
        raise ValueError('Batch training settings checksum mismatch')
    return decode(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    fit = subs.add_parser('fit')
    fit.add_argument('--settings', type=Path, required=True)
    fit.add_argument('--resume', action='store_true')
    fit.add_argument('--stop-at-step', type=int)
    worker = subs.add_parser('worker')
    worker.add_argument('--manifest', required=True)
    worker.add_argument('--sha256', required=True)
    fixture = subs.add_parser('synthetic')
    fixture.add_argument('--out', type=Path, required=True)
    batch = subs.add_parser('batch-spec')
    batch.add_argument('--settings', type=Path, required=True)
    batch.add_argument('--manifest', required=True, help='GCS URI of the exact settings bytes')
    batch.add_argument('--image', required=True)
    batch.add_argument('--cloud', type=Path, required=True)
    record = subs.add_parser('record-generation')
    record.add_argument('--record', type=Path, required=True)
    record.add_argument('--engine', type=Path)
    fetch_model = subs.add_parser('fetch-model')
    fetch_model.add_argument('model_id')
    fetch_model.add_argument('export_id')
    fetch_checkpoint = subs.add_parser('fetch-checkpoint')
    fetch_checkpoint.add_argument('training_id')
    fetch_checkpoint.add_argument('step', type=int)
    fetch_generation = subs.add_parser('fetch-generation')
    fetch_generation.add_argument('generation_id')
    for sub in (fit, worker, record, fetch_model, fetch_checkpoint, fetch_generation):
        sub.add_argument('--root', type=Path, required=True)
    for sub in (fit, record):
        sub.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    if args.command == 'fit':
        _fit(args.root, decode(args.settings.read_bytes()), remote=lifecycle.store() if args.publish else None,
             resume=args.resume, stop_at_step=args.stop_at_step)
    elif args.command == 'worker':
        _fit(args.root, worker_settings(args.manifest, args.sha256), remote=lifecycle.store(), resume=True)
    elif args.command == 'synthetic':
        args.out.mkdir(parents=True, exist_ok=True)
        data, vectors = synthetic()
        (args.out / 'synthetic.nnue').write_bytes(data)
        (args.out / 'synthetic-vectors.json').write_bytes(encode(vectors))
    elif args.command == 'batch-spec':
        _output(make_batch_spec(args.settings.read_bytes(), args.manifest, args.image, decode(args.cloud.read_bytes())))
    elif args.command == 'record-generation':
        identity = lifecycle.save_generation(args.root, decode(args.record.read_bytes()),
                                             args.engine.read_bytes() if args.engine else None,
                                             lifecycle.store() if args.publish else None)
        _output(dict(generation_id=identity))
    elif args.command == 'fetch-model':
        metadata, _ = lifecycle.read_model_export(args.root, args.model_id, args.export_id, lifecycle.store())
        _output(metadata)
    elif args.command == 'fetch-checkpoint':
        metadata, _ = lifecycle.read_checkpoint(args.root, args.training_id, args.step, lifecycle.store())
        _output(metadata)
    elif args.command == 'fetch-generation':
        _output(lifecycle.read_generation(args.root, args.generation_id, lifecycle.store()))


if __name__ == '__main__':
    main()
