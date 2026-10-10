"""Python port of the Reality Engine simulation. Reference implementation: reality-engine.html.
Must stay bit-identical to the JS engine (see tests/golden.json). Fictional units; no real-world accuracy claimed."""
import math
GW, GH = 20, 12
N = GW * GH
UP = 60
NU = .07  # natural unemployment (see docs/SIMULATION.md)
B = {'R': ('Housing', 8000, 2), 'C': ('Commercial', 12000, 3), 'I': ('Industry', 15000, 4), 'E': ('Power plant', 25000, 8),
     'P': ('Park', 4000, 1), 'T': ('Transit hub', 20000, 6), 'S': ('School', 15000, 5)}
M = 0xFFFFFFFF
clamp = lambda v, a, b: min(b, max(a, v))
ATT0 = .35 * clamp(1 - 3 * NU, 0, 1) + .25 + .2 + .2 * .8


def imul(a, b): return ((a & M) * (b & M)) & M


def h01(a, b):
    x = ((a & M) ^ imul(b, 0x9e3779b1)) & M
    x = imul(x ^ (x >> 15), 0x85ebca6b)
    x = imul(x ^ (x >> 13), 0xc2b2ae35)
    return ((x ^ (x >> 16)) & M) / 4294967296


def rnd(w):
    w['rs'] = (w['rs'] + 0x6D2B79F5) & M
    t = w['rs']
    t = imul(t ^ (t >> 15), t | 1)
    t ^= (t + imul(t ^ (t >> 7), t | 61)) & M
    return ((t ^ (t >> 14)) & M) / 4294967296


def counts(w):
    c = dict.fromkeys('RCIEPTS', 0)
    for t in w['grid']:
        if t: c[t] += 1
    return c


def jobs_of(c): return c['C'] * 180 + c['I'] * 260 + c['E'] * 40 + c['S'] * 50 + c['T'] * 30


def ev(w, t):
    w['ev'].append({'d': w['day'], 't': t})
    if len(w['ev']) > 80: w['ev'].pop(0)


def weather(w):
    d = w['day']
    t = 15 + 15 * math.sin(2 * math.pi * d / 365) + (h01(w['seed'], d + 7919) - .5) * 10
    r = h01(w['seed'], d)
    k = 'heatwave' if t > 30 else 'snow' if t < 2 else 'storm' if r < .1 else 'rain' if r < .3 else 'cloudy' if r < .55 else 'sunny'
    return k, t


def new_world(name, seed, wid='w'):
    w = dict(id=wid, name=name, seed=seed, rs=seed & M, day=-1, pop=2200, wage=60, price=1, tax=.23, svc=6, treasury=150000,
             grid=[''] * N, hist=[], ev=[], cmds=[], fl={}, m={}, infl=.012, ssi=70, poll=35)
    for t, n in [('R', 6), ('C', 3), ('I', 2), ('E', 1), ('P', 1), ('S', 1)]:
        for _ in range(n):
            while True:
                k = (3 + math.floor(rnd(w) * (GH - 6))) * GW + 5 + math.floor(rnd(w) * (GW - 10))
                if not w['grid'][k]: break
            w['grid'][k] = t
    c = counts(w)
    w['pop'] = math.floor(jobs_of(c) / (1 - NU) / .5 + .5)
    w['wage'] = 60 * (1 - .8 * NU) * (1 + .02 * c['S'])
    w['infl'] = 0
    step(w)
    ev(w, f'World created from seed {seed}')
    return w


