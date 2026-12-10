"""MSH-55.5 (Bootstrap): the classical-teacher campaign that qualified F1.

Finished. The equal-time development rankings and the formal test that
qualified F1 (generation 36c869f3…) are stored in `STORE`.
"""

from tools.learning import assets

ROOT = assets.BUCKET + '/chess/mshogi.chess.match.v1'
STORE = ROOT + '/sources/bootstrap-611137b'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-55.5'
CLASSICAL = '33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe'
CLASSICAL_BINARY = 'e8b0a16d205ac60e22015f5c957ef5f667c1751ebccd80399f8596b761c19444'
F1 = '36c869f30eae4658a6a36894f7ecb75c66726e28d79a2d1d67d716d50889efbb'
# F1's original format-1 export. The bundled model b392c294… is its exact
# format-2 re-encoding.
F1_MODEL = 'a2124a2b8b00873d2a3916ed66f20d626d32d6221c744fcdb1880271b39a756b'

DECISIONS = [
    dict(kind='rank', key='development/development-base.json'),
    dict(kind='rank', key='development/development-extension.json'),
    dict(kind='formal-counts', key='pointwise-formal-v1/formal-result.json'),
]
