import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fastapi.testclient import TestClient
from reality_engine import api, db as DB

# Reset database for clean test environment
DB.Base.metadata.drop_all(bind=DB.engine)
DB.Base.metadata.create_all(bind=DB.engine)
api.WORLDS.clear()
api.SESSIONS.clear()

C = TestClient(api.app); fails = 0

def check(n, c):
    global fails; fails += (not c); print('ok  ' if c else 'FAIL', n)

# 1. User Registration
r = C.post('/api/v1/auth/register', json={'username': 'mayor_alice', 'password': 'supersecretpassword123'})
check('user registration successful (201)', r.status_code == 201 and 'token' in r.json())
token = r.json()['token']
check('duplicate user rejected (400)', C.post('/api/v1/auth/register', json={'username': 'mayor_alice', 'password': 'password123'}).status_code == 400)

# 2. User Login
login_res = C.post('/api/v1/auth/login', json={'username': 'mayor_alice', 'password': 'supersecretpassword123'})
check('valid login returns token', login_res.status_code == 200 and 'token' in login_res.json())
check('invalid password rejected (401)', C.post('/api/v1/auth/login', json={'username': 'mayor_alice', 'password': 'wrongpassword'}).status_code == 401)

# 3. Auth Me
headers = {'Authorization': f'Bearer {token}'}
me_res = C.get('/api/v1/auth/me', headers=headers)
check('auth me returns profile', me_res.status_code == 200 and me_res.json()['username'] == 'mayor_alice')
check('unauthenticated me rejected (401)', C.get('/api/v1/auth/me').status_code == 401)

# 4. Create World under User
w_res = C.post('/api/v1/worlds', json={'name': 'Persistent Metropolis', 'seed': 101}, headers=headers).json()
wid = w_res['id']
check('world created with ID', bool(wid))

# 5. Execute commands and verify persistence
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 15})
c1 = C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'SET_TAX', 'v': 0.28})
check('command 1 SET_TAX applied', c1.status_code == 200)
c2 = C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'BUILD', 'k': 2, 't': 'P'})
check('command 2 BUILD applied', c2.status_code == 200)
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 30})

# Verify commands are in DB command_log
session = DB.SessionLocal()
db_cmds = session.query(DB.CommandRecord).filter_by(world_id=wid).all()
session.close()
check('database command_log contains 2 records', len(db_cmds) == 2)

# 6. Reconstitute from Database Command Log
reconst = C.get(f'/api/v1/worlds/{wid}/reconstitute').json()
check('reconstitute from DB command log is bit-identical', reconst['database_verified'] and reconst['commands_replayed'] == 2)

# 7. Snapshots
s_res = C.post(f'/api/v1/worlds/{wid}/snapshots', json={'name': 'Pre-expansion checkpoint'}).json()
sid = s_res['snapshot_id']
check('snapshot created (201)', s_res.get('status') == 'ok')
snaps_list = C.get(f'/api/v1/worlds/{wid}/snapshots').json()
check('list snapshots contains created checkpoint', len(snaps_list['snapshots']) >= 1)

# Advance world further
sig_before_restore = C.get(f'/api/v1/worlds/{wid}/state').json()['sig']
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 50})
sig_after_sim = C.get(f'/api/v1/worlds/{wid}/state').json()['sig']
check('simulation advanced state', sig_before_restore != sig_after_sim)

# Restore snapshot
restored = C.post(f'/api/v1/worlds/{wid}/snapshots/{sid}/restore').json()
check('restored snapshot matches pre-expansion signature', restored['sig'] == sig_before_restore)

# 8. Sharing & Cloning
share_res = C.post(f'/api/v1/worlds/{wid}/share').json()
check('share world sets is_public', share_res['is_public'] is True)

clone_res = C.post(f'/api/v1/worlds/{wid}/clone', json={'name': 'Metropolis Fork'}).json()
clone_id = clone_res['id']
check('cloned world created with identical signature', clone_res['sig'] == restored['sig'] and clone_id != wid)

# 9. Process Kill / Restart Simulation
# We simulate a complete server restart by wiping api.WORLDS in-memory dictionary.
# The API must automatically reload state from SQLite/PostgreSQL checkpoint.
pre_wipe_sig = C.get(f'/api/v1/worlds/{wid}/state').json()['sig']
api.WORLDS.clear()
check('in-memory cache cleared', wid not in api.WORLDS)

post_reload_state = C.get(f'/api/v1/worlds/{wid}/state').json()
check('state reconstituted from DB after restart', post_reload_state['sig'] == pre_wipe_sig)

# Replay on reloaded world verifies
replay_check = C.post(f'/api/v1/worlds/{wid}/replay').json()
check('replay verification succeeds on DB-reloaded world', replay_check['verified'])

sys.exit(fails)
