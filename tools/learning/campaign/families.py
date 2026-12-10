"""Opening families, exposure protection and source-balanced reservation.

An opening row is `dict(id, source, moves, fen?)`. `annotate` adds `root`
(the model-input key of its position) and `prefix` (the key after at most
eight plies). `link` groups rows whose roots or prefixes meet, and earlier
stored families, into one `family`. A family is exposed when any earlier
record holds it, its root or its prefix. A campaign's ledger is the set of
exposed families and keys; `reserve` takes only unexposed families.
"""

from collections import defaultdict
from types import SimpleNamespace

from tools.learning import generate
from tools.strength import workflow
from . import objects

TOOLS = SimpleNamespace(
    game='chess',
    profile=None,
    helper='/opt/engines/strength',
    engine='/opt/engines/mshogi',
    depth=4,
    nodes=50_000,
)
PREFIX_PLIES = 8


def source(row):
    return row.get('source') or row['id'].split('-', 1)[0]


def random_start(seed, plies):
    """A seeded legal line of `plies` moves, or None when the game ended early."""
    board = workflow.position(TOOLS, {}, seed=seed, plies=plies)
    if board.get('stopped') or board['score_first_twice'] is not None:
        return None
    return [entry['event']['action'] for entry in board['root']['record']['payload']['events']]


def balance(row):
    """Depth-4 score of a playable, roughly balanced opening, else None."""
    pos = workflow.position(TOOLS, {'moves': row['moves']})
    if pos['score_first_twice'] is None:
        result = workflow.search(TOOLS, pos['root']['record'])
        report = result.get('telemetry', {})
        if (workflow.board_action(result, 'chess') is not None
                and report.get('completed_depth') == 4
                and report.get('score') is not None
                and abs(report['score']) <= 100):
            return report['score']
    return None


def identities(openings):
    """Model-input keys of the opening positions."""
    import mshogi_learning as native

    for batch in generate.batches(openings, 256):
        yield from (generate.input_key(inputs).hex() for inputs in native.encode_roots(batch))


def annotate(rows):
    roots = ({k: v for k, v in r.items() if k in ('fen', 'moves')} for r in rows)
    prefixes = ({**({'fen': r['fen']} if 'fen' in r else {}), 'moves': r.get('moves', [])[:PREFIX_PLIES]}
                for r in rows)
    for row, root, prefix in zip(rows, identities(roots), identities(prefixes), strict=True):
        row['root'] = root
        row['prefix'] = prefix


def link(old, new):
    """Join roots, prefixes and stored families into one family per row."""
    parents = {}

    def leader(node):
        while node in parents:
            node = parents[node]
        return node

    for row in old + new:
        nodes = [leader(row['root']), leader(row['prefix'])]
        if row.get('family'):
            nodes.append(leader(row['family']))
        smallest = min(nodes)
        for node in nodes:
            if node != smallest:
                parents[node] = smallest
    for row in old + new:
        row['family'] = leader(row['prefix'])


def ledger(store, refs):
    """Exposed families and keys from stored lists.

    Each object is a list of keys, a list of opening rows, a map of bank names
    to row lists, or a decision with `rows`.
    """
    keys = set()

    def add(value):
        if isinstance(value, str):
            keys.add(value)
        elif isinstance(value, list):
            for item in value:
                add(item)
        elif isinstance(value, dict):
            if 'rows' in value:
                add(value['rows'])
            elif any(k in value for k in ('family', 'root', 'prefix')):
                keys.update(value[k] for k in ('family', 'root', 'prefix') if value.get(k))
            else:
                for item in value.values():
                    add(item)

    for ref in refs:
        add(objects.fetch(store, ref) if isinstance(ref, dict) else objects.get(store, ref))
    return keys


def reserve(candidates, exposed, quotas, sources, order, eligible=None):
    """Banks of unexposed families, alternating by source.

    `candidates` are annotated and linked rows. `order(row)` is a seeded key
    that no result can influence. Each bank takes `quotas[name]` families of
    every source, one family once, in the order of `quotas`. An optional
    `eligible(bank, row)` filters the draws for that bank.
    """
    # A family is exposed when any member's family, root or prefix is.
    blocked = {r['family'] for r in candidates if {r['family'], r['root'], r['prefix']} & exposed}
    pools = defaultdict(list)
    used = set()
    for row in sorted(candidates, key=order):
        s = source(row)
        if s not in sources or row['family'] in used or row['family'] in blocked:
            continue
        used.add(row['family'])
        pools[s].append(dict(row, source=s))
    banks = {}
    for name, n in quotas.items():
        if eligible is not None and n:
            for s in sources:
                chosen, skipped = [], []
                remaining = iter(pools[s])
                for row in remaining:
                    if eligible(name, row):
                        chosen.append(row)
                        if len(chosen) == n:
                            break
                    else:
                        skipped.append(row)
                if len(chosen) != n:
                    raise ValueError(f'insufficient eligible {s} families for {name}')
                pools[s] = chosen + skipped + list(remaining)
        if any(len(pools[s]) < n for s in sources):
            raise ValueError(f'insufficient fresh families for {name}')
        banks[name] = [dict(r, role=name) for group in zip(*(pools[s][:n] for s in sources)) for r in group]
        for s in sources:
            del pools[s][:n]
    return banks
