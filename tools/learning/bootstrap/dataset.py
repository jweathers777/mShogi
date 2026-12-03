"""Publish parallel original games through the serial learning dataset authority."""

import copy

from tools.experiments.core import decode, encode
from tools.learning import assets, generate
from . import catalog, generation


def merge(store, cfg, work):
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

    def games():
        for i in range(first, end, generation.CHUNK):
            yield from generation.load_chunk(store, i)

    originals = iter(games())

    def replay(allowed, seeds):
        for opening, seed in zip(allowed, seeds, strict=True):
            stored = next(originals)
            if stored['seed'] != seed or stored['opening_id'] != opening['id']:
                raise ValueError('stored game differs from catalog identity or seed')
            yield dict(stored['game'], settings=stored['settings'])

    settings = dict(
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
