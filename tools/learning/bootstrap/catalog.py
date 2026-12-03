"""Reserve disjoint Chess opening families and prepare the nested bootstrap catalog."""

from concurrent.futures import ThreadPoolExecutor
from itertools import chain
from pathlib import Path
import random
from types import SimpleNamespace

from tools.experiments.core import decode
from tools.learning import generate
from tools.strength import workflow

SEED = 555
PROFILE = 'mshogi.chess.match.v1'
TOOLS = SimpleNamespace(
    game='chess',
    profile=None,
    helper='/opt/engines/strength',
    engine='/opt/engines/mshogi',
    depth=4,
    nodes=50_000,
)
SOURCE = Path('tools/strength/data')
FIXTURE = Path('tools/learning/fixture')


def random_start(item):
    seed, plies = item
    board = workflow.position(TOOLS, {}, seed=seed, plies=plies)
    if board.get('stopped') or board['score_first_twice'] is not None:
        return None
    return [entry['event']['action'] for entry in board['root']['record']['payload']['events']]


def tactical_roots():
    positions = [
        ('back-rank', dict(fen='4r1k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1', moves=[])),
        ('smothered', dict(fen='6rk/6pp/8/4N3/8/8/5PPP/6K1 w - - 0 1', moves=[])),
        ('scholar', dict(moves='e2e4 e7e5 f1c4 b8c6 d1h5 g8f6'.split())),
        ('diagonal', dict(moves='b1a3 e7e5 f2f3 a7a6 g2g4'.split())),
    ]
    return [dict(id='tactic-' + name, family='tactic-' + name, **root) for name, root in positions]


def exposed():
    rows = []
    for name in ('openings', 'reserved'):
        rows.extend(decode((FIXTURE / (name + '.json')).read_bytes())['openings'])
    rows.extend(decode((SOURCE / 'openings-msh161.json').read_bytes())['openings'])
    rows.extend(decode((SOURCE / 'bench-chess-v1.json').read_bytes())['positions'])
    rows.extend(
        dict(id=row['id'], fen=row['initial_fen'], moves=row['history'])
        for row in decode((SOURCE / 'chess-blunders-msh161.json').read_bytes())['positions']
    )
    return [
        dict(
            id='exposed-' + str(index),
            **{k: v for k, v in row.items() if k in ('fen', 'moves') and v is not None},
        )
        for index, row in enumerate(rows)
    ]


def identities(openings):
    import mshogi_learning as native

    for batch in generate.batches(openings, 256):
        yield from (generate.input_key(inputs).hex() for inputs in native.encode_roots(batch))


def annotate(rows):
    roots = ({k: v for k, v in r.items() if k in ('fen', 'moves')} for r in rows)
    prefixes = (
        {**({'fen': r['fen']} if 'fen' in r else {}), 'moves': r.get('moves', [])[:8]} for r in rows
    )
    for row, root, prefix in zip(rows, identities(roots), identities(prefixes), strict=True):
        row['root'] = root
        row['prefix'] = prefix


def join_aliases(rows):
    parents = {}

    def leader(node):
        while node in parents:
            node = parents[node]
        return node

    first = {}
    for row in rows:
        lhs = leader(row['prefix'])
        rhs = leader(first.setdefault(row['root'], lhs))
        if lhs != rhs:
            parents[max(lhs, rhs)] = min(lhs, rhs)
    for row in rows:
        row['family'] = leader(row['prefix'])


def screen(row):
    pos = workflow.position(TOOLS, {'moves': row['moves']})
    if pos['score_first_twice'] is None:
        result = workflow.search(TOOLS, pos['root']['record'])
        report = result.get('telemetry', {})
        if (
            workflow.board_action(result, 'chess') is not None
            and report.get('completed_depth') == 4
            and report.get('score') is not None
            and abs(report['score']) <= 100
        ):
            return report['score']
    return None


def clean(row):
    return {k: v for k, v in row.items() if k in ('id', 'family', 'fen', 'moves', 'screen_score')}


def prepare(lines):
    rng = random.Random(SEED)
    excluded = exposed()
    book = [dict(id=f'book-{i}', moves=m) for i, m in enumerate(lines)]
    rng.shuffle(book)
    # Reserve 16-ply random lines for a match-book shortfall. The other starts
    # cover a deterministic spread of lengths in both the base and extension.
    with ThreadPoolExecutor(4) as pool:
        items = [(SEED * 100_000 + i, 16 if i < 12_000 else 8 + i % 9) for i in range(34_000)]
        seeded = [
            dict(id=f'legal-{i}', moves=m) for i, m in enumerate(pool.map(random_start, items)) if m
        ]
    rng.shuffle(seeded)
    rows = excluded + book + seeded
    annotate(rows)
    join_aliases(rows)
    banned = {r['family'] for r in excluded}
    used_roots = {r['root'] for r in excluded}
    short = {
        tuple(r['moves']) for r in excluded if 0 < len(r.get('moves', [])) < 8 and 'fen' not in r
    }

    def eligible(row):
        return (
            row['family'] not in banned
            and row['root'] not in used_roots
            and all(tuple(row['moves'][:i]) not in short for i in range(1, 8))
        )

    # Reserving 4,032 book families would exhaust most of the book's playable
    # roots. Assign families to book training or match screening before search.
    match_book = {r['family'] for r in book if int(r['family'][:16], 16) % 5 < 2}
    reserved = []
    for row in chain(
        (r for r in book if r['family'] in match_book), (r for r in seeded if len(r['moves']) == 16)
    ):
        if not eligible(row):
            continue
        score = screen(row)
        if score is not None:
            row['screen_score'] = score
            reserved.append(clean(row))
            used_roots.add(row['root'])
            banned.add(row['family'])
            if len(reserved) == 3600 + 384 + 48:
                break
    if len(reserved) != 4032:
        raise ValueError(f'only {len(reserved)} independent screened match families')
    rng.shuffle(reserved)
    banned.update(match_book)
    pools = []
    for source in (book, seeded):
        accepted = []
        for row in source:
            if eligible(row):
                used_roots.add(row['root'])
                accepted.append(clean(row))
        pools.append(accepted)
    if min(map(len, pools)) < 8192:
        raise ValueError(f'insufficient disjoint starts for base: {[len(p) for p in pools]}')
    count = min(16_384, *map(len, pools))
    train = list(chain.from_iterable(zip(pools[0][:count], pools[1][:count], strict=True)))
    return dict(
        profile=PROFILE,
        seed=SEED,
        qualification=reserved[:3600],
        development=reserved[3600:3984],
        performance=reserved[3984:],
        exposed=[clean(r) for r in excluded],
        starts=train,
        counts=dict(
            book=len(book),
            seeded=len(seeded),
            available=list(map(len, pools)),
            independent_training_families=len({r['family'] for r in train}),
        ),
    )