def step(w):
    w['day'] += 1
    c = counts(w); wk, wt = weather(w); pop = w['pop']
    heat = 1.25 if wk == 'heatwave' else 1.2 if wk == 'snow' else 1
    tf = {'rain': 1.1, 'storm': 1.25, 'snow': 1.3}.get(wk, 1)
    dis = w.get('disaster')
    if dis and dis.get('days', 0) > 0:
        dis['days'] -= 1; dt = dis.get('type')
        if dt == 'HEATWAVE': heat *= 1.6
        elif dt == 'GRIDLOCK': tf *= 1.5
        if dis['days'] == 0: ev(w, f"Emergency subsided: {dt}")
    housing = c['R'] * 500; jobs = jobs_of(c); labor = pop * .5
    e_dem = (pop * .002 + c['I'] * 1.2 + c['C'] * .6) * heat
    e_r = min(1, c['E'] * 12 / e_dem) if e_dem else 1
    emp = min(labor, jobs * (.6 + .4 * e_r)); un = 1 - emp / labor; tight = clamp(jobs / labor, .5, 1.5)
    w['wage'] += (60 * w['price'] * clamp(1 + .8 * (tight - 1), .6, 1.6) * (1 + .02 * c['S']) - w['wage']) * .05
    wages = emp * w['wage']; spend = wages * (1 - w['tax']) * .88; local = min(spend, c['C'] * 22000)
    svc_q = clamp(w['svc'] / 6, 0, 1.4) * (1 if w['treasury'] >= 0 else .5)
    g = pop * w['svc']; x = c['I'] * 6000 * (.6 + .4 * e_r) * w['price']; gdp = local + g + x
    upkeep = sum(B[t][2] * c[t] * UP for t in c)
    rev = w['tax'] * wages + .05 * local; net = rev - g - upkeep; w['treasury'] += net
    tr = emp * .7 * tf / (1400 + c['T'] * 700)
    w['poll'] += (clamp(c['I'] * 9 + c['E'] * 14 + tr * 12 - c['P'] * 6, 0, 100) - w['poll']) * .05
    real = w['wage'] * (1 - w['tax']) / w['price']; aff = min(1, real / 45); hs = min(1, housing / pop); em_s = clamp(1 - un * 3, 0, 1)
    sc = .22 * em_s + .2 * aff + .14 * hs + .14 * (1 - w['poll'] / 100) + .1 * clamp(1.4 - tr, 0, 1) + .12 * min(1, svc_q) + .08 * min(1, c['P'] / 4)
    w['ssi'] += (sc * 100 - w['ssi']) * .1
    dp = .0008 * (tight - 1 + NU) + .002 * (1 - e_r); w['price'] *= 1 + dp
    w['infl'] += ((1 + dp) ** 365 - 1 - w['infl']) * .05
    att = .35 * em_s + .25 * aff + .2 * hs + .2 * w['ssi'] / 100
    births = pop * .012 / 365; deaths = pop * (.009 + .006 * (1 - min(1, svc_q)) + .004 * w['poll'] / 100) / 365
    mig = pop * .004 * (att - ATT0) / .38 * (1 + (rnd(w) - .5) * .2)
    if mig > 0: mig = min(mig, max(0, housing - pop))
    w['pop'] = max(100, pop + births - deaths + mig)
    fl = w['fl']
    def f(k, on, msg):
        if on and not fl.get(k): fl[k] = 1; ev(w, msg)
        elif not on: fl[k] = 0
    f('un', un > .1, f'Unemployment above 10% ({un * 100:.1f}%)')
    f('en', e_r < 1, f'Energy shortage: supply covers {e_r * 100:.0f}% of demand, output reduced')
    f('tre', w['treasury'] < 0, 'Treasury negative: service quality halved')
    f('hs', pop >= housing * .98, 'Housing full: immigration blocked, build housing')
    f('tf', tr > 1, 'Gridlock: commuters exceed road capacity')
    f('wx', wk in ('storm', 'heatwave'), 'Weather: ' + wk)
    cohorts = dict(
        tech=round(clamp(0.35 * (1.2 - min(1.2, tr)) + 0.35 * min(1.0, w['ssi'] / 80) + 0.30 * min(1.0, w['svc'] / 6), 0.05, 1.0) * 100),
        worker=round(clamp(0.40 * (1.0 - un * 2.5) + 0.35 * min(1.0, w['wage'] / 60) + 0.25 * min(1.0, housing / max(1, pop)), 0.05, 1.0) * 100),
        business=round(clamp(0.40 * min(1.0, gdp / 80000) + 0.35 * (1.0 - w['tax'] * 1.5) + 0.25 * (1.0 - min(1.0, abs(w['infl']) * 10)), 0.05, 1.0) * 100),
        retiree=round(clamp(0.40 * min(1.0, w['svc'] / 6) + 0.35 * (1.0 - w['poll'] / 100) + 0.25 * (1.0 - min(1.0, abs(w['infl']) * 10)), 0.05, 1.0) * 100)
    )
    w['m'] = dict(pop=w['pop'], gdp=gdp, un=un, infl=w['infl'], ssi=w['ssi'], tre=w['treasury'], net=net, poll=w['poll'], tr=tr, eR=e_r,
                  jobs=jobs, labor=labor, wk=wk, t=wt, emp=emp, wage=w['wage'], rev=rev, exp=g + upkeep, housing=housing, cohorts=cohorts)
    if w['day'] % 5 == 0:
        w['hist'].append(dict(d=w['day'], gdp=gdp, pop=w['pop'], un=un, ssi=w['ssi'], tre=w['treasury'], poll=w['poll']))
        if len(w['hist']) > 800: w['hist'].pop(0)


def _num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)


def cmd(w, c, log=True):
    """Validate and apply a command. Returns '' on success, else an error message (never raises on bad input)."""
    if not isinstance(c, dict): return 'Invalid command.'
    ty, v, k, t = c.get('type'), c.get('v'), c.get('k'), c.get('t')
    if ty == 'SET_TAX' and _num(v) and 0 <= v <= .6:
        msg = f"Income tax {round(w['tax'] * 100)}% → {round(v * 100)}%"; w['tax'] = v
    elif ty == 'SET_SVC' and _num(v) and 2 <= v <= 12:
        msg = f"Services {w['svc']} → {v} per person/day"; w['svc'] = v
    elif ty == 'DISASTER' and k in ('HEATWAVE', 'GRIDLOCK') and isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 120:
        w['disaster'] = {'type': k, 'days': v}; msg = f"EMERGENCY: {k} crisis declared for {v} days!"
    elif ty == 'BUILD' and isinstance(k, int) and not isinstance(k, bool) and 0 <= k < N:
        if t == 'X':
            if not w['grid'][k]: return 'Nothing to demolish here.'
            w['grid'][k] = ''; msg = 'Demolished a building'
        elif t in B:
            if w['grid'][k]: return 'That lot is occupied.'
            if w['treasury'] < B[t][1]: return f'Not enough treasury: need ${B[t][1]}'
            w['treasury'] -= B[t][1]; w['grid'][k] = t; msg = f'Built {B[t][0]} (−${B[t][1]})'
        else: return 'Unknown building type.'
    else: return 'Invalid command.'
    ev(w, msg)
    if log: w['cmds'].append({'d': w['day'], **c})
    return ''


def sig(w): return f"{w['day']}|{w['pop']:.4f}|{w['treasury']:.2f}|{w['price']:.8f}"


def replay(w):
    r = new_world(w['name'], w['seed']); i = 0; cs = w['cmds']
    def apply():
        nonlocal i
        while i < len(cs) and cs[i]['d'] <= r['day']:
            c = {k: v for k, v in cs[i].items() if k != 'd'}; i += 1; cmd(r, c, False)
    apply()
    while r['day'] < w['day']: step(r); apply()
    return sig(r) == sig(w)
