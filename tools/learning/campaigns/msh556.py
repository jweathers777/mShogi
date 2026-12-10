"""MSH-55.6 (Iterative Self-Improvement), first campaign: learned-engine supply.

Finished with `stop`: the width comparison kept width 64, and the locked
descendant did not pass the two development blocks against F1 at 60+0.6.
"""

from . import msh555

STORE = msh555.ROOT + '/sources/self-improvement-556-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-55.6'
APPROVAL = '7226aaaae80883eae197b0052b2003d614494409e3668dab16f52c2a0cd95368'
DECISION = 'development-decision.json'


def development(score, se):
    return 'pass' if score >= 0.53 else 'stop' if score <= 0.49 else 'continue'


RULES = {
    'width': lambda score, se: '128' if score > 0.5 + se else '64',
    'first': development,
    # The second block decides on all 384 pairs of both blocks.
    'second': lambda score, se: 'pass' if score >= 0.5144 else 'stop',
}

DECISIONS = [
    dict(kind='clock', key='clocks/width.json', rule='width'),
    dict(kind='clock', key='clocks/first.json', rule='first'),
    dict(kind='clock', key='clocks/second.json', rule='second'),
]
