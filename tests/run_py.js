const { spawnSync } = require('child_process');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const TESTS = [
  'backend/tests/test_golden.py',
  'backend/tests/test_api.py',
  'backend/tests/test_persistence.py',
  'backend/tests/test_ai_disaster.py',
];

function works(cmd, args) {
  const res = spawnSync(cmd, args, { cwd: ROOT, stdio: 'pipe', encoding: 'utf8' });
  return !res.error && res.status === 0;
}

function pickPython(preferDeps) {
  if (process.env.PYTHON) return { cmd: process.env.PYTHON, prefix: [] };
  const candidates = process.platform === 'win32'
    ? [['python', []], ['py', ['-3']], ['python3', []]]
    : [['python3', []], ['python', []]];
  const working = [];
  for (const [cmd, prefix] of candidates) {
    if (works(cmd, [...prefix, '--version'])) {
      working.push({ cmd, prefix });
      if (!preferDeps || works(cmd, [...prefix, '-c', 'import fastapi, sqlalchemy, httpx'])) {
        return { cmd, prefix };
      }
    }
  }
  if (working.length) return working[0];
  console.error('No working Python interpreter found. Set PYTHON env var or install Python 3.10+.');
  process.exit(1);
}

const isApi = process.argv.includes('--api');
const py = pickPython(true);

if (isApi) {
  const res = spawnSync(py.cmd, [...py.prefix, '-m', 'uvicorn', 'reality_engine.api:app', '--reload', '--port', '8000'], {
    cwd: path.join(ROOT, 'backend'),
    stdio: 'inherit',
  });
  process.exit(res.status ?? 1);
}

for (const script of TESTS) {
  const res = spawnSync(py.cmd, [...py.prefix, script], { cwd: ROOT, stdio: 'inherit' });
  if (res.status !== 0) process.exit(res.status ?? 1);
}
