"""Batch operations that every campaign can use.

`standard(program)` binds them to a campaign module. The module supplies
`EVIDENCE`, `RULES` (stage -> `rule(score, se)`) for clocked blocks and,
optionally, `promote(store, cfg, work, result)`, which registers the qualified
generation after an H1 formal result and returns its ID.

| Operation | Tasks | Effect |
| --- | --- | --- |
| `clock` | any | play a clocked block or its replacements |
| `clock-result` | 1 | decide the block by the stage rule |
| `screen` | any | play one round of the adaptive screen |
| `screen-result` | 1 | decide the round |
| `formal` | any | play the ordered formal test |
| `formal-result` | 1 | verify the stop and promote on H1 |
"""

from tools.experiments.gcp import GCSStore
from . import clock, formal, screen


def single(cfg):
    if cfg['tasks'] != 1:
        raise ValueError(f"{cfg['operation']} is one task")


def standard(program):
    def evidence():
        return GCSStore(program.EVIDENCE)

    def clock_result(store, cfg, work, index):
        single(cfg)
        return clock.summarize(store, evidence(), cfg, program.RULES[cfg['stage']])

    def screen_result(store, cfg, work, index):
        single(cfg)
        return screen.summarize(store, evidence(), cfg)

    def formal_result(store, cfg, work, index):
        single(cfg)
        promote = getattr(program, 'promote', None)
        return formal.finish(store, evidence(), cfg,
                             promote and (lambda result: promote(store, cfg, work, result)))

    return {
        'clock': lambda store, cfg, work, index: clock.run(store, evidence(), cfg, work, index),
        'clock-result': clock_result,
        'screen': lambda store, cfg, work, index: screen.run(store, evidence(), cfg, work, index),
        'screen-result': screen_result,
        'formal': lambda store, cfg, work, index: formal.run(store, evidence(), cfg, work, index),
        'formal-result': formal_result,
    }
