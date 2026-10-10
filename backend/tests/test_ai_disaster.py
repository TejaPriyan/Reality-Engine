import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fastapi.testclient import TestClient
from reality_engine import api, db as DB
C = TestClient(api.app); fails = 0

def check(n, c):
    global fails; fails += (not c); print('ok  ' if c else 'FAIL', n)

# 1. World creation and demographic cohorts
w_res = C.post('/api/v1/worlds', json={'name': 'Advisor Test City', 'seed': 888}).json()
wid = w_res['id']
cohorts = w_res['metrics']['cohorts']
check('cohorts present in world state', set(cohorts.keys()) == {'tech', 'worker', 'business', 'retiree'})
check('cohort values are within 0-100', all(0 <= v <= 100 for v in cohorts.values()))

# 2. AI Advisor Endpoint
adv = C.post(f'/api/v1/worlds/{wid}/ai-advisor', json={'goal': 'Maximize GDP'}).json()
check('ai-advisor returns headline', bool(adv.get('headline')))
check('ai-advisor analysis contains FACT', any(item.get('tag') == 'FACT' for item in adv.get('analysis', [])))
check('ai-advisor analysis contains INFERENCE', any(item.get('tag') == 'INFERENCE' for item in adv.get('analysis', [])))
check('ai-advisor analysis contains SUGGESTION', any(item.get('tag') == 'SUGGESTION' for item in adv.get('analysis', [])))
check('ai-advisor returns citizen voices', len(adv.get('voices', [])) == 4)
check('ai-advisor proposes actionable plan', len(adv.get('proposed_plan', {}).get('commands', [])) >= 1)

# 3. Apply AI Plan
apply_res = C.post(f'/api/v1/worlds/{wid}/ai-apply').json()
check('ai-apply executes plan commands', apply_res.get('status') == 'plan_applied')
check('world state updated after ai-apply', apply_res.get('world', {}).get('sig') != w_res['sig'])

# Verify replay succeeds with AI applied commands
rp = C.post(f'/api/v1/worlds/{wid}/replay').json()
check('replay verification holds for AI plan commands', rp['verified'])

# 4. Disaster / Crisis Engine
dis_res = C.post(f'/api/v1/worlds/{wid}/disaster', json={'type': 'HEATWAVE', 'days': 10})
check('disaster declared successfully (200)', dis_res.status_code == 200 and dis_res.json()['status'] == 'crisis_declared')
check('disaster active in telemetry', dis_res.json()['disaster']['type'] == 'HEATWAVE' and dis_res.json()['disaster']['days'] == 10)

# Simulate during crisis: energy demand should surge
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 5})
state_mid_crisis = C.get(f'/api/v1/worlds/{wid}/state').json()
check('crisis days decremented', 0 < state_mid_crisis.get('events')[-1]['d'])

# Advance past crisis
C.post(f'/api/v1/worlds/{wid}/simulate', json={'days': 10})
state_post_crisis = C.get(f'/api/v1/worlds/{wid}/state').json()
events = C.get(f'/api/v1/worlds/{wid}/events').json()['events']
check('crisis subsided event recorded', any('subsided' in e['t'] for e in events))

# Replay verifies through crisis and simulation
rp_dis = C.post(f'/api/v1/worlds/{wid}/replay').json()
check('replay verification holds through crisis', rp_dis['verified'])

sys.exit(fails)
