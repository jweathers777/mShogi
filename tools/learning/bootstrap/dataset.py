"""Publish parallel original games through the serial learning dataset authority."""

import copy
import gzip

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate
from . import catalog, generation

# Only this already-published producer predates per-game source hashes.
FIRST_PRODUCER_IMAGE = "us-central1-docker.pkg.dev/mshogi/mshogi-experiments/bootstrap@sha256:a4904a9d8c90ecfe7caa1bb2bf748316a07497d9ccfa04fa826e10fa0344601c"


def producing_jobs(store, cfg):
    from tools.learning.train import worker_settings

    jobs = []
    for ref in cfg['producers']:
        durable = 'producers/' + ref['sha256'] + '.json'
        if store.exists(durable):
            raw = store.get(durable)
            if digest(raw) != ref['sha256']:
                raise ValueError('durable producing settings checksum mismatch')
            job = decode(raw)
        else:
            job = worker_settings(ref['uri'], ref['sha256'])
        if (job['revision'], job['openings_sha256'], job['store']) != (
            cfg['revision'],
            cfg['openings_sha256'],
            cfg['store'],
        ):
            raise ValueError(
                'producing manifest differs from the frozen source, opening catalog or storage prefix'
            )
        if job['operation'] == 'calibrate':
            first, end = 0, generation.CHUNK
        elif job['operation'] == 'generate':
            first, end = job['first'], job['end']
        else:
            raise ValueError('expected a production or calibration manifest')
        assets.put(store, 'producers/' + ref['sha256'] + '.json', encode(job))
        jobs.append((first, end, ref['sha256'], job))
    return jobs


def merge(store, cfg, work):
    import mshogi_learning as native

    if native.REVISION != cfg['revision']:
        raise ValueError('dataset replay binding differs from the declared frozen producer')
    cat = generation.load_catalog(store, cfg)
    starts = cat['starts']
    first, end = cfg['first'], cfg['end']
    if not 0 <= first < end <= len(starts) or first % generation.CHUNK:
        raise ValueError('invalid merge range')
    reserved = (
        cat['qualification']
        + cat['development']
        + cat['performance']
        + cat['exposed']
        + catalog.tactical_roots()
    )
    op, rs = work / 'openings.json', work / 'reserved.json'
    op.write_bytes(encode(dict(profile=cat['profile'], openings=starts[first:end])))
    rs.write_bytes(encode(dict(profile=cat['profile'], openings=reserved)))
    dataset_store = assets.cloud('chess', cat['profile'])
    root = work / 'datasets'
    parents = cfg.get('parents', [])
    for parent in parents:
        assets.fetch(root, parent, dataset_store)

    jobs = producing_jobs(store, cfg)
    strong = generation.play_limits(starts)

    def games():
        for i in range(first, end, generation.CHUNK):
            producers = [
                (sha, job)
                for lo, hi, sha, job in jobs
                if lo <= i and min(i + generation.CHUNK, end) <= hi
            ]
            if len(producers) != 1:
                raise ValueError(f'expected one producer for chunk {i}')
            sha, job = producers[0]
            raw = store.get(generation.chunk_key(i))
            chunk_sha = digest(raw)
            rows = [decode(s) for s in gzip.decompress(raw).splitlines()]
            expected = generation.tasks(
                starts,
                strong,
                i,
                min(i + generation.CHUNK, end),
                job.get('teacher_nodes', 131072),
                job.get('force_strong', False),
            )
            for row, (ix, opening, high, tier) in zip(rows, expected, strict=True):
                source = generation.check_game(
                    row,
                    ix,
                    opening,
                    generation.settings(high, tier),
                    job['revision'],
                    verify_original=job['image'] == FIRST_PRODUCER_IMAGE,
                )
                yield dict(
                    row, source=dict(opening_and_settings=source, producer=sha, chunk=chunk_sha)
                )

    originals = iter(games())

    def replay(allowed, seeds):
        for opening, seed in zip(allowed, seeds, strict=True):
            stored = next(originals)
            if stored['seed'] != seed or stored['opening_id'] != opening['id']:
                raise ValueError('stored game differs from catalog identity or seed')
            yield dict(stored['game'], settings=stored['settings'], source=stored['source'])

    settings = dict(
        producer_manifests=[dict(sha256=sha, settings=job) for _, _, sha, job in jobs],
        play='per game',
        teacher='per game',
        max_plies=500,
        table_mb=4,
        inputs_sha256=cfg['openings_sha256'],
        first=first,
        end=end,
    )
    data = generate.generate(
        root, op, rs, settings, generation.SEED, parents, cat['baseline'], game_batches=replay
    )
    if next(originals, None) is not None:
        raise ValueError('unused production rows')
    descriptor = assets.Dataset(root, data).manifest
    assets.publish(root, data, dataset_store)
    result = dict(
        id=data,
        parents=parents,
        first=first,
        end=end,
        counts=descriptor['counts'],
        skips=descriptor['skips'],
    )
    assets.put(store, f'dataset-{end}.json', encode(result))
    return result


def compare_serial(store, cfg, work):
    cat = generation.load_catalog(store, cfg)
    rows = generation.load_chunk(store, 0)
    # Cover search settings from both production strata and all reservation code.
    reserved = work / 'reserved.json'
    reserved.write_bytes(encode(dict(profile=cat['profile'], openings=cat['qualification'][:2])))
    identities = []
    for settings in {encode(row['settings']) for row in rows}:
        settings = decode(settings)
        subset = [r for r in rows if r['settings'] == settings][:2]
        path = work / 'openings.json'
        path.write_bytes(
            encode(
                dict(profile=cat['profile'], openings=[cat['starts'][r['index']] for r in subset])
            )
        )
        original = {r['opening_id']: r for r in subset}

        def replay(allowed, seeds):
            for op, seed in zip(allowed, seeds, strict=True):
                record = original[op['id']]
                if seed != record['seed']:
                    raise ValueError('fixture seed differs')
                yield copy.deepcopy(record['game'])

        args = work / 'datasets', path, reserved, settings, generation.SEED
        serial = generate.generate(*args)
        parallel = generate.generate(*args, game_batches=replay)
        if serial != parallel:
            raise ValueError('serial generation and verified parallel replay differ')
        identities.append(serial)
    result = dict(matching_datasets=sorted(identities))
    assets.put(store, 'serial-comparison.json', encode(result))
    return result
