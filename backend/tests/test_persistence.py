import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fastapi.testclient import TestClient
from reality_engine import api, db as DB

# Reset database for clean test environment
DB.Base.metadata.drop_all(bind=DB.engine)
DB.Base.metadata.create_all(bind=DB.engine)
api.WORLDS.clear()

C = TestClient(api.app); fails = 0

def check(n, c):
    global fails; fails += (not c); print('ok  ' if c else 'FAIL', n)

# 1. User Registration
r = C.post('/api/v1/auth/register', json={'username': 'mayor_alice', 'password': 'supersecretpassword123'})
check('user registration successful (201)', r.status_code == 201 and 'token' in r.json())
token = r.json()['token']
check('duplicate user rejected (400)', C.post('/api/v1/auth/register', json={'username': 'mayor_alice', 'password': 'password123'}).status_code == 400)

r_bob = C.post('/api/v1/auth/register', json={'username': 'mayor_bob', 'password': 'bobsecretpassword123'})
bob_headers = {'Authorization': f"Bearer {r_bob.json()['token']}"}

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

# 4b. Authorization & Ownership Enforcement on Private World
check('unauthenticated private world state rejected (401)', C.get(f'/api/v1/worlds/{wid}/state').status_code == 401)
check('unauthenticated simulate rejected (401)', C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 1}).status_code == 401)
check('non-owner cannot read private world state (403)', C.get(f'/api/v1/worlds/{wid}/state', headers=bob_headers).status_code == 403)
check('non-owner cannot mutate private world (403)', C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 1}, headers=bob_headers).status_code == 403)
check('non-owner cannot issue commands on private world (403)', C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'SET_TAX', 'v': 0.1}, headers=bob_headers).status_code == 403)
check('non-owner cannot clone private world (403)', C.post(f'/api/v1/worlds/{wid}/clone', headers=bob_headers).status_code == 403)
check('non-owner cannot share private world (403)', C.post(f'/api/v1/worlds/{wid}/share', headers=bob_headers).status_code == 403)
check('private world hidden from non-owner listing', all(item['id'] != wid for item in C.get('/api/v1/worlds', headers=bob_headers).json()['items']))

# 5. Execute commands and verify persistence
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 15}, headers=headers)
c1 = C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'SET_TAX', 'v': 0.28}, headers=headers)
check('command 1 SET_TAX applied', c1.status_code == 200)
c2 = C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'BUILD', 'k': 2, 't': 'P'}, headers=headers)
check('command 2 BUILD applied', c2.status_code == 200)
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 30}, headers=headers)

# Verify commands are in DB command_log
session = DB.SessionLocal()
db_cmds = session.query(DB.CommandRecord).filter_by(world_id=wid).all()
session.close()
check('database command_log contains 2 records', len(db_cmds) == 2)

# 6. Reconstitute from Database Command Log
reconst = C.get(f'/api/v1/worlds/{wid}/reconstitute', headers=headers).json()
check('reconstitute from DB command log is bit-identical', reconst['database_verified'] and reconst['commands_replayed'] == 2)

# 7. Snapshots & Rollback Command Log Pruning
s_res = C.post(f'/api/v1/worlds/{wid}/snapshots', json={'name': 'Pre-expansion checkpoint'}, headers=headers).json()
sid = s_res['snapshot_id']
check('snapshot created (201)', s_res.get('status') == 'ok')
snaps_list = C.get(f'/api/v1/worlds/{wid}/snapshots', headers=headers).json()
check('list snapshots contains created checkpoint', len(snaps_list['snapshots']) >= 1)

# Advance world and log commands AFTER the snapshot (both same day and later day)
sig_before_restore = C.get(f'/api/v1/worlds/{wid}/state', headers=headers).json()['sig']
C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'SET_TAX', 'v': 0.35}, headers=headers)
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 50}, headers=headers)
C.post(f'/api/v1/worlds/{wid}/commands', json={'type': 'SET_SVC', 'v': 10}, headers=headers)
sig_after_sim = C.get(f'/api/v1/worlds/{wid}/state', headers=headers).json()['sig']
check('simulation advanced state', sig_before_restore != sig_after_sim)

# Restore snapshot: must prune newer CommandRecord rows so reconstitute matches
restored = C.post(f'/api/v1/worlds/{wid}/snapshots/{sid}/restore', headers=headers).json()
check('restored snapshot matches pre-expansion signature', restored['sig'] == sig_before_restore)
session = DB.SessionLocal()
db_cmds_after_restore = session.query(DB.CommandRecord).filter_by(world_id=wid).all()
session.close()
check('snapshot restore pruned post-snapshot command_log rows', len(db_cmds_after_restore) == 2)
reconst_after_restore = C.get(f'/api/v1/worlds/{wid}/reconstitute', headers=headers).json()
check('reconstitute succeeds after snapshot restore', reconst_after_restore['database_verified'] and reconst_after_restore['commands_replayed'] == 2)

# 8. Sharing & Cloning
share_res = C.post(f'/api/v1/worlds/{wid}/share', headers=headers).json()
check('share world sets is_public', share_res['is_public'] is True)
check('shared public world readable anonymously', C.get(f'/api/v1/worlds/{wid}/state').status_code == 200)
check('non-owner still blocked from mutating shared world (403)', C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 1}, headers=bob_headers).status_code == 403)

clone_res = C.post(f'/api/v1/worlds/{wid}/clone', json={'name': 'Metropolis Fork'}, headers=bob_headers).json()
clone_id = clone_res['id']
check('cloned world created by other user with identical signature', clone_res['sig'] == restored['sig'] and clone_id != wid)
check('cloned world reconstitutes cleanly', C.get(f'/api/v1/worlds/{clone_id}/reconstitute', headers=bob_headers).json()['database_verified'])

# 9. Process Kill / Restart Simulation
# We simulate a complete server restart by wiping api.WORLDS in-memory dictionary.
# Both DB-backed world checkpoints and DB-backed auth sessions must survive.
pre_wipe_sig = C.get(f'/api/v1/worlds/{wid}/state', headers=headers).json()['sig']
api.WORLDS.clear()
check('in-memory cache cleared', wid not in api.WORLDS)
check('DB-backed session survives server cache wipe', C.get('/api/v1/auth/me', headers=headers).status_code == 200)
check('DB-backed world listing works after cache wipe', any(item['id'] == wid for item in C.get('/api/v1/worlds', headers=headers).json()['items']))

post_reload_state = C.get(f'/api/v1/worlds/{wid}/state', headers=headers).json()
check('state reconstituted from DB after restart', post_reload_state['sig'] == pre_wipe_sig)

# Replay on reloaded world verifies
replay_check = C.post(f'/api/v1/worlds/{wid}/replay', headers=headers).json()
check('replay verification succeeds on DB-reloaded world', replay_check['verified'])

# 10. Logout invalidates DB session
check('logout succeeds', C.post('/api/v1/auth/logout', headers=headers).status_code == 200)
check('logged-out token rejected (401)', C.get('/api/v1/auth/me', headers=headers).status_code == 401)

sys.exit(fails)
