"""Complete the reserved training catalog for a single evidence-led expansion."""

from concurrent.futures import ThreadPoolExecutor
import gzip

from tools.experiments.core import digest, encode
from tools.learning import assets
from tools.strength import workflow
from . import catalog, generation


def continuation(item):
    row, seed, plies = item
    board = workflow.position(
        catalog.TOOLS, {'moves': row.get('moves', [])}, seed=seed, plies=plies
    )
    if board.get('stopped') or board['score_first_twice'] is not None:
        return None
    moves = [event['event']['action'] for event in board['root']['record']['payload']['events']]
    return dict(id=row['id'], moves=moves)


def complete(store, cfg):
    original = generation.load_catalog(store, cfg)
    starts = original['starts']
    missing = 32768 - len(starts)
    if missing < 0 or missing % 2:
        raise ValueError('existing catalog cannot be extended at equal source weights')
    reserved = (
        original['qualification']
        + original['development']
        + original['performance']
        + original['exposed']
        + catalog.tactical_roots()
    )
    old = [dict(r) for r in starts + reserved]
    catalog.annotate(old)
    family_by_prefix = {r['prefix']: r['family'] for r in old}
    roots = {r['root'] for r in old}
    banned = {r['family'] for r in reserved}
    short = {
        tuple(r['moves']) for r in reserved if 0 < len(r.get('moves', [])) < 8 and 'fen' not in r
    }
    book_families = {}
    for row in starts:
        if row['id'].startswith('book-'):
            book_families.setdefault(row['family'], row)
    book = iter(
        sorted(book_families.values(), key=lambda row: digest(encode([row['id'], 'extension'])))
    )
    extra = [[], []]
    sequence = 0
    while min(map(len, extra)) < missing // 2:
        batch = []
        for i in range(sequence, sequence + 128):
            if len(extra[0]) < missing // 2:
                parent = next(book)
                batch.append((dict(parent, id=parent['id'] + '-child'), 555_100_000 + i, 2))
            if len(extra[1]) < missing // 2:
                batch.append((dict(id=f'legal-extra-{i}'), 555_200_000 + i, 8 + i % 9))
        sequence += 128
        with ThreadPoolExecutor(4) as pool:
            rows = [r for r in pool.map(continuation, batch) if r is not None]
        catalog.annotate(rows)
        for row in rows:
            arm = 0 if row['id'].startswith('book-') else 1
            family = family_by_prefix.get(row['prefix'], row['prefix'])
            if (
                len(extra[arm]) == missing // 2
                or family in banned
                or row['root'] in roots
                or row['root'] in family_by_prefix
                and family_by_prefix[row['root']] != family
                or any(tuple(row['moves'][:n]) in short for n in range(1, 8))
            ):
                continue
            roots.add(row['root'])
            family_by_prefix[row['prefix']] = family
            extra[arm].append(catalog.clean(row | dict(family=family)))
    output = dict(
        original,
        starts=starts + [r for pair in zip(*extra, strict=True) for r in pair],
        parent_catalog_sha256=cfg['openings_sha256'],
    )
    output['counts'] = dict(
        original['counts'],
        extra_book=len(extra[0]),
        extra_legal=len(extra[1]),
        independent_training_families=len({r['family'] for r in output['starts']}),
    )
    packed = gzip.compress(encode(output), mtime=0)
    key = 'openings-extension.json.gz'
    assets.put(store, key, packed)
    info = dict(
        openings_key=key,
        openings_sha256=digest(packed),
        starts=len(output['starts']),
        new_per_source=missing // 2,
    )
    assets.put(store, 'extension-catalog.json', encode(info))
    return info
