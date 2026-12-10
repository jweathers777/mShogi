"""Clocked blocks of one candidate against one opponent: development, confirmation, regression.

A block is a match series (see `matches`) with one candidate and a `stage`
name. Its decision goes to `clocks/STAGE.json`. A pair that a technical review
left unscored is replaced by the next spare family of the same source
(`spares`, a reference to opening rows). The replacement order depends only on
which pairs are unscored, never on a score. A block may continue an earlier
block of the same candidate (`previous`, a reference to its decision); its
rows then come first.
"""

from statistics import median

from . import estimate, matches, objects


def bank_source(row):
    return row.get('source') or row['id'].split('-', 1)[0]


def replacement(store, evidence, cfg):
    """The series of same-source spares for unscored pairs, or None."""
    (candidate,) = cfg['candidates']
    rows = matches.read(store, evidence, cfg, candidate)
    missing = [r for r in rows if r['pair_score'] is None]
    if not missing:
        return None, []
    spares = objects.fetch(store, cfg['spares'])
    # Spares that an earlier block or this block's rows used are not free.
    own = f"clocks/{cfg['series']}-spares.json.gz"
    used = {r['family'] for r in rows}
    if cfg.get('previous'):
        used |= {r['family'] for r in objects.fetch(store, cfg['previous'])['rows']}
    for key in store.list('clocks/'):
        if key.endswith('-spares.json.gz') and key != own:
            used |= {r['family'] for r in objects.get(store, key)}
    pools = {}
    for row in spares:
        if row['family'] in used:
            continue
        pools.setdefault(bank_source(row), []).append(row)
    pools = {s: iter(v) for s, v in pools.items()}
    chosen = []
    for row in missing:
        spare = next(pools.get(estimate.source(row), iter(())), None)
        if spare is None:
            raise ValueError('same-source spare supply exhausted')
        chosen.append(spare)
    ref = objects.save(store, own, chosen)
    return dict(cfg, series=cfg['series'] + '-spares', bank=ref, first=0, end=len(chosen)), missing


def run(store, evidence, cfg, work, index):
    if cfg.get('replacements'):
        cfg, _ = replacement(store, evidence, cfg)
        if cfg is None:
            raise ValueError('no technical replacement is due')
    return matches.run(store, evidence, cfg, work, index)


def telemetry(rows):
    """Searches, nodes, median depth and clock losses of each player."""
    players = []
    for p in (0, 1):
        seen = [x for r in rows for g in r.get('game_work', []) for x in g['players'][p]]
        players.append(dict(
            searches=len(seen),
            nodes=sum(x[1] for x in seen),
            median_depth=median(x[0] for x in seen) if seen else None,
            flags=sum(bool(g['flag'] and g['score'] == p) for r in rows for g in r.get('game_work', [])),
        ))
    return players


def decide(rows, rule, sources=None):
    """Stratified estimate, the rule's action and the per-source strength."""
    value = estimate.stratified(rows, sources)
    return dict(
        action=rule(value['score'], value['se']),
        **value,
        overall=estimate.strength(rows),
        sources={s: dict(estimate.strength(v), engines=telemetry(v))
                 for s, v in estimate.by_source(rows).items()},
    )


def summarize(store, evidence, cfg, rule):
    """Decide a finished block. `rule(score, se)` returns the action."""
    (candidate,) = cfg['candidates']
    rows = matches.read(store, evidence, cfg, candidate)
    spare_cfg, missing = replacement(store, evidence, cfg)
    if spare_cfg is not None:
        spares = matches.read(store, evidence, spare_cfg, candidate)
        if any(r['pair_score'] is None for r in spares):
            raise ValueError('unscored replacement requires technical review')
        by_index = {m['i']: dict(s, replaces=m['opening'], i=m['i'])
                    for m, s in zip(missing, spares, strict=True)}
        rows = [by_index.get(r['i'], r) for r in rows]
    if cfg.get('previous'):
        before = objects.fetch(store, cfg['previous'])
        same = ('candidates', 'opponent', 'players', 'bank', 'sources', 'clock', 'nodes')
        if before['action'] != 'continue' or any(
                before['settings'].get(k) != cfg.get(k) for k in same):
            raise ValueError('the earlier block did not continue with the same candidate and bank')
        rows = before['rows'] + rows
    result = dict(decide(rows, rule, cfg.get('sources')), rows=rows, settings=cfg)
    ref = objects.save(store, f"clocks/{cfg['stage']}.json", result)
    return dict(result=ref, action=result['action'], score=result['score'], se=result['se'])
