"""Run one bounded bootstrap operation in a digest-pinned Batch image."""

import argparse
import gzip
import json
import os
from pathlib import Path
import tempfile
import time

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets, lifecycle
from tools.learning.train import worker_settings
from . import audit, catalog, dataset, generation


def freeze_baseline(store, cfg, directory):
    import mshogi_learning as native

    if native.REVISION != cfg['revision']:
        raise ValueError(f'wrong frozen classical binding {native.REVISION}')
    binary = Path('/opt/engines/mshogi').read_bytes()
    record = dict(
        status='baseline',
        engine_revision=native.REVISION,
        parent_generation=None,
        candidate_generation=None,
        model=None,
        datasets=[],
        match=None,
        settings=dict(
            game=native.GAME,
            profile=native.PROFILE,
            evaluator=native.EVALUATOR,
            search=native.SEARCH,
            image=cfg['image'],
            binary_sha256=digest(binary),
        ),
    )
    generation = lifecycle.save_generation(directory, record, binary, lifecycle.store())
    assets.put(store, 'baseline.json', encode(dict(id=generation, **record)))
    return generation


def prepare(store, cfg, directory):
    baseline = freeze_baseline(store, cfg, directory)
    raw = store.get(cfg['book_key'])
    if digest(raw) != cfg['book_sha256']:
        raise ValueError('book coordinate catalog digest differs')
    prepared = catalog.prepare(decode(raw))
    prepared.update(
        baseline=baseline,
        book_archive_sha256=cfg['book_archive_sha256'],
        book_coordinates_sha256=digest(raw),
    )
    packed = gzip.compress(encode(prepared), mtime=0)
    assets.put(store, 'openings.json.gz', packed)
    return dict(
        counts=prepared['counts'],
        starts=len(prepared['starts']),
        openings_sha256=digest(packed),
        baseline=baseline,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    cfg = worker_settings(args.manifest, args.sha256)
    store = GCSStore(cfg['store'])
    start = time.monotonic()
    index = int(os.environ.get('BATCH_TASK_INDEX', '0'))
    with tempfile.TemporaryDirectory() as temp:
        if cfg['operation'] == 'cv-match':
            from .practical import run_matches

            result = run_matches(store, cfg, Path(temp), index, GCSStore(cfg['evidence']))
        elif cfg['operation'] in ('cv-lock', 'cv-screen') and index == 0:
            from . import practical

            execute = practical.lock if cfg['operation'] == 'cv-lock' else practical.screen
            result = execute(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] == 'shortlist' and index == 0:
            from .shortlist import run

            result = run(store,cfg,Path(temp),GCSStore(cfg['evidence']))
        elif cfg['operation'] == 'fresh-openings' and index == 0:
            from .fresh_openings import reserve

            result = reserve(store, cfg)
        elif cfg['operation'] == 'continue-fit' and index == 0:
            from .convergence import run

            result = run(store, cfg, Path(temp))
        elif cfg['operation'] == 'catalog' and index == 0:
            result = prepare(store, cfg, Path(temp))
        elif cfg['operation'] == 'extend-catalog' and index == 0:
            from .extension import complete

            result = complete(store, cfg)
        elif cfg['operation'] == 'calibrate' and index == 0:
            result = generation.calibrate(store, cfg)
        elif cfg['operation'] == 'generate':
            result = generation.produce(store, cfg, index)
        elif cfg['operation'] == 'audit':
            result = audit.collect(store, cfg, index)
        elif cfg['operation'] == 'audit-decision' and index == 0:
            result = audit.decide(store, cfg)
        elif cfg['operation'] == 'merge' and index == 0:
            result = dataset.merge(store, cfg, Path(temp))
        elif cfg['operation'] == 'compare-serial' and index == 0:
            result = dataset.compare_serial(store, cfg, Path(temp))
        elif cfg['operation'] in ('fit', 'fit-diagnostics'):
            from . import fitting

            evidence = GCSStore(cfg['evidence'])
            result = (
                fitting.fit(store, cfg, Path(temp), index, evidence)
                if cfg['operation'] == 'fit'
                else fitting.diagnostics(store, cfg, Path(temp), evidence)
            )
        elif cfg['operation'] == 'fixed-work-result' and index == 0:
            from .decision import fixed_work

            result = fixed_work(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] == 'density-decision' and index == 0:
            from .performance import settle

            result = settle(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] == 'formal-finish' and index == 0:
            from .formal import finish

            result = finish(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] in ('development', 'selection') and index == 0:
            from . import decision

            execute = (
                decision.development if cfg['operation'] == 'development' else decision.selection
            )
            result = execute(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] == 'child-performance' and index == 0:
            from .performance import verify_child

            result = verify_child(store, cfg, Path(temp), GCSStore(cfg['evidence']))
        elif cfg['operation'] in ('match', 'performance'):
            from . import matches, performance

            execute = matches.run if cfg['operation'] == 'match' else performance.measure
            result = execute(store, cfg, Path(temp), index, GCSStore(cfg['evidence']))
        else:
            raise ValueError(f"unknown bootstrap operation {cfg['operation']}")
    print(json.dumps(dict(**result, seconds=time.monotonic() - start)), flush=True)


if __name__ == '__main__':
    main()
