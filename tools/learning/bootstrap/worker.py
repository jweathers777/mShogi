"""Run one bounded bootstrap operation in a digest-pinned Batch image."""
import argparse
import gzip
import json
import os
from pathlib import Path
import tempfile
import time

from tools.experiments.core import decode, digest, encode, file_hash
from tools.experiments.gcp import GCSStore
from tools.learning import assets, lifecycle
from tools.learning.train import worker_settings
from . import catalog, generation


def freeze_baseline(store, cfg, directory):
    import mshogi_learning as native
    if native.REVISION != cfg['revision']:
        raise ValueError(f'wrong frozen classical binding {native.REVISION}')
    binary = Path('/opt/engines/mshogi').read_bytes()
    record = dict(status='baseline', engine_revision=native.REVISION, parent_generation=None,
                  candidate_generation=None, model=None, datasets=[], match=None,
                  settings=dict(game=native.GAME, profile=native.PROFILE, evaluator=native.EVALUATOR,
                                search=native.SEARCH, image=cfg['image'], binary_sha256=digest(binary)))
    generation = lifecycle.save_generation(directory, record, binary, lifecycle.store())
    assets.put(store, 'baseline.json', encode(dict(id=generation, **record)))
    return generation


def prepare(store, cfg, directory):
    baseline = freeze_baseline(store, cfg, directory)
    raw = store.get(cfg['book_key'])
    if digest(raw) != cfg['book_sha256']:
        raise ValueError('book coordinate catalog digest differs')
    prepared = catalog.prepare(decode(raw))
    prepared.update(baseline=baseline, book_archive_sha256=cfg['book_archive_sha256'],
                    book_coordinates_sha256=digest(raw))
    packed = gzip.compress(encode(prepared), mtime=0)
    assets.put(store,'openings.json.gz',packed)
    return dict(counts=prepared['counts'], starts=len(prepared['starts']),
                openings_sha256=digest(packed), baseline=baseline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    cfg = worker_settings(args.manifest, args.sha256)
    store = GCSStore(cfg['store'])
    start = time.monotonic()
    index = int(os.environ.get('BATCH_TASK_INDEX','0'))
    with tempfile.TemporaryDirectory() as temp:
        if cfg['operation'] == 'catalog' and index == 0:
            result = prepare(store, cfg, Path(temp))
        elif cfg['operation'] == 'calibrate' and index == 0:
            result = generation.calibrate(store,cfg)
        elif cfg['operation'] == 'generate':
            result = generation.produce(store,cfg,index)
        else:
            raise ValueError(f"unknown bootstrap operation {cfg['operation']}")
    print(json.dumps(dict(**result, seconds=time.monotonic()-start)), flush=True)


if __name__ == '__main__':
    main()
