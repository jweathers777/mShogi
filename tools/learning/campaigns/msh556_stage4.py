"""Approved 128M-position Chess comparison with fixed optimizer-work attribution."""
import sys

from tools.learning import stack
from tools.learning.campaign import jobs
from . import msh556_stages

STORE = msh556_stages.STORE
EVIDENCE = msh556_stages.EVIDENCE
APPROVAL = 'Chess stage 4, 128M eligible positions, US$20, approved by John on 2026-12-12 at 8a5c66e'
DECISIONS = []
OPERATIONS = {'generate': stack.generate}


if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
