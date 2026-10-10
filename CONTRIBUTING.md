# Contributing to Reality Engine

Thank you for your interest in contributing to **Reality Engine**! We welcome contributions from developers, game designers, urban planners, and simulation enthusiasts.

## Core Design Principles

1. **Bit-Identical Determinism**:
   - The engine must remain mathematically deterministic. The same random seed and same sequence of player commands must yield the identical state vector across both the JavaScript frontend and Python backend.
   - Do not introduce non-seeded randomness or floating-point discrepancies without corresponding golden calibration.

2. **Zero-Dependency Browser Client**:
   - `reality-engine.html` and `index.html` must remain fully functional as standalone files without requiring bundlers, npm servers, or external CDN dependencies to run in modern browsers.

3. **User-First Experience**:
   - All visual elements, diagnostic lenses, and simulation controls should be intuitive, responsive, and aesthetically pleasing.

## Development Workflow

1. **Fork the Repository**:
   Fork [TejaPriyan/Reality-Engine](https://github.com/TejaPriyan/Reality-Engine) to your own GitHub account.

2. **Create a Feature Branch**:
   ```bash
   git checkout -b feature/my-new-mechanic
   ```

3. **Verify Existing Tests**:
   Before making changes, verify that the existing test suite passes:
   ```bash
   npm test
   ```

4. **Make Your Changes**:
   - Keep code clean, focused, and well-commented.
   - If adding new features, include corresponding automated tests in `tests/` and `backend/tests/`.

5. **Submit a Pull Request**:
   - Push your branch to GitHub and open a Pull Request against the `main` branch.
   - Ensure the automated GitHub Actions CI workflow turns green!
