"""Apply the predeclared SPRT to the ordered opening prefix, including interrupted jobs."""

from tools.experiments.core import decode, encode
from tools.learning import assets, lifecycle
from tools.strength import stats
from . import decision, generation


class Observer:
    def __init__(self, evidence, series, candidate, openings, limit, series_id):
        self.evidence = evidence
        self.series = series
        self.candidate = candidate
        self.openings = openings
        self.limit = limit
        self.series_id = series_id
        self.next = 0
        self.counts = [0] * 5
        self.sprt = stats.Sprt(elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30)

    def advance(self):
        stop = f'matches/{self.series}/stop.json'
        if self.evidence.exists(stop):
            return True
        while self.next < self.limit:
            key = f'matches/{self.series}/{self.candidate}/{self.next:05}/pair.json'
            try:
                pair = decode(self.evidence.get(key))
            except FileNotFoundError:
                return False
            if pair.get('configuration_sha256') != self.series_id:
                raise ValueError('formal pair uses a different measurement configuration')
            root = self.openings[self.next]
            if (pair['i'], pair['opening'], pair['family']) != (
                self.next,
                root['id'],
                root['family'],
            ):
                raise ValueError('formal pair identity changed')
            self.next += 1
            if pair['pair_score'] is not None:
                bin_index = stats.pentanomial([pair['pair_score']]).index(1)
                self.counts[bin_index] += 1
            result = self.sprt.status(self.counts)
            if result['decision'] is not None or self.next == self.limit:
                assets.put(
                    self.evidence,
                    stop,
                    encode(dict(result, prefix=self.next, pentanomial=self.counts)),
                )
                return True
        return False


def verify_plan(store, cfg):
    plan = decode(store.get('formal-plan.json'))
    chosen = decode(store.get('final-selection.json'))
    if (
        cfg['candidate'] != chosen['candidate']
        or plan['candidate_generation'] != chosen['id']
        or not 2400 <= plan['maximum'] <= 3600
        or cfg['end'] > plan['maximum']
        or cfg['slots'] != plan['slots']
        or cfg['series'] != plan['series']
        or cfg.get('nodes')
        or cfg['openings_sha256'] != plan['openings_sha256']
    ):
        raise ValueError('formal dispatch differs from the predeclared test')
    return plan


def finish(store, cfg, work, evidence):
    plan = verify_plan(store, cfg)
    cat = generation.load_catalog(store, cfg)
    stop = decode(evidence.get(f'matches/{cfg["series"]}/stop.json'))
    rows = decision.read_pairs(
        store, evidence, cat, cfg, cfg['candidate'], 0, stop['prefix'], 'qualification'
    )
    result = decision.formal_prefix(rows)
    if result['decision'] != stop['decision'] or result['pentanomial'] != stop['pentanomial']:
        raise ValueError('recomputed formal stopping evidence differs')
    path = f'matches/{cfg["series"]}/{cfg["candidate"]}/'
    completed = [
        int(key[len(path) :].split('/')[0])
        for key in evidence.list(path)
        if key.endswith('/pair.json')
    ]
    result['overshoot_indexes'] = sorted(i for i in completed if i >= stop['prefix'])
    result['overshoot'] = len(result['overshoot_indexes'])
    result.update(
        maximum=plan['maximum'],
        series=cfg['series'],
        candidate_generation=plan['candidate_generation'],
    )
    record = lifecycle.read_generation(work, plan['candidate_generation'], lifecycle.store())
    if result['decision'] == 'H1':
        qualified = dict(
            record,
            status='qualified',
            candidate_generation=plan['candidate_generation'],
            match={**result, 'settings': plan},
        )
        result['qualified_generation'] = lifecycle.save_generation(
            work, qualified, None, lifecycle.store()
        )
    assets.put(store, 'formal-result.json', encode(result))
    return result
