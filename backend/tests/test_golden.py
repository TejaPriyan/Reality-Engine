"""Cross-language determinism: the Python engine must reproduce the JS engine's golden vectors."""
import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from reality_engine import engine as E
G = json.load(open(os.path.join(os.path.dirname(__file__), 'golden.json')))
F = G['fields']; EXACT = {'day', 'pop', 'wage', 'price', 'treasury', 'poll', 'ssi', 'gdp', 'un', 'net', 'rev'}
def row(w): m = w['m']; return [w['day'], w['pop'], w['wage'], w['price'], w['treasury'], w['poll'], w['ssi'], w['infl'], m['gdp'], m['un'], m['net'], m['rev']]
def compare(name, w, exp):
    bad = []
    for i, (a, b) in enumerate(zip(row(w), exp)):
        ok = a == b if F[i] in EXACT else math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-15)  # infl uses pow(): libm may differ by 1 ulp
        if not ok: bad.append((F[i], a, b))
    return bad
fails = 0
def check(name, cond):
    global fails; fails += (not cond); print('ok  ' if cond else 'FAIL', name)
check('rnd() stream matches JS (seed 42)', (lambda w: [E.rnd(w) for _ in range(8)])({'rs': 42}) == G['rng']['rnd'])
check('h01() weather hash matches JS', [E.h01(42, d) for d in range(10)] == G['rng']['h01'])
for name, run in G['runs'].items():
    if name == 'commands':
        w = E.new_world('c', run['seed']); rows = run['rows']; bad = compare(name, w, rows[0]); errs = {}
        for i in range(120):
            E.step(w)
            if str(i) in run['cmds']: errs[str(i)] = E.cmd(w, dict(run['cmds'][str(i)]))
            bad += [(i + 1, *b) for b in compare(name, w, rows[i + 1])]
        check(f"commands run (3 valid + 1 rejected + 1 invalid) all 121 days identical", not bad and ','.join(w['grid']) == run['grid'] and E.sig(w) == run['sig'])
        check('command error results match JS', {k: bool(v) for k, v in errs.items()} == {k: bool(v) for k, v in run['errs'].items()})
        check('replay verification on command run', E.replay(w))
    else:
        w = E.new_world('g', run['seed']); bad = compare(name, w, run['rows'][0])
        for d in range(365):
            E.step(w); bad += [(d + 1, *b) for b in compare(name, w, run['rows'][d + 1])]
        check(f"{name}: 366 days x 12 fields identical (grid, rng state, signature too)", not bad and ','.join(w['grid']) == run['grid'] and w['rs'] == run['rs'] and E.sig(w) == run['sig'])
        if bad: print('   first mismatches', bad[:3])
sys.exit(fails)
