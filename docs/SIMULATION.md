# Reality Engine: Simulation Model

All money values are fictional simulation units. Nothing here claims real-world economic accuracy. One tick = one day, driven by a deterministic clock and a seeded random generator (same seed + same commands = same world).

## Model summary (per day)
- **Jobs** = 180·Commercial + 260·Industry + 40·Power + 50·School + 30·Transit. **Labor** = 0.5·population. **Employed** = min(labor, jobs·(0.6 + 0.4·energy ratio)).
- **Wage** moves 5%/day toward 60·price·(1 + 0.8·(jobs/labor − 1))·(1 + 0.02·schools).
- **Spending** = 88% of after-tax wages; Commercial capacity 22,000/day each, the excess leaks to imports.
- **GDP** = local spending + government services + industry exports.
- **Revenue** = income tax·wages + 5% sales tax on local spending. **Costs** = services (per person per day × population) + building upkeep (60 × per-building rate). Negative treasury halves service quality.
- **Inflation**: price drift = 0.0008·(jobs/labor − 1 + NU) + 0.002·(1 − energy ratio).
- **Population** = births − deaths + migration. Migration = 0.004·pop·(attractiveness − ATT0)/0.38, capped by free housing, with ±10% seeded noise. Attractiveness = 0.35·employment + 0.25·affordability + 0.2·housing + 0.2·satisfaction.
- **Satisfaction Index** (not scientific) = 22% employment, 20% affordability, 14% housing, 14% air, 10% commute, 12% services, 8% parks.

## Calibration pass (default world, seed 42)

### 1. What caused the deficit
The old default world was balanced on day 1 (net −$0.2k/day) but drifted into a structural deficit (treasury −$733k on day 200, −$1.99M on day 365). The trace over days 1/30/60/90/120/200/365 shows why:

| Day | Pop | Jobs | Unemp. | Wage | Income tax | Sales tax | Services | Upkeep | Net/day | Treasury |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2,215 | 1,150 | 0.0% | 60.3 | 13.3k | 2.3k | 13.2k | 2.6k | −0.2k | 150k |
| 30 | 2,443 | 1,150 | 5.6% | 60.2 | 13.8k | 2.4k | 14.6k | 2.6k | −0.9k | 143k |
| 60 | 2,642 | 1,150 | 12.7% | 56.9 | 13.1k | 2.3k | 15.8k | 2.6k | −3.0k | 83k |
| 90 | 2,788 | 1,150 | 18.0% | 54.0 | 12.3k | 2.2k | 16.7k | 2.6k | −4.8k | −35k |
| 120 | 2,878 | 1,150 | 21.1% | 52.0 | 11.8k | 2.1k | 17.3k | 2.6k | −6.0k | −197k |
| 200 | 3,000 | 1,150 | 23.3% | 49.0 | 11.3k | 2.0k | 18.0k | 2.6k | −7.3k | −733k |
| 365 | 3,000 | 1,150 | 23.3% | 47.5 | 10.9k | 1.9k | 18.0k | 2.6k | −7.7k | −1,987k |

Population grew 36% into the available housing (3,000) while jobs stayed fixed at 1,150. Services are paid per resident, but taxes are paid only on the wages of the employed, and slack in the labor market also pushed wages down. Of the −$7.5k/day change since day 1: services growth −$4.8k (64%), lower income tax −$2.4k (32%), lower sales tax −$0.4k (5%). Upkeep never changed.

The root cause is two inconsistent neutral points in the existing relationships, not a revenue shortfall:
1. **Migration** was neutral at attractiveness 0.62, which is what a city with ~23% unemployment scores, so people kept arriving into joblessness.
2. **Inflation** was neutral at zero unemployment, so any slack produced deflation (−6.5%/yr). Wages are price-indexed but services and upkeep are not, so deflation eroded the tax base.
The start state (pop 2,200 with 3,000 housing and 1,150 jobs) also was not a steady state, and the default tax (20%) was not matched to the default services ($6/person, which is also the reference for full service quality).

Raising the tax alone does not fix it (tested: the deficit just returns later).

### 2. What was changed (relationships preserved, parameters calibrated)
One documented parameter, **NU = 7%** (natural unemployment), now anchors three values:
- **Migration neutral point** `ATT0 = 0.35·(1−3·NU) + 0.25 + 0.2 + 0.2·0.80 ≈ 0.867`: net migration is zero for a city at NU with full affordability and housing and the model's own steady-state satisfaction (0.80).
- **Inflation neutral point**: `(jobs/labor − 1 + NU)`. Prices are stable at natural unemployment, and rise or fall when the labor market is tighter or looser.
- **Starting state**: population `= jobs / (1−NU) / 0.5` (2,472), wage `= 60·(1−0.8·NU)·(1+0.02·schools)` (57.8), inflation 0, so the world begins at its own steady state.
- **Default income tax 20% → 23%**: the rate that funds the default services ($6 for full quality) plus upkeep at that steady state, from `τ + 0.044·(1−τ) = (6·pop + upkeep) / wages`, rounded to the slider's whole percent (22% runs −$0.6k/day, 24% runs +$0.8k/day).

Contribution ladder (net per day, days 200–365; steady state): current −$7.6k → migration neutral −$1.7k → inflation neutral −$1.5k → steady-state start −$1.6k (day-1 tax mismatch exposed) → tax 23% **+$0.1k**.
No expenses were removed, no revenue multiplied, no treasury value hard-coded. Opening treasury is unchanged ($150k).

### 3. Why the new values are reasonable (within this model)
Day 1 and day 365 now match: pop 2,472 → 2,476, unemployment 7.0% → 7.1%, inflation ~0%, net ≈ +$0.1k/day (+0.7% of revenue), treasury $150k → $182k. Over the year, revenue is 24.4% of GDP and spending 24.3%. All six tested seeds behave the same (noise only affects migration by ±10%). Policy still bites: a 15% tax runs a deficit and 30% a surplus.

### 4. Assumptions that remain
- NU = 7% and the 0.80 reference satisfaction are modeling choices (the latter measured from the model itself), not data.
- Services and upkeep are not price-indexed. This is harmless while prices are stable, but scenarios with strong inflation (e.g. +5 industry buildings: price +45%, treasury $5.6M on day 365) show a growing surplus.
- The default tax is tuned for the default layout and $6 services; other layouts need other rates.
- Fixed starter layout (6 housing, 3 commercial, 2 industry, 1 power, 1 park, 1 school).
- Wage, productivity and unit costs are illustrative; no real-world accuracy is claimed.

Regression tests: `tests/regression.test.js` (golden values, six-seed coherence bands, scenario comparison, replay, and a legacy-equivalence check proving the old constants reproduce the old −$733k state exactly).
