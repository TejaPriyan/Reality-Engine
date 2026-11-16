import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fastapi.testclient import TestClient
from reality_engine import api, db as DB

DB.Base.metadata.drop_all(bind=DB.engine)
DB.Base.metadata.create_all(bind=DB.engine)
api.WORLDS.clear()

C = TestClient(api.app); fails = 0

def check(n, c):
    global fails; fails += (not c); print('ok  ' if c else 'FAIL', n)

reg1 = C.post('/api/v1/auth/register', json={'username': 'advisor_owner', 'password': 'ownerpassword123'})
H = {'Authorization': f"Bearer {reg1.json()['token']}"}
reg2 = C.post('/api/v1/auth/register', json={'username': 'advisor_other', 'password': 'otherpassword123'})
H2 = {'Authorization': f"Bearer {reg2.json()['token']}"}

# 1. World creation and demographic cohorts
w_res = C.post('/api/v1/worlds', json={'name': 'Advisor Test City', 'seed': 888}, headers=H).json()
wid = w_res['id']
cohorts = w_res['metrics']['cohorts']
check('cohorts present in world state', set(cohorts.keys()) == {'tech', 'worker', 'business', 'retiree'})
check('cohort values are within 0-100', all(0 <= v <= 100 for v in cohorts.values()))

# Auth enforcement on AI & disaster routes
check('unauthenticated ai-advisor rejected (401)', C.post(f'/api/v1/worlds/{wid}/ai-advisor', json={'goal': 'Maximize GDP'}).status_code == 401)
check('non-owner ai-advisor rejected (403)', C.post(f'/api/v1/worlds/{wid}/ai-advisor', json={'goal': 'Maximize GDP'}, headers=H2).status_code == 403)
check('non-owner disaster rejected (403)', C.post(f'/api/v1/worlds/{wid}/disaster', json={'type': 'HEATWAVE', 'days': 10}, headers=H2).status_code == 403)

# 2. AI Advisor Endpoint
adv = C.post(f'/api/v1/worlds/{wid}/ai-advisor', json={'goal': 'Maximize GDP'}, headers=H).json()
check('ai-advisor returns headline', bool(adv.get('headline')))
check('ai-advisor analysis contains FACT', any(item.get('tag') == 'FACT' for item in adv.get('analysis', [])))
check('ai-advisor analysis contains INFERENCE', any(item.get('tag') == 'INFERENCE' for item in adv.get('analysis', [])))
check('ai-advisor analysis contains SUGGESTION', any(item.get('tag') == 'SUGGESTION' for item in adv.get('analysis', [])))
check('ai-advisor returns citizen voices', len(adv.get('voices', [])) == 4)
check('ai-advisor proposes actionable plan', len(adv.get('proposed_plan', {}).get('commands', [])) >= 1)

# 3. Apply AI Plan
apply_res = C.post(f'/api/v1/worlds/{wid}/ai-apply', headers=H).json()
check('ai-apply executes plan commands', apply_res.get('status') == 'plan_applied')
check('world state updated after ai-apply', apply_res.get('world', {}).get('sig') != w_res['sig'])

# Verify replay succeeds with AI applied commands
rp = C.post(f'/api/v1/worlds/{wid}/replay', headers=H).json()
check('replay verification holds for AI plan commands', rp['verified'])

# 4. Disaster / Crisis Engine
dis_res = C.post(f'/api/v1/worlds/{wid}/disaster', json={'type': 'HEATWAVE', 'days': 10}, headers=H)
check('disaster declared successfully (200)', dis_res.status_code == 200 and dis_res.json()['status'] == 'crisis_declared')
check('disaster active in telemetry', dis_res.json()['disaster']['type'] == 'HEATWAVE' and dis_res.json()['disaster']['days'] == 10)

# Simulate during crisis: energy demand should surge
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 5}, headers=H)
state_mid_crisis = C.get(f'/api/v1/worlds/{wid}/state', headers=H).json()
check('crisis days decremented', 0 < state_mid_crisis.get('events')[-1]['d'])

# Advance past crisis
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 10}, headers=H)
state_post_crisis = C.get(f'/api/v1/worlds/{wid}/state', headers=H).json()
events = C.get(f'/api/v1/worlds/{wid}/events', headers=H).json()['events']
check('crisis subsided event recorded', any('subsided' in e['t'] for e in events))

# Replay verifies through crisis and simulation
rp_dis = C.post(f'/api/v1/worlds/{wid}/replay', headers=H).json()
check('replay verification holds through crisis', rp_dis['verified'])

sys.exit(fails)
