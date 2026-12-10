"""MSH-55.6 (Iterative Self-Improvement), second campaign: search values at F1 self-play leaves.

Finished with H0: the locked finalist passed development against F1, did not
regress against classical, and the formal SPRT against F1 accepted H0 after
856 ordered pairs. `EXPOSURE` lists the stored objects whose families, roots
and prefixes a later campaign must treat as exposed. The formal bank's
unplayed families stay reserved for a later formal test (doc-2 section 3).
"""

from tools.experiments.core import digest, encode
from . import msh555, msh556

STORE = msh555.ROOT + '/sources/self-improvement-556-leaves-v2'
EVIDENCE = msh556.EVIDENCE + '/leaves-v2'
SEED = 55602
APPROVED = dict(
    proposal='7e618206fee180d978256cbe52323579ab0e6b6c',
    approval_commit='dc07d7298633b351f797a7f382a5c2e4db4e8109',
    cap_usd=15,
    parent=msh555.F1,
    model=msh555.F1_MODEL,
    binary=msh555.CLASSICAL_BINARY,
    seed=SEED,
    legal_first=3_556_020_000,
    legal_candidates=24576,
    ordered_human_months=['2013-02', '2013-03'],
    march_sha256='89da64fc3c1fe3bfd571d7f626232189f3259aa728b46ea81e5cb8f3fdb34b9e',
    march_coordinates='0293f75b4c08c753e801f3afc84704acf2bf7f8412828cbfb2719fe29a48df9c',
    formal_authorized=False,
    previous_decision='048e4979c79bc6128f095752e1873bec71943eedd0c0f6aaa8e6f660e41222a3',
    dataset='29f69cd3f6239b8d093dbead1f7c0aa815ee2fa0cb921aadfe27befe2f58b58e',
)
APPROVAL = digest(encode(APPROVED))
FORMAL = dict(
    approval_commit='836c8d3e07079542e3eaed2a08d7cd21fdaad105',
    cap_usd=45,
    development=APPROVAL,
    selection='d7919f36a3b21382b44f2feba6b85c769808713fc741a823e23852480811e3e7',
    development_pass='937ed0ff101a353acde32fda9da4c27ed76c95d68b7507d5203be78349ee1cea',
    opponent=msh555.F1,
    clock='60+0.6',
    sprt=dict(elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30),
    maximum=3200,
)
FORMAL_APPROVAL = digest(encode(FORMAL))
SPRT = FORMAL['sprt']


def regression(score, se):
    return 'clear-regression' if score + 1.959964 * se < 0.5 else 'measured'


RULES = dict(msh556.RULES, classical=regression, attribution=regression)

DECISIONS = [
    dict(kind='approval', key='campaign.json', sha256=APPROVAL, value=APPROVED),
    dict(kind='approval', key='formal-approval.json', sha256=FORMAL_APPROVAL, value=FORMAL),
    dict(kind='clock', key='clocks/first.json', rule='first'),
    dict(kind='clock', key='clocks/classical.json', rule='classical'),
    dict(kind='clock', key='clocks/attribution.json', rule='attribution'),
    dict(kind='formal', key='formal/result.json'),
]

# Every earlier family, root and prefix: the leaf reservation folded the
# exposure of MSH-55.5 and the first campaign into these objects.
EXPOSURE = [
    'protected.json.gz',
    'protected-roots.json.gz',
    'banks/monitor.json.gz',
    'banks/panel.json.gz',
    'banks/development.json.gz',
    'banks/attribution.json.gz',
    'banks/spares.json.gz',
    'banks/fresh.json.gz',
    'banks/retained.json.gz',
    # The whole formal bank: its played families are exposed and its unplayed
    # families are reserved for a formal test.
    'formal/catalog.json.gz',
]
