#!/usr/bin/env python3
"""Checks of the machine interface (MSH-295). Run from the repository root:

    python3 benchmark/check_interface.py build/mShogiConsole build/mshogi-classic-engine

1. Fixed depth: the console and the interface play the same sessions from a
   fresh process each (the MSH-294 observation sessions with default
   settings). Every search must give the same move, score, interior nodes of
   the last iteration and quiescence nodes.
   Long depth-1 sessions pass positions with Lion double captures.
2. Round trip: at the start and along depth-1 games, every legal move must
   have its own valid text ("roundtrip"), so "play" finds the searched move.
3. Timing: deadline searches at the start and in mid-game; the wall time of
   each request against its budget.

Tenjiku runs both rules profiles (MSH-297): "tenjiku" is Adams, the console
game "tenjikushogi"; "tenjiku-muller" is Muller, "tenjikushogi-muller".

The exit status is 1 if a check fails. Output goes to stdout.
"""
import re
import subprocess
import sys
import time

CONSOLE, INTERFACE = sys.argv[1], sys.argv[2]
NAMES = {'chu': 'chushogi', 'tenjiku': 'tenjikushogi', 'tenjiku-muller': 'tenjikushogi-muller'}
# Protocol game and rules profile of each game
PROTOCOL = {'chu': ('chu', 'mshogi.chu.jcsa2019.v1'),
            'tenjiku': ('tenjiku', 'mshogi.tenjiku.adams1999-modern.v1'),
            'tenjiku-muller': ('tenjiku', 'mshogi.tenjiku.muller-completed.v1')}


def console(game, plan):
    """plan: list of (depth, count) searches that play their moves."""
    lines = [f'new {NAMES[game]}']
    for depth, count in plan:
        lines.append(f'depth {depth}')
        lines += ['search'] * count
    lines.append('quit')
    out = subprocess.run([CONSOLE], input='\n'.join(lines) + '\n', capture_output=True, text=True,
                         timeout=1800).stdout
    rows = []
    for block in out.split('Making move: ')[1:]:
        move = block.split()[0]
        nodes = int(re.search(r'^Nodes Searched += (-?\d+)', block, re.M).group(1))
        qnodes = int(re.search(r'^Quiescent Nodes Searched += (-?\d+)', block, re.M).group(1))
        score = int(re.search(r'^Score Estimate = (-?\d+)', block, re.M).group(1))
        m = re.fullmatch(r'[A-Za-z!+]*?(\d+[a-p])[-x](\d+[a-p])(\+?)', move)
        rows.append((f'{m.group(1)}-{m.group(2)}{m.group(3)}', score, nodes, qnodes))
    return rows


class Interface:
    def __init__(self, game):
        self.p = subprocess.Popen([INTERFACE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.ask('new {} {}'.format(*PROTOCOL[game]))

    def ask(self, line):
        self.p.stdin.write(line + '\n')
        self.p.stdin.flush()
        replies = []
        while True:
            reply = self.p.stdout.readline()
            if not reply:
                raise RuntimeError(f'interface ended after {line!r}')
            replies.append(reply.strip())
            if not reply.startswith('info '):
                return replies

    def close(self):
        self.p.stdin.write('quit\n')
        self.p.stdin.close()
        self.p.wait(timeout=30)


def fields(reply):
    words = reply.split()
    return dict(zip(words[2::2], words[3::2])) if words[0] == 'bestmove' else {}


def interface(game, plan):
    engine = Interface(game)
    rows = []
    for depth, count in plan:
        for _ in range(count):
            replies = engine.ask(f'go depth {depth}')
            best = replies[-1].split()
            f = fields(replies[-1])
            last = replies[-2].split()
            # Console move text has no visited square; keep the end squares.
            squares = re.fullmatch(r'(\d+[a-p])(?:-\d+[a-p])?-(\d+[a-p])(\+?)', best[1])
            rows.append((f'{squares.group(1)}-{squares.group(2)}{squares.group(3)}', int(f['score']),
                         int(last[last.index('nodes') + 1]) - 1, int(f['qnodes'])))
            ok = engine.ask(f'play {best[1]}')[0]
            if not ok.startswith('ok ') or ok.split()[1] != f['after']:
                raise RuntimeError(f'play {best[1]}: {ok}')
    engine.close()
    return rows


def fixed_depth():
    sessions = [('chu', f'chu-start-d{d}', [(d, 1)]) for d in (1, 2, 3, 4, 5)]
    sessions += [('chu', 'chu-mid6-d4', [(2, 6), (4, 1)]), ('chu', 'chu-mid20-d4', [(2, 20), (4, 1)]),
                 ('chu', 'chu-d1-120', [(1, 120)])]
    for t in ('tenjiku', 'tenjiku-muller'):
        sessions += [(t, f'{t}-start-d{d}', [(d, 1)]) for d in (1, 2, 3)]
        sessions += [(t, f'{t}-mid6-d2', [(1, 6), (2, 1)]), (t, f'{t}-mid20-d2', [(1, 20), (2, 1)]),
                     (t, f'{t}-d1-80', [(1, 80)])]
    failed = False
    for game, name, plan in sessions:
        a, b = console(game, plan), interface(game, plan)
        same = a == b
        failed |= not same
        print(f'{"same" if same else "DIFFERENT"} {name}: {len(a)} searches; last console {a[-1]} '
              f'interface {b[-1]}')
        if not same:
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    print(f'  search {i + 1}: console {x} interface {y}')
    return failed


def round_trip():
    failed = False
    for game, plies in (('chu', 120), ('tenjiku', 80), ('tenjiku-muller', 80)):
        engine = Interface(game)
        checked = 0
        for ply in range(plies + 1):
            reply = engine.ask('roundtrip')[0]
            if not reply.startswith('roundtrip ok'):
                print(f'roundtrip {game} ply {ply}: {reply}')
                failed = True
                break
            checked += int(reply.split()[2])
            if ply == plies:
                break
            best = engine.ask('go depth 1')[-1].split()
            if best[0] != 'bestmove':
                break
            engine.ask(f'play {best[1]}')
        engine.close()
        print(f'roundtrip {game}: {checked} moves over {ply + 1} positions')
    return failed


def timing():
    for game, prefix in (('chu', 0), ('chu', 30), ('tenjiku', 0), ('tenjiku', 30),
                         ('tenjiku-muller', 0), ('tenjiku-muller', 30)):
        for budget in (100, 1000, 3000):
            engine = Interface(game)
            for _ in range(prefix):
                engine.ask(f'play {engine.ask("go depth 1")[-1].split()[1]}')
            started = time.monotonic()
            replies = engine.ask(f'go depth 64 movetime {budget}')
            wall = (time.monotonic() - started) * 1000
            f = fields(replies[-1])
            print(f'timing {game} after {prefix} plies budget {budget} ms: wall {wall:.0f} ms, over by '
                  f'{wall - budget:.0f} ms, depth {f.get("depth")} status {f.get("status")} '
                  f'nodes {f.get("nodes")}')
            engine.close()


failed = fixed_depth()
failed |= round_trip()
timing()
print('FAILED' if failed else 'ALL CHECKS PASSED')
sys.exit(1 if failed else 0)
