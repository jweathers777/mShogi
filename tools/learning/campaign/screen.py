"""Adaptive multi-candidate screen at equal time (doc-2 section 8).

All candidates play one opponent on one shared bank of development families,
balanced by source, so contrasts between candidates are paired. Pairs go out
in blocks (default 64). After each block, the leader is the active candidate
with the highest mean over the pairs that every active candidate scored. A
candidate is dropped when its paired difference from the leader is below zero
by more than `drop_se` (default 2) standard errors. The screen stops when one
candidate is left or at `maximum` pairs per candidate (default 384). An
optional `pair_budget` stops play if the next full round would exceed
the total allocation for the stage.

Settings are a match series (see `matches`) with all candidates, `block` and
`maximum`, and `round`, the number of the block to play or decide. Round 0
plays every candidate. A later round plays the candidates that the stored
decision of the round before keeps (`screen/SERIES/round-N.json`).
"""

from . import estimate, matches, objects

BLOCK = 64
MAXIMUM = 384
DROP_SE = 2.0


def key(cfg, number):
    return f"screen/{cfg['series']}/round-{number}.json"


def size(cfg):
    return cfg.get('block', BLOCK), cfg.get('maximum', MAXIMUM)


def active(store, cfg):
    """Candidates that play the configured round."""
    number = cfg['round']
    if number == 0:
        return list(cfg['candidates'])
    before = objects.get(store, key(cfg, number - 1))
    if before['finished']:
        raise ValueError('the screen has finished')
    return before['active']


def series(store, cfg):
    block, maximum = size(cfg)
    first = cfg['round'] * block
    if first >= maximum:
        raise ValueError('the screen has reached its maximum')
    candidates = active(store, cfg)
    end = min(first + block, maximum)
    if cfg['round'] == 0 and 'pair_budget' in cfg and end * len(candidates) > cfg['pair_budget']:
        raise ValueError('the first screen round exceeds the pair budget')
    return dict(cfg, candidates=candidates, first=first, end=end)


def run(store, evidence, cfg, work, index):
    return matches.run(store, evidence, series(store, cfg), work, index)


def decide(tables, drop_se=DROP_SE):
    """Leader and dropped candidates from aligned rows of each active candidate."""
    names = list(tables)
    width = {len(rows) for rows in tables.values()}
    if len(width) != 1:
        raise ValueError('candidates have different numbers of pairs')
    common = [i for i in range(width.pop()) if all(tables[n][i]['pair_score'] is not None for n in names)]
    if not common:
        raise ValueError('no pair that every candidate scored')
    means = {n: sum(tables[n][i]['pair_score'] for i in common) / len(common) for n in names}
    leader = max(names, key=lambda n: (means[n], -names.index(n)))
    differences = {n: estimate.paired(tables[n], tables[leader]) for n in names if n != leader}
    dropped = [n for n, d in differences.items() if d['mean'] < -drop_se * d['se']]
    return dict(leader=leader, common=len(common), common_scores=means,
                differences=differences, dropped=dropped)


def stratified(rows):
    """Source-stratified score, or None while a source has fewer than two scored pairs."""
    if any(len(estimate.scored(v)) < 2 for v in estimate.by_source(rows).values()):
        return None
    return estimate.stratified(rows, balanced=False)


def stopping(cfg, end, keep, dropped):
    """Stop when the survivor, per-candidate or total-pair limit is reached."""
    block, maximum = size(cfg)
    result = dict(finished=len(keep) == 1 or end >= maximum)
    if 'pair_budget' in cfg:
        allocated = len(keep) * end + sum(d['played'] for d in dropped.values())
        next_pairs = len(keep) * min(block, maximum - end)
        result['allocated_pairs'] = allocated
        if allocated + next_pairs > cfg['pair_budget']:
            result['finished'] = True
    return result


def summarize(store, evidence, cfg):
    """Decide the configured round and store the screen state."""
    played = series(store, cfg)
    names = played['candidates']
    tables = {n: matches.read(store, evidence, played, n, 0, played['end']) for n in names}
    result = decide(tables, cfg.get('drop_se', DROP_SE))
    keep = [n for n in names if n not in result['dropped']]
    previous = objects.get(store, key(cfg, cfg['round'] - 1)) if cfg['round'] else None
    dropped = dict(previous['dropped']) if previous else {}
    for n in result['dropped']:
        dropped[n] = dict(round=cfg['round'], played=played['end'], difference=result['differences'][n])
    state = dict(
        round=cfg['round'],
        pairs=played['end'],
        active=keep,
        dropped=dropped,
        leader=result['leader'],
        common=result['common'],
        common_scores=result['common_scores'],
        differences=result['differences'],
        tables=tables,
        candidates={n: dict(stratified=stratified(tables[n]),
                            overall=estimate.strength(tables[n]),
                            sources={s: estimate.strength(v)
                                     for s, v in estimate.by_source(tables[n]).items()})
                    for n in names},
        settings=cfg,
    )
    state.update(stopping(cfg, played['end'], keep, dropped))
    ref = objects.save(store, key(cfg, cfg['round']), state)
    return dict(result=ref, leader=result['leader'], active=keep, finished=state['finished'],
                dropped=result['dropped'])
