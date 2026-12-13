"""Reconstruct the historical Chess sibling pools from frozen coordinates and legal seeds."""

from concurrent.futures import ThreadPoolExecutor

from tools.experiments.core import digest, encode
from tools.experiments.gcp import GCSStore
from tools.strength import workflow
from tools.learning.campaign import families, objects, operations
from . import msh555, msh556, msh556_stages as stages

POOL = 'banks/archival-sibling-pools-v1.json.gz'
MANIFEST = 'banks/archival-sibling-pools-v1-manifest.json'


def reconstruct(store, cfg, work, index):
    operations.single(cfg)
    bootstrap, first = GCSStore(msh555.STORE), GCSStore(msh556.STORE)
    sources = {}
    original = objects.fetch(bootstrap, stages.ORIGINAL)
    book = dict(key='book.json', sha256=original['book_coordinates_sha256'])
    bank_a = dict(
        key='convergence-v1/game-openings.json.gz',
        sha256='c247f82399a3569bf2401a071a70418063b71f1a6f8d8944ae1031473f8b86b2',
    )
    bank_b = objects.get(bootstrap, 'pv-ranking-v1/verified/bank-b.json.gz')
    approval = objects.get(first, 'campaign.json')
    february = dict(key=approval['human']['source_key'], sha256=approval['human']['source_sha256'])
    rows = []

    def add(source, members, store_uri=None, ref=None, recipe=None):
        members = list(members)
        sources[source] = dict(count=len(members), store=store_uri, ref=ref, recipe=recipe)
        rows.extend(dict(id=r['id'], moves=r['moves']) for r in members)

    def indexed(prefix, moves):
        return (dict(id=f'{prefix}-{i}', moves=m) for i, m in enumerate(moves))

    add('bootstrap book', indexed('book', objects.fetch(bootstrap, book)), msh555.STORE, book)
    add('bank A human', indexed('human', objects.fetch(bootstrap, bank_a)['moves']), msh555.STORE, bank_a)
    for source in bank_b['monthly_archives']:
        archive = objects.fetch(bootstrap, source)
        add('bank B human ' + archive['month'], archive['rows'], msh555.STORE, source)
    add(
        'February iteration human',
        indexed('human-2013-02', objects.fetch(first, february)['moves']),
        msh556.STORE,
        february,
    )

    # Exact ranges and names from the original catalogue, both bootstrap screens
    # and the first iterative reserve. No balance or strength score selects a sibling.
    def generated(args):
        identity, seed, plies = args
        moves = families.random_start(seed, plies)
        return dict(id=identity, moves=moves) if moves else None

    with ThreadPoolExecutor(4) as threads:

        def seed_pool(source, items, recipe):
            add(source, (r for r in threads.map(generated, items) if r), recipe=recipe)

        seed_pool(
            'bootstrap legal',
            ((f'legal-{i}', 55_500_000 + i, 16 if i < 12000 else 8 + i % 9) for i in range(34000)),
            '55500000+i, 34000 seeds, first 12000 at 16 plies, otherwise 8+i%9',
        )
        seed_pool(
            'bank A legal',
            ((f'legal-new-{i}', 733711000 + i, 16) for i in range(1700)),
            '733711000+i, 1700 seeds, 16 plies',
        )
        seed_pool(
            'bank B legal',
            ((f'legal-pvrank-{733723000+i}', 733723000 + i, 16) for i in range(1700)),
            '733723000+i, 1700 seeds, 16 plies, settings 089185dfae56a953a598bb9cfa446dbb570ca52ff131420eb2d6abfcf1b69f91',
        )
        settings = objects.get(first, 'jobs/msh556-reserve-v1/settings.json')
        count, seed = settings['legal_candidates'], approval['legal_seed_first']
        seed_pool(
            'February iteration legal',
            ((f'legal-{seed+i}', seed + i, 16) for i in range(count)),
            f'{seed}+i, {count} seeds, 16 plies',
        )
        initial_ref = dict(key='openings.json.gz', sha256=original['parent_catalog_sha256'])
        initial = objects.fetch(bootstrap, initial_ref)
        parent_by_family = {}
        for r in initial['starts']:
            if r['id'].startswith('book-'):
                parent_by_family.setdefault(r['family'], r)
        parents = sorted(parent_by_family.values(), key=lambda r: digest(encode([r['id'], 'extension'])))

        def continuation(item):
            i, parent = item
            board = workflow.position(families.TOOLS, {'moves': parent['moves']}, seed=555100000 + i, plies=2)
            if board.get('stopped') or board['score_first_twice'] is not None:
                return None
            return dict(
                id=parent['id'] + '-child',
                moves=[e['event']['action'] for e in board['root']['record']['payload']['events']],
            )

        add(
            'bootstrap book continuations',
            (r for r in threads.map(continuation, enumerate(parents[:1024])) if r),
            msh555.STORE,
            initial_ref,
            'first 1024 ranked original book parents; 555100000+i, 2 extra plies',
        )
        seed_pool(
            'bootstrap legal extension',
            ((f'legal-extra-{i}', 555200000 + i, 8 + i % 9) for i in range(1024)),
            '555200000+i, 1024 starts, 8+i%9 plies',
        )
    actual = {r['id']: r['moves'] for r in rows}
    if (
        len(actual) != len(rows)
        or sources['bootstrap legal']['count'] != original['counts']['seeded']
        or sources['bootstrap book']['count'] != original['counts']['book']
    ):
        raise ValueError('incomplete historical sibling population')
    early = objects.get(first, 'reservation.json')
    catalogs = {role: original[role] for role in ('starts', 'development', 'qualification', 'performance')}
    catalogs.update(
        {
            'bank A': objects.get(bootstrap, 'convergence-v1/fresh-openings-v2.json.gz')['development'],
            'bank B': bank_b['development'],
        }
    )
    for role, ref in early['banks'].items():
        catalogs['first ' + role] = objects.fetch(first, ref)
    for name, catalog in catalogs.items():
        if any(actual.get(r['id']) != r['moves'] for r in catalog):
            raise ValueError(f'generated historical siblings do not reproduce the {name} bank')
    ref = objects.save(store, POOL, rows)
    return objects.save(
        store,
        MANIFEST,
        dict(
            pool=ref,
            sources=sources,
            verified_catalogs={name: len(rs) for name, rs in catalogs.items()},
            total=len(rows),
        ),
    )
