"""MSH-305 (Learning Pipeline Consolidation): end-to-end check of the campaign operations.

Plays a short screen, a clocked block and a formal series at a fast clock on
exposed spare families. It checks the image, the runner and the shared code.
It is not a strength measurement.
"""

import sys

from tools.learning.campaign import jobs, operations
from . import msh555

STORE = msh555.ROOT + '/sources/msh305-check'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-305'
APPROVAL = 'doc-2 revision 2, first tranche (US$80), approved by John on 2026-12-10'
RULES = {'check': lambda score, se: 'measured'}
OPERATIONS = operations.standard(sys.modules[__name__])
DECISIONS = [dict(kind='clock', key='clocks/check.json', rule='check')]

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
