"""Re-derive the stored game decisions of a campaign from durable objects.

A campaign module lists its decisions in `DECISIONS`. Each entry names a
stored object (`key`, optional `sha256`) and a `kind`:

- `approval`: the stored object equals the module's `value`;
- `clock`: a block decision with its rows; `rule` names the entry of the
  module's `RULES`;
- `formal`: an ordered SPRT result with its rows;
- `formal-counts`: an SPRT result that keeps only its pentanomial counts;
- `screen`: one round of the adaptive screen with its pair rows;
- `rank`: an equal-time development ranking that keeps its paired
  differences and node rates;
- `fixed-comparison`: a fixed set of paired contrasts from its original blocks.

`python -m tools.learning.campaign.replay CAMPAIGN...` prints one line per
decision and fails on the first difference. It reads the campaign stores only.
"""

import argparse
import importlib
import math

from tools.experiments.core import encode
from tools.experiments.gcp import GCSStore
from tools.strength import stats
from . import clock, estimate, objects, screen


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-15)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def expect(stored, derived, fields, key):
    for field in fields:
        if not same(stored[field], derived[field]):
            raise ValueError(f'{key}: stored {field} {stored[field]!r} differs from {derived[field]!r}')


def clock_decision(campaign, entry, stored):
    sources = stored.get('settings', {}).get('sources') or entry.get('sources')
    derived = clock.decide(stored['rows'], campaign.RULES[entry['rule']], sources)
    expect(stored, derived, ('action', 'score', 'se', 'interval', 'overall', 'sources'), entry['key'])
    return derived['action']


def formal_decision(campaign, entry, stored):
    derived = estimate.ordered_sprt(stored['rows'], getattr(campaign, 'SPRT', estimate.SPRT))
    fields = ('decision', 'prefix', 'pentanomial', 'llr', 'lower', 'upper', 'score', 'elo', 'wdl')
    expect(stored, derived, fields, entry['key'])
    return derived['decision']


def formal_counts(campaign, entry, stored):
    counts = stored['pentanomial']
    derived = dict(estimate.sprt_status(counts, getattr(campaign, 'SPRT', estimate.SPRT)),
                   **stats.estimate(counts))
    if sum(counts) + stored['unscored_pairs'] != stored['prefix']:
        raise ValueError(f"{entry['key']}: counts do not cover the stopping prefix")
    expect(stored, derived, ('decision', 'llr', 'lower', 'upper', 'score', 'elo', 'pairs'), entry['key'])
    return derived['decision']


def rank(campaign, entry, stored):
    """Fastest candidate within one paired standard error of the best."""
    differences = stored['paired_differences']
    eligible = [n for n, d in differences.items() if d['mean'] <= d['se']]
    selected = max(eligible, key=stored['candidate_nps'].__getitem__)
    enters = stored['common_scores'][selected] >= stats.expected_score(10)
    derived = dict(selected=selected, enters_qualification=enters)
    expect(stored, derived, ('selected', 'enters_qualification'), entry['key'])
    return selected


def screen_round(campaign, entry, stored):
    # JSON object keys are sorted on disk; tied leaders use the declared candidate order.
    tables = {n: stored['tables'][n] for n in stored['settings']['candidates'] if n in stored['tables']}
    if tables.keys() != stored['tables'].keys():
        raise ValueError(f"{entry['key']}: unknown screen candidate")
    derived = screen.decide(tables, stored['settings'].get('drop_se', screen.DROP_SE))
    expect(stored, derived, ('leader', 'common', 'common_scores', 'differences'), entry['key'])
    if [n for n in tables if n not in derived['dropped']] != stored['active']:
        raise ValueError(f"{entry['key']}: stored active candidates differ")
    stop = screen.stopping(stored['settings'], stored['pairs'], stored['active'], stored['dropped'])
    expect(stored, stop, stop.keys(), entry['key'])
    return derived['leader']


def fixed_comparison(campaign, entry, stored):
    store = GCSStore(campaign.STORE)
    derived = campaign.fixed_evidence([objects.fetch(store, ref) for ref in stored['blocks']])
    expect(stored, derived, derived.keys(), entry['key'])
    return derived['confirmation_candidate']


KINDS = {'clock': clock_decision, 'screen': screen_round, 'formal': formal_decision, 'formal-counts': formal_counts,
         'rank': rank, 'fixed-comparison': fixed_comparison}


def run(campaign):
    store = GCSStore(campaign.STORE)
    lines = []
    for entry in campaign.DECISIONS:
        stored = (objects.fetch(store, entry) if 'sha256' in entry else objects.get(store, entry['key']))
        if entry['kind'] == 'approval':
            if stored != entry['value']:
                raise ValueError(f"{entry['key']}: stored approval differs")
            outcome = 'approved'
        else:
            outcome = KINDS[entry['kind']](campaign, entry, stored)
        lines.append(dict(campaign=campaign.__name__.rsplit('.', 1)[-1], key=entry['key'],
                          kind=entry['kind'], outcome=outcome))
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaigns', nargs='+')
    args = parser.parse_args()
    for name in args.campaigns:
        for line in run(importlib.import_module(f'tools.learning.campaigns.{name}')):
            print(encode(line).decode(), end='', flush=True)


if __name__ == '__main__':
    main()
