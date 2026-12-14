"""Inspect a real extracted native package and exercise its bundled engine.

This external verifier is never bundled in the application.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

parser = argparse.ArgumentParser()
parser.add_argument('package_root', type=Path)
parser.add_argument('--report', type=Path, default=Path('package-smoke.json'))
args = parser.parse_args()
files = sorted(path for path in args.package_root.rglob('*') if path.is_file())
for path in files:
    lowered = path.name.lower()
    assert not any(marker in lowered for marker in ['fixture', 'test-driver', 'test_driver', 'mshogi-match']), path
engines = [path for path in files if path.name in ('mshogi', 'mshogi.exe')]
assert len(engines) == 1, f'expected one packaged engine, got {engines}'
hosts = [path for path in files if path.name in ('mshogi-desktop', 'mshogi-desktop.exe')]
assert len(hosts) == 1, f'expected one packaged desktop host, got {hosts}'
host_bytes = hosts[0].read_bytes()
for marker in (b'MSHOGI_DESKTOP_FIXTURE', b'MSHOGI_VERIFICATION_ENGINE', b'Native Cocoa Quit (verification)',
               b'synthetic_snapshot', b'synthetic_command', b'desktop_verification_mode',
               b'mshogi.synthetic.strider16.v1', b'mshogi-verification-window-size',
               b'Verification window size', b'MSHOGI_R6_REAL_ENGINE', b'MSHOGI_R6_DELAY_MS', b'xiangqi-capacity', b'xiangqi-warning', b'xiangqi-control-capacity', b'shogi-control-capacity', b'tenjiku-adams-standard', b'tenjiku-muller-standard'):
    assert marker not in host_bytes, f'verification marker entered a normal host: {marker!r}'
promoted = '0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49'
f1 = 'b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc'
model_paths = {}
for identity in (promoted, f1):
    matches = [path for path in files if path.name == identity + '.nnue']
    assert len(matches) == 1 and hashlib.sha256(matches[0].read_bytes()).hexdigest() == identity, matches
    model_paths[identity] = matches[0]
assert model_paths[promoted].parent == model_paths[f1].parent
# The desktop passes this extracted resource directory to the bundled sidecar.
model_env = dict(os.environ, MSHOGI_MODEL_DIR=str(model_paths[f1].parent.resolve()))
engine = engines[0].resolve()
version = subprocess.run([str(engine), '--version'], check=True, capture_output=True, text=True, timeout=10)
child = subprocess.Popen([str(engine), 'uci'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
lines = queue.Queue()
def read_stdout():
    for line in child.stdout:
        lines.put(line.rstrip())
    lines.put(None)
threading.Thread(target=read_stdout, daemon=True).start()
observations = []
# Independent complete legal set for the standard Chess starting position.
initial_chess_actions = {f'{file}2{file}{rank}' for file in 'abcdefgh' for rank in '34'} | {'b1a3', 'b1c3', 'g1f3', 'g1h3'}
try:
    child.stdin.write('uci\nisready\nposition startpos\ngo depth 1 nodes 1000\n')
    child.stdin.flush()
    deadline = time.monotonic() + 15
    while True:
        remaining = deadline - time.monotonic()
        assert remaining > 0, 'packaged engine response timeout'
        line = lines.get(timeout=remaining)
        assert line is not None, 'packaged engine exited before a move'
        observations.append(line)
        if line.startswith('bestmove '):
            assert line.split()[1] in initial_chess_actions, line
            break
    assert 'uciok' in observations and 'readyok' in observations
    assert any(line.startswith('id name mShogi ') and line.endswith(promoted) for line in observations)
    assert f'option name ChessEvaluator type string default {promoted}' in observations
    assert f'info string ChessEvaluator {promoted}' in observations
    child.stdin.write('quit\n')
    child.stdin.flush()
    assert child.wait(timeout=10) == 0
finally:
    if child.poll() is None:
        child.kill()
        child.wait(timeout=5)
# Exercise the same lossless interface used by the desktop, independently of
# UCI's compatibility mapping. This verifier is external to normal packages.
context = {
    'purpose': {'kind': 'engine_turn'}, 'request_id': 1, 'session_version': 1,
    'game': {
        'envelope_version': 2, 'game_kind': 'chess',
        'payload': {
            'schema_version': 1, 'rules_profile': 'mshogi.chess.match.v1',
            'initial_fen': 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1',
            'history_origin': 'standard_start', 'claim_policy': 'explicit_only',
            'events': [],
        },
    },
    'chess_model': promoted,
    'limits': {'depth': 1, 'nodes': 1000},
}
request = {'protocol': 7, 'context': context}
def query(request, game_kind="chess"):
    # Bytes avoid platform text-mode newline conversion in the request digest.
    encoded = json.dumps(request).encode('utf-8')
    process = subprocess.run([str(engine), 'internal-search'],
        input=encoded + b'\n', check=True, capture_output=True, timeout=15, env=model_env)
    reply = json.loads(process.stdout)
    assert reply['protocol'] == request['protocol']
    assert reply['request_digest'] == list(hashlib.sha256(encoded).digest())
    assert reply['endpoint'] is None  # These are fixed-work requests.
    assert reply['result']['kind'] == game_kind, reply
    # Keep the report's semantic observations independently replayable.
    return {'protocol': reply['protocol'], 'observation': {
        'schema_version': 1, 'context': request['context'], 'result': reply['result']}}
response = query(request)
observation = response['observation']
assert observation['result']['kind'] == 'chess', observation
result = observation['result']['result']
assert result['kind'] == 'move', result
# The package contract is a legal complete result within the requested bounds.
# Search ordering, exact node counts, scores and the selected legal move can
# change when the search is improved; correctness suites test that layer.
def check_chess_choice(value):
    assert value['kind'] == 'move', value
    assert value['action'] in initial_chess_actions, value
    telemetry = value['telemetry']
    assert telemetry['completed_depth'] == 1, value
    assert 0 < telemetry['nodes'] <= context['limits']['nodes'], value
    assert isinstance(telemetry['score'], int), value
    assert telemetry['principal_variation'][0] == {'kind': 'move', 'action': value['action']}, value
    assert telemetry['status'] == 'complete', value
check_chess_choice(result)
assert result['telemetry']['chess_model'] == promoted
alternatives = []
for model in (f1, None):
    alternate = copy.deepcopy(request)
    alternate['context']['chess_model'] = model
    observed = query(alternate)
    value = observed['observation']['result']['result']
    check_chess_choice(value)
    assert value['telemetry'].get('chess_model') == model
    alternatives.append(observed)
# A purpose-specific query exercises read-only move analysis as well.
target = {'selection_id': 1, 'event_index': 0, 'board_ply': 0, 'session_version': 1,
          'label': 'Package verification: standard start',
          'turn': {'game_kind': 'chess', 'side': 'white'}}
analysis_request = copy.deepcopy(request)
analysis_request['context'].update(request_id=2,
    purpose={'kind': 'move_analysis', 'target': target})
analysis_response = query(analysis_request)
check_chess_choice(analysis_response['observation']['result']['result'])
# Each selected Tenjiku profile is exercised through its real bundled engine.
# Inputs are generated independent diagram documents, external to the
# normal package; this is process/transport evidence, not host GUI evidence.
tenjiku_responses = []
for index, profile in enumerate(('adams', 'muller')):
    source = Path(__file__).with_name('fixtures') / f'tenjiku-{profile}-royal-engine.mshogi'
    document = json.loads(source.read_text(encoding='utf-8'))
    record = {'envelope_version': 2, 'game_kind': 'tenjiku', 'payload': document['payload']['record']}
    turn = record['payload']['root']['side']
    assert turn == 'sente' and record['payload']['events'] == []
    ctx = {'purpose': {'kind': 'engine_turn'}, 'request_id': 100 + index * 2,
        'session_version': 1,
        'game': record, 'limits': {'depth': 1, 'nodes': 1024}}
    move_request = {'protocol': request['protocol'], 'context': ctx}
    move = query(move_request, 'tenjiku')
    result = move['observation']['result']['result']; telemetry = result['telemetry']
    assert result['kind'] == 'choice' and telemetry['completed_depth'] == 1
    assert telemetry['score'] == 999999 and 0 < telemetry['nodes'] <= 1024
    assert telemetry['perspective'] == 'sente' and telemetry['principal_variation'][0] == result['choice']
    assert telemetry['evaluator_id'] == 'mshogi.tenjiku.material-placement.v1' and telemetry['search_id'] == 'mshogi.tenjiku.shared-core.v1'
    analysis = copy.deepcopy(move_request)
    analysis['context'].update(request_id=101+index*2,
        purpose={'kind':'move_analysis','target':{'selection_id':1,'event_index':0,'board_ply':0,'session_version':1,
            'label':'Packaged Tenjiku independent royal diagram','turn':{'game_kind':'tenjiku','side':turn}}})
    analyzed = query(analysis, 'tenjiku')
    assert analyzed['observation']['result']['result']['choice'] == result['choice']
    tenjiku_responses.append({'profile':record['payload']['root']['profile'],'source_fixture':str(source),
        'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'engine_turn':move,'analysis':analyzed})
report = {
    'package_root': str(args.package_root),
    'engine': str(engine.relative_to(args.package_root.resolve())),
    'sha256': hashlib.sha256(engine.read_bytes()).hexdigest(),
    'host_sha256': hashlib.sha256(hosts[0].read_bytes()).hexdigest(),
    'version': version.stdout.strip(),
    'uci_observations': observations,
    'internal_response': response,
    'analysis_response': analysis_response,
    'chess_alternatives': alternatives,
    'tenjiku_responses': tenjiku_responses,
    'files': [str(path.relative_to(args.package_root)) for path in files],
    'scope': 'Package inventory and actual UCI, engine-turn and move-analysis queries. Both Tenjiku whole profiles additionally execute real diagram engine-turn and read-only analysis queries. Host acceptance and installed UI interaction are separate evidence.',
}
# Replay the real returned actions/PVs through the public rules owner. This
# external development verifier is not a packaged executable or Python rules
# model; score alone cannot distinguish royal capture from a tied bare-royal win.
with tempfile.TemporaryDirectory(prefix='mshogi-package-replay-') as directory:
    source_report = Path(directory) / 'observations.json'
    source_report.write_text(json.dumps(report), encoding='utf-8')
    replay = subprocess.run(['cargo', 'run', '--release', '--locked', '-q',
        '-p', 'mshogi-desktop-session', '--example', 'write_tenjiku_gui_fixtures', '--',
        '--verify-package-report', str(source_report)],
        cwd=Path(__file__).resolve().parents[2], check=True, capture_output=True,
        text=True, timeout=300)
    report['tenjiku_replay'] = json.loads(replay.stdout)
args.report.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
