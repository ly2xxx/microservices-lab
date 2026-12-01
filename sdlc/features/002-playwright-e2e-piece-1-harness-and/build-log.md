# Build log: 002-playwright-e2e-piece-1-harness-and

## Phase 1: Playwright API harness

Status: done.

Files changed:
- `e2e/package.json`
- `e2e/package-lock.json`
- `e2e/playwright.config.js`
- `e2e/tests/deployment.spec.js`
- `tests/test_e2e_harness.py`

Built an independent Playwright API project pinned to `@playwright/test` 1.49.0,
with two request-level tests (seeded video streams with 200 or 206 and a video
content type; an unknown id returns 404), and a pytest harness that drives the
real Playwright runner against a loopback stub server in six response modes.

Commands:
- `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm --prefix e2e install --package-lock-only --ignore-scripts`
  -> `e2e/package-lock.json` generated; `node_modules/@playwright/test` is 1.49.0
- `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm --prefix e2e ci` -> exit 0, no browser binaries
- `python -m pytest tests/test_e2e_harness.py -q` -> 12 passed

Deviation: the helper resolves the npm executable with `shutil.which("npm")`
and runs it as a single argument on every platform. Invoking it through
`cmd.exe /c` (the first attempt) failed on Windows because the npm path contains
a space; the resolved-path form works on Windows and is identical to plain `npm`
on the Linux runner.

## Phase 2: LoadBalancer wait script

Status: done.

Files changed:
- `scripts/wait-for-endpoint.sh`
- `tests/test_wait_for_endpoint.py`

Built `scripts/wait-for-endpoint.sh` — a pure-Bash script with `set -euo pipefail`
that requires `SERVICE`, defaults `NAMESPACE` to `default`, `TIMEOUT_SECONDS` to
600, and `INTERVAL_SECONDS` to 15. It polls `kubectl get svc <service> -o
jsonpath='{.status.loadBalancer.ingress[0].hostname}'` until a host appears,
prints `http://<host>` and exits 0. Missing `SERVICE` exits 2. kubectl failure
or timeout exits 1. Every error is stderr-only; stdout is empty on failure.

`tests/test_wait_for_endpoint.py` drives the script with PATH-stubbed kubectl and
sleep binaries. Stubs write with `newline="\n"` (Unix LF) because the Windows
local runner (WSL bash) requires LF shebang lines. env vars are exported on the
bash command line (`bash -c "export ...; bash script.sh"`) because WSL's
`bash.exe` does not inherit `subprocess.run(env=...)`.

Commands:
- `bash -n scripts/wait-for-endpoint.sh` -> exit 0
- `python -m pytest tests/test_wait_for_endpoint.py -v` -> 8 passed
- `python -m pytest tests/test_deploy_workflow.py -v` -> 5 passed (no regression)

Deviation: three Windows-specific fixes in the test runner (not in the script
itself, which is pure Bash and unchanged). 1) Paths passed to bash need WSL
format (`H:\...` → `/mnt/h/...`) via `_posix_path()`. 2) Stub scripts must be
written with LF line endings (`newline="\n"`) so shebangs resolve in WSL.
3) `subprocess.run(env=...)` is ignored by WSL bash.exe, so the test runner
builds an explicit `bash -c "export KEY='val'; ..."` command. None of these
affect the Linux CI runner.

## Phase 3: Repository hygiene and additive scope guard

Status: done.

Files changed:
- `.gitignore`
- `tests/test_scope_guard.py`

Appended exactly three lines to `.gitignore`: `e2e/node_modules/`,
`e2e/test-results/`, `e2e/playwright-report/`. The `tests/test_scope_guard.py`
pytest file verifies that the current `.gitignore` starts with the approved
version and appends only those three lines, that every file changed from the
approved tag is in the allowed set, that no existing tracked file was edited
except `.gitignore`, and that no Playwright browser install command or
`browserName`/`projects` key appears in the harness files.

Commands:
- `python -m pytest tests/test_scope_guard.py tests/test_wait_for_endpoint.py tests/test_deploy_workflow.py -v` -> 17 passed (4 + 8 + 5)

Deviation: none.
