import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fastapi.testclient import TestClient
from reality_engine import api, db as DB, engine as E

# Clean DB state for deterministic test runs
DB.Base.metadata.drop_all(bind=DB.engine)
DB.Base.metadata.create_all(bind=DB.engine)
api.WORLDS.clear()

C = TestClient(api.app); fails = 0
G = json.load(open(os.path.join(os.path.dirname(__file__), 'golden.json')))

def check(n, c):
    global fails; fails += (not c); print('ok  ' if c else 'FAIL', n)

check('health', C.get('/api/v1/health').json()['status'] == 'ok')
check('unauthenticated create world rejected (401)', C.post('/api/v1/worlds', json={'name': 'T', 'seed': 42}).status_code == 401)
check('unauthenticated list worlds rejected (401)', C.get('/api/v1/worlds').status_code == 401)

reg = C.post('/api/v1/auth/register', json={'username': 'api_tester', 'password': 'testpassword123'})
H = {'Authorization': f"Bearer {reg.json()['token']}"}

mk = lambda seed=42, name='T': C.post('/api/v1/worlds', json={'name': name, 'seed': seed}, headers=H).json()
sim = lambda wid, d: C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': d}, headers=H)

a = mk(); r = sim(a['id'], 365).json()
check('API world seed 42 day 365 == JS golden signature', r['sig'] == G['runs']['seed42']['sig'])
b = mk(); sim(b['id'], 200); r2 = sim(b['id'], 165).json()
check('chunked simulate (200+165) == single call (365)', r2['sig'] == r['sig'])
check('two worlds, same seed -> same state', mk(42)['sig'] == mk(42)['sig'])
check('different seeds differ', mk(7)['sig'] != mk(42)['sig'])
w = mk(5)['id']; sim(w, 20)
check('valid SET_TAX applied', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'SET_TAX', 'v': .3}, headers=H).json()['policy']['tax'] == .3)
check('tax 90% rejected (422)', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'SET_TAX', 'v': .9}, headers=H).status_code == 422)
check('unknown command type rejected', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'DROP_TABLE'}, headers=H).status_code == 422)
check('extra/unknown fields rejected', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'SET_TAX', 'v': .2, 'evil': '__import__("os")'}, headers=H).status_code == 422)
check('bad building type rejected', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'BUILD', 'k': 3, 't': 'Z'}, headers=H).status_code == 422)
check('out-of-range lot rejected', C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'BUILD', 'k': 999, 't': 'P'}, headers=H).status_code == 422)
ok = C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'BUILD', 'k': 0, 't': 'P'}, headers=H)
check('valid BUILD accepted, occupied lot then rejected', ok.status_code == 200 and C.post(f'/api/v1/worlds/{w}/commands', json={'type': 'BUILD', 'k': 0, 't': 'P'}, headers=H).status_code == 422)
sim(w, 40); rp = C.post(f'/api/v1/worlds/{w}/replay', headers=H).json()
check('replay verifies world with commands', rp['verified'] and rp['commands'] == 2)
check('audit log lists commands', len(C.get(f'/api/v1/worlds/{w}/events', headers=H).json()['commands']) == 2)
check('invalid seed / empty name / long name rejected', all(C.post('/api/v1/worlds', json=j, headers=H).status_code == 422 for j in [{'name': 'x', 'seed': -1}, {'name': '', 'seed': 1}, {'name': 'x' * 41, 'seed': 1}, {'name': 'x', 'seed': 2**32}]))
check('days 0 / 5000 rejected', sim(w, 0).status_code == 422 and sim(w, 5000).status_code == 422)
check('unknown world -> 404', C.get('/api/v1/worlds/nope/state', headers=H).status_code == 404)
n = mk(1, '<script>alert(1)</script>')
check('markup in name stays inert data (JSON)', n['name'] == '<script>alert(1)</script>' and C.get(f"/api/v1/worlds/{n['id']}/state", headers=H).headers['content-type'].startswith('application/json'))
big = mk(3)['id']
for _ in range(10): sim(big, 3650)
check('world age limit enforced', sim(big, 1).status_code == 422)
check('pagination', len(C.get('/api/v1/worlds?limit=2', headers=H).json()['items']) == 2 and C.get('/api/v1/worlds?limit=0', headers=H).status_code == 422)

# Full-state client sync (day + cmds + grid)
local_w = E.new_world('Synced City', 5)
for i in range(90):
    E.step(local_w)
    if i == 20: E.cmd(local_w, {'type': 'SET_TAX', 'v': 0.3})
    if i == 40: E.cmd(local_w, {'type': 'BUILD', 'k': 5, 't': 'C'})
    if i == 60: E.cmd(local_w, {'type': 'SET_SVC', 'v': 9})
synced = C.post('/api/v1/worlds', json={
    'name': local_w['name'], 'seed': local_w['seed'],
    'day': local_w['day'], 'cmds': local_w['cmds'], 'grid': local_w['grid']
}, headers=H)
check('full-state sync matches local deterministic sig', synced.status_code == 201 and synced.json()['sig'] == E.sig(local_w))
check('full-state sync reconstitutes from DB', C.get(f"/api/v1/worlds/{synced.json()['id']}/reconstitute", headers=H).json()['database_verified'])
bad_grid = list(local_w['grid']); bad_grid[0] = 'E' if bad_grid[0] != 'E' else 'P'
check('mismatched client grid rejected (422)', C.post('/api/v1/worlds', json={
    'name': 'Tampered', 'seed': local_w['seed'],
    'day': local_w['day'], 'cmds': local_w['cmds'], 'grid': bad_grid
}, headers=H).status_code == 422)

# CORS header check (allowed origin, no wildcard + credentials)
cors_res = C.options('/api/v1/health', headers={'Origin': 'https://tejapriyan.github.io', 'Access-Control-Request-Method': 'GET'})
check('CORS allows configured origin without wildcard credentials', cors_res.headers.get('access-control-allow-origin') == 'https://tejapriyan.github.io' and cors_res.headers.get('access-control-allow-credentials') != 'true')

api.WORLDS.clear(); api.WORLDS.update({str(i): {} for i in range(api.MAX_WORLDS)})
check('world cap -> 429', C.post('/api/v1/worlds', json={'name': 'x', 'seed': 1}, headers=H).status_code == 429)
api.WORLDS.clear()
sys.exit(fails)
