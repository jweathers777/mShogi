"""Fit and compare topology and coverage on common family-disjoint validation data."""
import collections
import gzip
import json
import math
import statistics
import subprocess
import time

import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle, network, trainer
from .audit import cluster, probability

BASE_FITS = [ ('prefix64',4096,64,'linear'), ('full64',16384,64,'linear'),
              ('full128',16384,128,'linear'), ('nonlinear64',16384,64,'residual8') ]


def write_predictions(store,key,rows):
    data = gzip.compress(b''.join(encode(r) for r in rows),mtime=0)
    assets.put(store,key,data)


def predictions(store,key):
    return [decode(line) for line in gzip.decompress(store.get(key)).splitlines()]


def read_assets(store,end,work):
    info = decode(store.get(f'dataset-{end}.json'))
    root=work/'datasets'
    assets.fetch(root,info['id'],assets.cloud(network.GAME,network.PROFILE))
    return list(assets.ancestry(root,[info['id']]))


def sample_id(data,row):
    return f"{data.id}/{row['game_id']}/{row['ply']}"


@torch.no_grad()
def assess(model,lineage,part='validation'):
    inputs,_ = trainer.load_split(lineage,part,.25)
    quantized = network.quantized_predictor(model)
    raw = torch.cat([model(x) for x in inputs.split(256)]).tolist()
    integer = torch.cat([quantized(x) for x in inputs.split(256)]).tolist()
    families=collections.defaultdict(list)
    result=[]
    cursor=0
    for data in lineage:
        for row in data.rows(part):
            soft=probability(row['teacher_cp'])
            y=.75*soft + .25*row['result_to_move']
            p=probability(integer[cursor])
            r=dict(id=sample_id(data,row),family=row['family'],cp=integer[cursor],p=p,
                   target=y,teacher_p=soft,outcome=row['result_to_move'],
                   loss=(p-y)**2,float_loss=(probability(raw[cursor])-y)**2,
                   pieces=len(row['inputs'][0]),source=row['game_id'].split('-')[0])
            result.append(r)
            cursor+=1
    if cursor!=len(integer):
        raise ValueError('assessment row count changed')
    return result


def summarize(rows):
    by_phase=collections.defaultdict(list)
    by_source=collections.defaultdict(list)
    by_calibration=collections.defaultdict(list)
    for r in rows:
        phase='late' if r['pieces']<=12 else 'middle' if r['pieces']<=24 else 'early'
        by_phase[phase].append(r['loss'])
        by_source[r['source']].append(r['loss'])
        by_calibration[min(9,int(r['p']*10))].append(r['outcome'])
    return dict(rows=len(rows),mse=statistics.mean(r['loss'] for r in rows),
                float_mse=statistics.mean(r['float_loss'] for r in rows),
                teacher_mse=statistics.mean((r['p']-r['teacher_p'])**2 for r in rows),
                outcome_brier=statistics.mean((r['p']-r['outcome'])**2 for r in rows),
                mean_cp=statistics.mean(r['cp'] for r in rows),min_cp=min(r['cp'] for r in rows),
                max_cp=max(r['cp'] for r in rows),phase_mse={p:statistics.mean(v) for p,v in by_phase.items()},
                source_mse={p:statistics.mean(v) for p,v in by_source.items()},
                calibration={str(p):[len(v),statistics.mean(v)] for p,v in by_calibration.items()})


