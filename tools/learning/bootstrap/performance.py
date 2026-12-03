"""Measure C3 search work, clock integrity and fixed tactical errors before development."""
import collections
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

from tools.experiments.core import decode, encode
from tools.learning import assets, lifecycle
from tools.strength import workflow
from . import catalog, generation, matches


def bench(player,root,cpu,directory):
    command=['taskset','-c',str(cpu),player['path'],*player['args']]
    env=dict(os.environ,MSHOGI_MODEL_DIR=str(directory/'models'))
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env) as proc:
        def send(s):
            proc.stdin.write(s+'\n')
            proc.stdin.flush()
        def until(prefix):
            lines=[]
            while True:
                line=proc.stdout.readline()
                if not line:
                    raise RuntimeError('premature UCI EOF')
                line=line.strip()
                lines.append(line)
                if line.startswith(prefix):
                    return lines
        send('uci')
        until('uciok')
        for o in player['options']:
            send(f"setoption name {o['name']} value {o['value']}")
        send('isready')
        ready=until('readyok')
        if f"info string ChessEvaluator {player['model_identity']}" not in ready:
            raise ValueError('incorrect benchmark evaluator')
        base='fen '+root['fen'] if root.get('fen') else 'startpos'
        moves=' moves '+' '.join(root['moves']) if root.get('moves') else ''
        send('position '+base+moves)
        start=time.monotonic()
        send('go nodes 50000')
        info=until('bestmove')
        elapsed=time.monotonic()-start
        send('quit')
        proc.wait(timeout=5)
        depth,nodes,ms=next(tuple(map(int,m.groups())) for line in reversed(info) if (m:=matches.INFO.match(line)))
        return dict(id=root['id'],depth=depth,nodes=nodes,engine_ms=ms,wall=elapsed,
                    nps=nodes/elapsed,transport_ms=elapsed*1000-ms,move=info[-1].split()[1])


def diagnostics(evidence,work,name,players):
    model=players[0]['model_identity']
    os.environ['MSHOGI_MODEL_DIR']=str(work/'models')
    args=type('Options',(),vars(catalog.TOOLS)|dict(suite=catalog.SOURCE/'chess-blunders-msh161.json',split=None,
              chess_model=None if model==matches.CLASSICAL else model,movetime=None,out=work/'blunder.json',
              depth=16,nodes=50_000))()
    workflow.blunders(args)
    raw=(work/'blunder.json').read_bytes()
    assets.put(evidence,f'diagnostics/{name}/blunders.json',raw)
    # Every listed answer is verified by native legal move generation and adjudication.
    tactics=[
        ('fool',['f2f3','e7e5','g2g4']),
        ('scholar',['e2e4','e7e5','f1c4','b8c6','d1h5','g8f6']),
        ('rank',['f2f4','e7e5','g2g4']),
        ('mirror',['e2e4','f7f6','d2d4','g7g5']),
    ]
    tested=[]
    for label,moves in tactics:
        r=workflow.position(args,{'moves':moves},prove=True)
        if not r['answers']:
            raise ValueError(f'no rules-proved immediate win at {label}')
        move=workflow.board_action(workflow.search(args,r['root']['record']),'chess')
        tested.append(dict(id=label,answers=r['answers'],move=move,passed=move in r['answers']))
    data=decode(raw)
    return dict(avoided=data['avoided'],reference_matches=data['matched_reference'],positions=len(data['rows']),tactics=tested)


def measure(store,cfg,work,index,evidence):
    cat=generation.load_catalog(store,cfg)
    name=cfg['candidates'][index]
    players=matches.stage_players(store,work,name)
    cpu=matches.physical_cpus()
    roots=decode((catalog.SOURCE/'bench-chess-v1.json').read_bytes())['positions']
    observed={}
    for count in (1,2) if len(cpu)>=2 else (1,):
        entries=[[],[]]
        # Each CPU sees both engines at both occupancies. Identical roots and
        # fresh engine processes isolate load from opening or model changes.
        for rep in range(2):
            def one(slot):
                # Apply the same permutation to each run while interleaving engines.
                observations=[]
                for j,root in enumerate(roots):
                    player=(j+slot+rep)%2
                    observations.append((player,bench(players[player],root,cpu[slot],work)))
                return observations
            with ThreadPoolExecutor(count) as pool:
                for rows in pool.map(one,range(count)):
                    for player,sample in rows:
                        entries[player].append(sample)
        observed[count]=entries
    timing={}
    # Repeat the same four color games at both densities; screen technical
    # flags and retain all reports. These families never earn development Elo.
    for count in observed:
        start=time.monotonic()
        series=f'density-{name}-{count}'
        settings=cfg|dict(candidate=name,slots=count,partition='performance',series=series,
                          first=0,end=2,tasks=1)
        matches.run(store,settings,work,0,evidence)
        seconds=time.monotonic()-start
        by_engine=[[],[]]
        for j in range(2):
            for swap in range(2):
                r=decode(evidence.get(f'matches/{series}/{name}/{j:05}/{swap}/result.json'))
                if r['score'] is None:
                    raise ValueError('incomplete performance pair')
                for i,turns in enumerate(r['telemetry']):
                    by_engine[i].extend(t[0] for t in turns)
        timing[count]=dict(seconds=seconds,depth=[statistics.median(v) for v in by_engine])
    comparison=dict(recommended=1)
    if 2 in timing:
        nps={k:[statistics.median(r['nps'] for r in side) for side in sample] for k,sample in observed.items()}
        ratio=[b/a for a,b in zip(nps[1],nps[2],strict=True)]
        speedup=timing[1]['seconds']/timing[2]['seconds']
        relative=ratio[0]/ratio[1]
        fair=(min(ratio)>=.95 and abs(relative-1)<=.03 and speedup>1
              and min(b-a for a,b in zip(timing[1]['depth'],timing[2]['depth'],strict=True))>=-1)
        comparison=dict(recommended=2 if fair else 1,speedup=speedup,nps_ratio=ratio,relative=relative)
    result=dict(candidate=name,cpu=cpu,timing=timing,comparison=comparison,
                fixed_work=observed,diagnostics=diagnostics(evidence,work,name,players))
    assets.put(evidence,f'diagnostics/{name}/performance.json',encode(result))
    return dict(name=name,comparison=comparison,timing=timing,diagnostics=result['diagnostics'])
