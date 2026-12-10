"""The formal test: an ordered SPRT over reserved fresh families.

Settings are a match series (see `matches`) with one candidate, `first` 0 and
`end` the declared maximum, plus `plan`: a reference to the plan object that
John approved. The plan fixes `series`, `candidate`, `opponent`, both model
digests, `bank` (its SHA-256), `maximum`, `sprt`, `clock`, `slots` and
`image`. Every formal operation checks the settings against it. Every
worker slot checks the stored ordered prefix before it starts a pair. The
first slot that sees a boundary or the maximum writes
`matches/SERIES/stop.json`; no slot starts a pair after it. Pairs that were in
play at the stop are overshoot. They are recorded but never counted.
"""

from tools.experiments.core import decode, encode
from tools.learning import assets
from tools.strength import stats
from . import estimate, matches, objects


class Observer:
    def __init__(self, evidence, cfg, bank, identity):
        (self.candidate,) = cfg['candidates']
        self.evidence = evidence
        self.series = cfg['series']
        self.bank = bank
        self.limit = cfg['end']
        self.identity = identity
        self.next = 0
        self.counts = [0] * 5
        self.sprt = stats.Sprt(**cfg.get('sprt', estimate.SPRT))

    def advance(self):
        """Read the new ordered prefix. True when the test has stopped."""
        stop = f'matches/{self.series}/stop.json'
        if self.evidence.exists(stop):
            return True
        while self.next < self.limit:
            key = matches.pair_key(self.series, self.candidate, self.next) + '/pair.json'
            try:
                pair = decode(self.evidence.get(key))
            except FileNotFoundError:
                return False
            if pair.get('configuration_sha256') != self.identity:
                raise ValueError('formal pair uses a different measurement configuration')
            root = self.bank[self.next]
            if (pair['i'], pair['opening'], pair['family']) != (self.next, root['id'], root['family']):
                raise ValueError('formal pair identity changed')
            self.next += 1
            if pair['pair_score'] is not None:
                self.counts[stats.pentanomial([pair['pair_score']]).index(1)] += 1
            result = self.sprt.status(self.counts)
            if result['decision'] is not None or self.next == self.limit:
                assets.put(self.evidence, stop,
                           encode(dict(result, prefix=self.next, pentanomial=self.counts)))
                return True
        return False


def check(store, cfg):
    """The approved plan. The settings must match it exactly."""
    if cfg.get('nodes') or cfg['first'] != 0 or len(cfg['candidates']) != 1:
        raise ValueError('a formal test is one clocked candidate from the first reserved family')
    plan = objects.fetch(store, cfg['plan'])
    (candidate,) = cfg['candidates']
    actual = dict(series=cfg['series'], candidate=candidate, opponent=cfg['opponent'],
                  candidate_model=cfg['players'][candidate].get('model'),
                  opponent_model=cfg['players'][cfg['opponent']].get('model'),
                  bank=cfg['bank']['sha256'], maximum=cfg['end'], sprt=cfg.get('sprt', estimate.SPRT),
                  clock=cfg['clock'], slots=cfg['slots'], image=cfg['image'])
    differs = sorted(k for k in actual if plan.get(k) != actual[k])
    if differs:
        raise ValueError(f'formal settings differ from the approved plan: {differs}')
    return plan


def run(store, evidence, cfg, work, index):
    check(store, cfg)
    bank = objects.fetch(store, cfg['bank'])
    return matches.run(store, evidence, cfg, work, index,
                       observer=lambda ids: Observer(evidence, cfg, bank, ids[cfg['candidates'][0]]))


def verify(rows, stop, maximum, sprt=estimate.SPRT):
    """Recompute the stop from the ordered rows."""
    result = estimate.ordered_sprt(rows, sprt)
    if any(stop[k] != result[k] for k in ('decision', 'pentanomial', 'prefix', 'llr', 'lower', 'upper')):
        raise ValueError('recomputed formal stopping evidence differs')
    if not 1 <= result['prefix'] <= maximum or (result['decision'] is None and result['prefix'] != maximum):
        raise ValueError('no formal boundary before the declared maximum')
    return result


def finish(store, evidence, cfg, promote=None):
    """Verify the stop, record overshoot and, on H1, call `promote(result)`."""
    plan = check(store, cfg)
    (candidate,) = cfg['candidates']
    stop = decode(evidence.get(f"matches/{cfg['series']}/stop.json"))
    rows = matches.read(store, evidence, cfg, candidate, 0, stop['prefix'])
    result = verify(rows, stop, cfg['end'], cfg.get('sprt', estimate.SPRT))
    path = f"matches/{cfg['series']}/{candidate}/"
    keys = [key[len(path):].split('/') for key in evidence.list(path)]
    observed = {int(p[0]) for p in keys if p[0].isdigit()}
    completed = {int(p[0]) for p in keys if p[0].isdigit() and p[1:] == ['pair.json']}
    overshoot = sorted(i for i in completed if i >= stop['prefix'])
    result.update(maximum=cfg['end'], series=cfg['series'], overshoot=len(overshoot),
                  overshoot_indexes=overshoot, partial_indexes=sorted(observed - completed),
                  rows=rows, settings=cfg, plan=plan)
    if result['decision'] == 'H1':
        if promote is None:
            raise ValueError('an H1 result needs the campaign promotion')
        result['qualified_generation'] = promote({k: v for k, v in result.items() if k != 'rows'})
    ref = objects.save(store, 'formal/result.json', result)
    return dict(result=ref, decision=result['decision'], prefix=result['prefix'],
                pentanomial=result['pentanomial'], llr=result['llr'])
