# Instructions for coding agents (Antigravity, Claude Code, etc.)
Read `docs/CLAUDE_CODE_HANDOFF.md`, `docs/SIMULATION.md` and `docs/IMPLEMENTATION_STATUS.md` first.
Rules: the server is authoritative; state changes only through validated commands; no uncontrolled randomness in the engine;
`python3 backend/tests/test_golden.py` and `npm test` must stay green; never claim a feature is done until its tests pass;
never commit secrets; keep the Gemini key server-side. Fictional units, no real-world accuracy claims.
