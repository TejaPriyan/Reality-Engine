# Reality Engine: Handoff to Claude Code (production build)

## What already exists and is proven
| Piece | Where | Proof |
|---|---|---|
| Deterministic simulation (reference) | `reality-engine.html` (JS) | `tests/` (87 checks) |
| Python engine port, bit-identical | `backend/reality_engine/engine.py` | `backend/tests/test_golden.py`: 4 seeds x 366 days x 12 fields, RNG stream, weather hash, commands, replay |
| Versioned API slice (validated, capped) | `backend/reality_engine/api.py` | `backend/tests/test_api.py`: 21 checks incl. API result == JS golden signature |
| Model + calibration docs | `docs/SIMULATION.md` | regression tests |

Run: `pip install -r backend/requirements.txt && python3 backend/tests/test_golden.py && python3 backend/tests/test_api.py` then `uvicorn reality_engine.api:app --app-dir backend`.
Regenerate golden vectors from the JS reference: `node tests/make_golden.js`.

## Non-negotiable rules
1. **The server is authoritative.** The browser never computes official state; it renders and sends commands. Keep the JS engine only as an optional offline preview.
2. **Determinism gate in CI:** `test_golden.py` must pass on every commit. Any model change updates the JS reference, regenerates `golden.json`, and the Python port in the same PR.
3. **State changes only via validated commands** (`engine.cmd`). The AI assistant, scenario runner and UI all use the same path.
4. No uncontrolled randomness in the engine (use `rnd(w)` / `h01`). Known cross-language caveat: `sin`/`pow` may differ by 1 ulp between V8 and libm; they only affect display values (`infl`, temperature), tolerance is tested.
5. Gemini key stays server-side; the AI explains and proposes commands, never mutates state.

## Build order (each phase ends with tests green)
1. **Persistence:** PostgreSQL + Alembic. Tables: users, worlds (seed, config, day, checkpoint JSON), command_log (world_id, day, seq, payload), snapshots, scenarios. Rebuild any world = seed + command_log; checkpoints every N days (not every tick). Test: kill and restart, state identical.
2. **Auth:** argon2 password hashes, httpOnly + SameSite session cookies, CSRF token, per-user ownership checks on every world route, public read-only share links + Clone.
3. **Live updates:** WebSocket or SSE sending deltas (day, metrics, events), not full state. Background worker for long runs; return job IDs.
4. **Frontend migration:** Next.js + TypeScript + Tailwind; port the design tokens and the isometric renderer from `reality-engine.html`; Zustand store; Three.js/R3F world view with instancing; keep the 2D analytics alternative.
5. **Scenario Lab server-side:** fork = checkpoint copy; branches run in workers (Redis queue); the comparison tables/charts consume stored series. Port the `runNode` / `diverge` logic from the JS reference.
6. **Analytics + export** (CSV/JSON), rate limits (Redis), structured logging, health endpoints.
7. **AI assistant:** retrieve state + analytics, label output FACT / SIMULATION RESULT / INFERENCE / SUGGESTION, confirm before destructive commands, cache context.
8. **New simulation systems** (each with formulas in docs + golden tests): price-indexed services and upkeep (known limitation), disasters, AI citizens (aggregated + a few simulated agents), multi-city, trade, resources.
9. **Hardening and deploy:** Dockerfile, docker-compose (api, worker, postgres, redis), GitHub Actions (lint, typecheck, tests, build), Vercel for the frontend.

## Known model limitations to carry forward
Services/upkeep not price-indexed; fixed 20x12 grid and starter layout; NU = 7% and satisfaction reference 0.80 are modeling choices; fictional units, no real-world accuracy claimed.

## First prompt to give Claude Code
"Read docs/CLAUDE_CODE_HANDOFF.md, docs/SIMULATION.md and docs/IMPLEMENTATION_STATUS.md. Run the backend tests. Then implement Phase 1 (PostgreSQL persistence with a command log and checkpoints) without changing engine behavior; `test_golden.py` must stay green. Update IMPLEMENTATION_STATUS.md and do not call anything complete until its tests pass."
