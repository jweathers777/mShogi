"""MSH-55.6, the approved fixed-architecture Chess scaling comparison."""

import sys

from tools.learning.campaign import jobs
from . import msh556_stages as stages

STORE = stages.STORE
EVIDENCE = stages.EVIDENCE
APPROVAL = 'Chess stage 3, 64M eligible positions, US$15, approved by John on 2026-12-12 at d22c5e1'
DECISIONS = []
OPERATIONS = {name: stages.OPERATIONS[name] for name in (
    'generate', 'dataset_audit', 'fit', 'register_candidates', 'screen', 'screen-result')}


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