def fit(store,cfg,work,index,evidence):
    selected = cfg.get('contender')
    if selected:
        label,end,width,topology = selected
    else:
        label,end,width,topology = BASE_FITS[index]
    eval_end=cfg.get('validation_end',16384)
    evaluation=read_assets(store,eval_end,work)
    fit_id=decode(store.get(f'dataset-{end}.json'))['id']
    assets.fetch(work/'datasets',fit_id,assets.cloud(network.GAME,network.PROFILE))
    parent=decode(store.get('baseline.json'))['id']
    settings=dict(dataset=fit_id,validation_dataset=evaluation[-1].id,seed=555,width=width,
                  batch_size=1024,epochs=20,threads=2,learning_rate=.001,patience=3,
                  outcome_weight=.25,parent_generation=parent,defer_test=True,topology=topology)
    if 'initialize_from' in cfg:
        settings['initialize_from']=cfg['initialize_from']
    remote=lifecycle.store()
    t=time.monotonic()
    run=trainer.train(work,settings,remote,resume=True)
    spec,state=lifecycle.read_checkpoint(work,run['training_id'],run['checkpoint_step'],remote)
    model=network.make_network(width,topology)
    model.load_state_dict(state['model'])
    q=assess(model,evaluation)
    write_predictions(evidence,f'fits/{label}/validation.jsonl.gz',q)
    training=trainer.dataset_lineage(work/'datasets',trainer.configuration(settings))
    # A deterministic spread of training rows measures the generalization gap.
    tr=assess(model,training,'train')
    metrics=dict(validation=summarize(q),training=summarize(tr))
    result=dict(name=label,settings=settings,run=run,metrics=metrics,
                train_seconds_to_assessment=time.monotonic()-t)
    # Timings belong in run evidence. The durable decision must be idempotent.
    assets.put(store,f'fits/{label}.json',encode({k:v for k,v in result.items() if not k.startswith('train_seconds')}))
    return result


def compare_rows(left,right):
    if len(left)!=len(right) or any(x['id']!=y['id'] for x,y in zip(left,right,strict=True)):
        raise ValueError('comparison requires identical held-out inputs and ordering')
    return cluster((a['family'],a['loss']-b['loss']) for a,b in zip(left,right,strict=True))


def diagnostics(store,cfg,work,evidence):
    data=read_assets(store,16384,work)
    samples=[]
    requests=[]
    for d in data:
        games={r['opening_id']:r for r in d.rows('games')}
        openings={r['id']:r for r in d.rows('openings')}
        for row in d.rows('validation'):
            game=games[row['game_id']]
            opening=openings[row['game_id']]
            requests.append(encode(dict(moves=opening['moves']+game['moves'][:row['ply']],searches={})))
            samples.append(row)
    cp = subprocess.run(['/opt/engines/chess_teacher'],input=b''.join(requests),capture_output=True,check=True)
    frozen=[decode(line)['static_cp'] for line in cp.stdout.splitlines()]
    names=[f[0] for f in BASE_FITS]
    rows={name:predictions(evidence,f'fits/{name}/validation.jsonl.gz') for name in names}
    classical=[dict(r,cp=v,p=probability(v),loss=(probability(v)-r['target'])**2,
                    float_loss=(probability(v)-r['target'])**2)
               for r,v in zip(rows['full64'],frozen,strict=True)]
    best_linear=min(('full64','full128'),key=lambda k:statistics.mean(r['loss'] for r in rows[k]))
    gain=compare_rows(rows[best_linear],rows['nonlinear64'])
    prefix=decode(store.get('fits/prefix64.json'))['run']
    full=decode(store.get('fits/full64.json'))['run']
    step=min(full['validation_history'],key=lambda ep:abs(ep['step']-prefix['checkpoint_step']))['step']
    _,state=lifecycle.read_checkpoint(work,full['training_id'],step,lifecycle.store())
    model=network.make_network(64,'linear')
    model.load_state_dict(state['model'])
    equal_updates=compare_rows(rows['prefix64'],assess(model,data))
    result=dict(classical=summarize(classical),classical_minus_best=compare_rows(classical,rows[best_linear]),
                prefix_minus_full=compare_rows(rows['prefix64'],rows['full64']),best_linear=best_linear,
                comparable_updates=dict(prefix_step=prefix['checkpoint_step'],full_step=step,difference=equal_updates),
                best_linear_minus_nonlinear=gain,nonlinear_admitted=gain['mean']>=gain['se'])
    assets.put(store,'fits/decision.json',encode(result))
    return result
