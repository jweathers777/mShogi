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
    fit = decode(store.get(f'fits/{chosen["candidate"]}.json'))['run']
    baseline = decode(store.get('baseline.json'))
    if (
        chosen['model'] != dict(sha256=fit['model_id'], export_id=fit['export_id'])
        or chosen['model']['sha256'] != plan['model']
        or plan['baseline'] != baseline['id']
        or plan['binary_sha256'] != baseline['settings']['binary_sha256']
        or cfg['partition'] != 'qualification'
        or cfg.get('match_image', cfg['image']) != plan['image']
        or cfg['candidate'] != chosen['candidate']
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


def verify_stop(rows, stop, maximum):
    result = decision.formal_prefix(rows)
    if any(
        stop[k] != result[k] for k in ('decision', 'pentanomial', 'prefix', 'llr', 'lower', 'upper')
    ):
        raise ValueError('recomputed formal stopping evidence differs')
    if not 1 <= result['prefix'] <= maximum or (
        result['decision'] is None and result['prefix'] != maximum
    ):
        raise ValueError('no formal boundary before the declared maximum')
    return result


def finish(store, cfg, work, evidence):
    plan = verify_plan(store, cfg)
    cat = generation.load_catalog(store, cfg)
    stop = decode(evidence.get(f'matches/{cfg["series"]}/stop.json'))
    rows = decision.read_pairs(
        store, evidence, cat, cfg, cfg['candidate'], 0, stop['prefix'], 'qualification'
    )
    result = verify_stop(rows, stop, plan['maximum'])
    path = f'matches/{cfg["series"]}/{cfg["candidate"]}/'
    keys = [key[len(path) :].split('/') for key in evidence.list(path)]
    observed = {int(parts[0]) for parts in keys if parts[0].isdigit()}
    completed = {int(parts[0]) for parts in keys if parts[1:] == ['pair.json']}
    result['partial_indexes'] = sorted(observed - completed)
    result['overshoot_indexes'] = sorted(i for i in completed if i >= stop['prefix'])
    result['overshoot'] = len(result['overshoot_indexes'])
    result.update(
        maximum=plan['maximum'],
        series=cfg['series'],
        candidate_generation=plan['candidate_generation'],
    )
    record = lifecycle.read_generation(work, plan['candidate_generation'], lifecycle.store())
    selected = decode(store.get('final-selection.json'))
    if (
        record['status'] != 'candidate'
        or record['model'] != selected['model']
        or record['parent_generation'] != plan['baseline']
    ):
        raise ValueError('registered candidate differs from the model or opponent actually tested')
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
