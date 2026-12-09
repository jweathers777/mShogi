"""Approved, digest-bound inputs for the next F1 development campaign."""

from tools.experiments.core import digest, encode
from tools.learning.iteration import common

STORE = common.ROOT + "/sources/self-improvement-556-leaves-v2"
EVIDENCE = common.EVIDENCE + "/leaves-v2"
SEED = 55602
LEGAL_FIRST = 3_556_020_000
MARCH = "0293f75b4c08c753e801f3afc84704acf2bf7f8412828cbfb2719fe29a48df9c"
APPROVED = dict(
    proposal="7e618206fee180d978256cbe52323579ab0e6b6c",
    approval_commit="dc07d7298633b351f797a7f382a5c2e4db4e8109",
    cap_usd=15,
    parent=common.F1,
    model=common.MODEL,
    binary=common.CLASSICAL_BINARY,
    seed=SEED,
    legal_first=LEGAL_FIRST,
    legal_candidates=24576,
    ordered_human_months=["2013-02", "2013-03"],
    march_sha256="89da64fc3c1fe3bfd571d7f626232189f3259aa728b46ea81e5cb8f3fdb34b9e",
    march_coordinates=MARCH,
    formal_authorized=False,
    previous_decision="048e4979c79bc6128f095752e1873bec71943eedd0c0f6aaa8e6f660e41222a3",
    dataset="29f69cd3f6239b8d093dbead1f7c0aa815ee2fa0cb921aadfe27befe2f58b58e",
)
APPROVAL = digest(encode(APPROVED))


def rank(*parts):
    return digest(encode([SEED, *parts]))


FORMAL = dict(
    approval_commit="836c8d3e07079542e3eaed2a08d7cd21fdaad105",
    cap_usd=45,
    development=APPROVAL,
    selection="d7919f36a3b21382b44f2feba6b85c769808713fc741a823e23852480811e3e7",
    development_pass="937ed0ff101a353acde32fda9da4c27ed76c95d68b7507d5203be78349ee1cea",
    opponent=common.F1,
    clock="60+0.6",
    sprt=dict(elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30),
    maximum=3200,
)
FORMAL_APPROVAL = digest(encode(FORMAL))
