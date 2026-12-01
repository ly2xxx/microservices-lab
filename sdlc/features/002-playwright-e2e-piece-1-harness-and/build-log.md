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
