<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/playwright-e2e.md#rules-for-every-piece,docs/playwright-e2e.md#facts-the-plan-must-not-guess,docs/playwright-e2e.md#piece-1@8a75b48 -->
## Approach
Add an independent `e2e/` Playwright API-request project pinned to one exact `@playwright/test` version, two API tests driven by a test-local loopback stub, and a small Bash `scripts/wait-for-endpoint.sh`; prove both with Python pytest tests, then add the three `.gitignore` lines and a scope-guard test that compares the finished branch with the approved tag.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `npm --prefix e2e ci` succeeds from the committed `e2e/package-lock.json`; `e2e/package.json` is private, uses only `@playwright/test` at one exact pinned version, and defines `test` as `playwright test`. | 1, 2 | Phase 1 |
| `e2e/playwright.config.js` uses `testDir: "./tests"`, a 60,000 ms timeout, one retry, `outputDir: "test-results"`, list plus HTML reporters with HTML `open: "never"` and `outputFolder: "playwright-report"`, and `use.baseURL` from `BASE_URL`; the spec throws a clear load-time error when `BASE_URL` is unset. | 3, 4, 5 | Phase 1 |
| With a local stub server returning `video/mp4` 200 for the seeded id (default `5d9e690ad76fe06a3d7ae416`, overridable by `VIDEO_ID`) and 404 for other ids, `BASE_URL=http://127.0.0.1:<port> npm --prefix e2e test` reports 2 passed: the seeded-video test accepts 200 or 206, requires a `video/` content type, and requires non-empty bytes; the unknown-id test requests `000000000000000000000000` and requires 404. | 6, 7, 8, 9, 10, 11, 12, 13, 14 | Phase 1 |
| `scripts/wait-for-endpoint.sh` passes `bash -n`, requires `SERVICE`, defaults `NAMESPACE` to `default`, `TIMEOUT_SECONDS` to 600 and `INTERVAL_SECONDS` to 15, polls the `video-streaming` LoadBalancer ingress-host jsonpath every 15 s up to 600 s, writes only `http://<host>` to stdout and exits 0 on success, and writes a timeout message to stderr and exits 1 if no host appears. | 15, 16, 17, 18, 19, 20 | Phase 2 |
| Pointing the wait script at a missing service or running it with `TIMEOUT_SECONDS=2` exits 1, `.gitignore` adds exactly `e2e/node_modules/`, `e2e/test-results/` and `e2e/playwright-report/`, and the work is additive with no browser install and no edits to existing files other than those `.gitignore` lines. | 20, 21, 22, 23 | Phase 3 |
| The existing tests still pass. | 24 | Phase 3 |

## Phase 1: Playwright API harness

<!-- phase: 1 -->
<!-- targets: e2e/package.json, e2e/package-lock.json, e2e/playwright.config.js, e2e/tests/deployment.spec.js, tests/test_e2e_harness.py -->
<!-- frozen: tests/test_deploy_workflow.py, video-streaming/**, s3-storage/**, kubernetes/**, terraform/**, db-fixture/**, scripts/** -->

**Goal:** A reviewer can run one `npm ci` plus pytest command and see the Playwright API suite prove both the seeded-video response and the unknown-id 404 against a loopback stub without browser binaries.

**Changes:**
- `e2e/package.json`: create exactly:
  ```json
  {
    "name": "microservices-lab-e2e",
    "private": true,
    "scripts": {
      "test": "playwright test"
    },
    "devDependencies": {
      "@playwright/test": "1.49.0"
    }
  }
  ```
- `e2e/package-lock.json`: generate and commit from that package with `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm --prefix e2e install --package-lock-only --ignore-scripts`; do not hand-edit it. It must contain `packages["node_modules/@playwright/test"].version === "1.49.0"`.
- `e2e/playwright.config.js`: create exactly:
  ```js
  module.exports = {
    testDir: "./tests",
    timeout: 60_000,
    retries: 1,
    outputDir: "test-results",
    reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
    use: { baseURL: process.env.BASE_URL },
  };
  ```
- `e2e/tests/deployment.spec.js`: create exactly:
  ```js
  const { test, expect } = require("@playwright/test");

  if (!process.env.BASE_URL) {
    throw new Error("BASE_URL environment variable must be set to the endpoint under test.");
  }

  const VIDEO_ID = process.env.VIDEO_ID || "5d9e690ad76fe06a3d7ae416";

  test("streams the seeded video", async ({ request }) => {
    const response = await request.get(`/video?id=${VIDEO_ID}`);
    expect([200, 206]).toContain(response.status());
    expect(response.headers()["content-type"]).toMatch(/^video\//);
    const body = await response.body();
    expect(body.length).toBeGreaterThan(0);
  });

  test("404 for an unknown id", async ({ request }) => {
    const response = await request.get("/video?id=000000000000000000000000");
    expect(response.status()).toBe(404);
  });
  ```
- `tests/test_e2e_harness.py`: add pytest coverage with imports `json`, `os`, `re`, `shutil`, `subprocess`, `threading`, `urllib.parse`, `http.server.ThreadingHTTPServer`, `http.server.BaseHTTPRequestHandler`, `pathlib.Path`, `pytest`.
  - Constants: `REPO_ROOT = Path(__file__).resolve().parent.parent`; `E2E_DIR = REPO_ROOT / "e2e"`; `SEEDED_ID = "5d9e690ad76fe06a3d7ae416"`; `UNKNOWN_ID = "000000000000000000000000"`; `PINNED = "1.49.0"`.
  - `run_playwright(env: dict[str, str], extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]`: runs `["npm", "--prefix", "e2e", "test"]`, appends `["--"] + extra_args` when provided, `cwd=REPO_ROOT`, `capture_output=True`, `text=True`, `timeout=120`.
  - `class StubServer(ThreadingHTTPServer)`: stores `mode: str`, `video_id: str`, `requests: list[tuple[str, str]]`; `allow_reuse_address = True`, `daemon_threads = True`; `do_GET` parses `urlparse(self.path)`, records `(self.command, self.path)`, reads `id` from `parse_qs(parsed.query)`, gets `(status, content_type, body)` from `_response_for(video_id)`, sends `Content-Length`, and suppresses default logging.
  - `_response_for(video_id: str) -> tuple[int, str | None, bytes]`: for `mode="ok"` return `(200, "video/mp4", b"fake-video")` when `video_id == self.video_id`, else `(404, "text/plain; charset=utf-8", b"Not Found")`; `mode="range"` returns `(206, "video/mp4", b"fake-video")` for the configured id; `mode="bad_status"` returns `(500, "video/mp4", b"fake-video")` for the configured id; `mode="bad_content_type"` returns `(200, "text/plain", b"fake-video")`; `mode="empty_body"` returns `(200, "video/mp4", b"")`; `mode="unknown_200"` returns `(200, "video/mp4", b"fake-video")` for `UNKNOWN_ID`, else 404.
  - `stub_server` fixture: factory `start(mode: str = "ok", video_id: str = SEEDED_ID) -> StubServer` binds `("127.0.0.1", 0)`, starts a daemon `threading.Thread(target=server.serve_forever)`, yields the factory, then calls `server.shutdown()`, `server.server_close()`, and `thread.join(timeout=5)` for every started server.
  - `clean_reports` fixture: `shutil.rmtree(E2E_DIR / "test-results", ignore_errors=True)` and `shutil.rmtree(E2E_DIR / "playwright-report", ignore_errors=True)` before and after each test.
  - `base_url(server: StubServer) -> str`: returns `http://127.0.0.1:{server.server_address[1]}`.
  - Test `test_package_json_is_private_pinned_and_has_only_playwright_test`: parse `e2e/package.json`; assert `name == "microservices-lab-e2e"`, `private is True`, `scripts == {"test": "playwright test"}`, `devDependencies == {"@playwright/test": PINNED}`, and `re.fullmatch(r"\d+\.\d+\.\d+", PINNED)`.
  - Test `test_package_lock_matches_pinned_playwright_test`: parse `e2e/package-lock.json`; assert `packages["node_modules/@playwright/test"]["version"] == PINNED` and the root package devDependency is `PINNED`.
  - Test `test_playwright_config_has_required_values`: run `node -e "console.log(JSON.stringify(require('./e2e/playwright.config.js')))"` from `REPO_ROOT` with `BASE_URL="http://example.test"`; assert the parsed object has exactly `testDir == "./tests"`, `timeout == 60000`, `retries == 1`, `outputDir == "test-results"`, `reporter == [["list"], ["html", {"open": "never", "outputFolder": "playwright-report"}]]`, `use.baseURL == "http://example.test"`, and no `projects` key.
  - Test `test_spec_throws_at_load_time_when_base_url_is_unset`: copy `os.environ`, remove `BASE_URL`, run `run_playwright(env, ["--grep", "streams the seeded video"])`; assert return code is non-zero and `"BASE_URL"` appears in `stdout + stderr`.
  - Test `test_stub_returns_two_passed_and_records_seeded_and_unknown_requests` parametrized over `video_id_env` values `[None, ""]`: start `stub_server("ok")`; build env with `BASE_URL=base_url(server)`; when `video_id_env is None` remove `VIDEO_ID`, otherwise set `VIDEO_ID=""`; run all tests; assert return code 0, `"2 passed"` in stdout, no `"failed"` in stdout, and `server.requests` contains `("GET", f"/video?id={SEEDED_ID}")` and `("GET", f"/video?id={UNKNOWN_ID}")`.
  - Test `test_video_id_override_is_requested`: use `override = "aaaaaaaaaaaaaaaaaaaaaaaa"`; start `stub_server("ok", override)`; set `VIDEO_ID=override`; run all tests; assert return code 0, `"2 passed"`, and `("GET", f"/video?id={override}")` in `server.requests`.
  - Test `test_seeded_video_accepts_206_response`: start `stub_server("range")`; run all tests; assert return code 0 and `"2 passed"`.
  - Test `test_seeded_video_rejects_bad_status`: start `stub_server("bad_status")`; run `run_playwright(env, ["--grep", "streams the seeded video"])`; assert return code is non-zero and `"failed"` appears in stdout.
  - Test `test_seeded_video_rejects_non_video_content_type`: start `stub_server("bad_content_type")`; run only the seeded-video grep; assert non-zero and `"failed"` in stdout.
  - Test `test_seeded_video_rejects_empty_body`: start `stub_server("empty_body")`; run only the seeded-video grep; assert non-zero and `"failed"` in stdout.
  - Test `test_unknown_id_fails_when_stub_returns_200`: start `stub_server("unknown_200")`; run `run_playwright(env, ["--grep", "404 for an unknown id"])`; assert non-zero and `"failed"` in stdout.
  - Every Playwright-running test must use the `clean_reports` fixture; every stub test must use `stub_server` so the HTTP server thread is shut down in teardown.

**Definition of done:**
- [ ] `tests/test_e2e_harness.py`, `test_package_json_is_private_pinned_and_has_only_playwright_test`: proves spec behaviours 1 by parsing the real JSON and asserting exact keys and exact `1.49.0` pin.
- [ ] `tests/test_e2e_harness.py`, `test_package_lock_matches_pinned_playwright_test`: proves the lockfile matches the package pin; the Verify command separately proves `npm ci` exits 0.
- [ ] `tests/test_e2e_harness.py`, `test_playwright_config_has_required_values`: proves spec behaviours 3 and 4 by loading the real CommonJS config through `node` with `BASE_URL` set and asserting the exact object values.
- [ ] `tests/test_e2e_harness.py`, `test_spec_throws_at_load_time_when_base_url_is_unset`: proves spec behaviour 5 by running Playwright with `BASE_URL` removed and asserting non-zero plus `BASE_URL` in the error output.
- [ ] `tests/test_e2e_harness.py`, `test_stub_returns_two_passed_and_records_seeded_and_unknown_requests`: proves spec behaviours 6, 7 and 13 by starting the loopback stub, running `npm --prefix e2e test`, asserting `2 passed`, and asserting the exact recorded request paths for the seeded and unknown ids; fixture teardown shuts down the server and removes report directories.
- [ ] `tests/test_e2e_harness.py`, `test_video_id_override_is_requested`: proves spec behaviour 8 with a non-default `VIDEO_ID` and exact stub request assertion.
- [ ] `tests/test_e2e_harness.py`, `test_seeded_video_accepts_206_response`: proves spec behaviour 9 by making the stub return 206 and requiring the full suite to pass.
- [ ] `tests/test_e2e_harness.py`, `test_seeded_video_rejects_bad_status`: proves spec behaviour 10 by making the stub return 500 for the seeded id and requiring a failed Playwright run.
- [ ] `tests/test_e2e_harness.py`, `test_seeded_video_rejects_non_video_content_type`: proves spec behaviour 11 by returning `text/plain` for the seeded id and requiring failure.
- [ ] `tests/test_e2e_harness.py`, `test_seeded_video_rejects_empty_body`: proves spec behaviour 12 by returning `video/mp4` with an empty body and requiring failure.
- [ ] `tests/test_e2e_harness.py`, `test_unknown_id_fails_when_stub_returns_200`: proves spec behaviour 14 by returning 200 for `000000000000000000000000` and requiring the unknown-id test to fail.
- [ ] Observable CLI check: `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm --prefix e2e ci` exits 0 and creates no browser binaries; `BASE_URL=http://127.0.0.1:<port> npm --prefix e2e test` reports exactly 2 passed when driven by the positive stub mode.

**Verify:**
```bash
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm --prefix e2e ci
python -m pytest tests/test_e2e_harness.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: LoadBalancer wait script

<!-- phase: 2 -->
<!-- targets: scripts/wait-for-endpoint.sh, tests/test_wait_for_endpoint.py -->
<!-- frozen: e2e/**, tests/test_e2e_harness.py, tests/test_deploy_workflow.py, video-streaming/**, s3-storage/**, kubernetes/**, terraform/**, db-fixture/**, scripts/build-images.sh, scripts/delete.sh, scripts/deploy.sh, scripts/push-images.sh, scripts/seed-db.sh, scripts/verify-cluster.sh -->

**Goal:** A reviewer can run `bash -n` plus pytest and see the script print only `http://<host>` on success, poll again after an empty first response, and fail without stdout on kubectl error or timeout.

**Changes:**
- `scripts/wait-for-endpoint.sh`: create executable Bash script with exactly this behavior:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail

  if [ -z "${SERVICE:-}" ]; then
    echo "SERVICE is required" >&2
    exit 2
  fi

  NAMESPACE="${NAMESPACE:-default}"
  TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-600}"
  INTERVAL_SECONDS="${INTERVAL_SECONDS:-15}"

  deadline=$((SECONDS + TIMEOUT_SECONDS))

  while :; do
    if ! host="$(kubectl get svc "${SERVICE}" --namespace "${NAMESPACE}" -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null)"; then
      echo "kubectl failed while looking up service ${SERVICE} in namespace ${NAMESPACE}" >&2
      exit 1
    fi

    if [ -n "${host}" ]; then
      printf 'http://%s\n' "${host}"
      exit 0
    fi

    remaining=$((deadline - SECONDS))
    if [ "${remaining}" -le 0 ]; then
      echo "Timed out waiting for LoadBalancer host for service ${SERVICE} in namespace ${NAMESPACE}" >&2
      exit 1
    fi

    if [ "${INTERVAL_SECONDS}" -lt "${remaining}" ]; then
      sleep "${INTERVAL_SECONDS}"
    else
      sleep "${remaining}"
    fi
  done
  ```
  Run `chmod +x scripts/wait-for-endpoint.sh`.
- `tests/test_wait_for_endpoint.py`: add pytest coverage with imports `os`, `subprocess`, `pathlib.Path`, `pytest`.
  - Constants: `REPO_ROOT = Path(__file__).resolve().parent.parent`; `SCRIPT = REPO_ROOT / "scripts" / "wait-for-endpoint.sh"`.
  - `run_script(env: dict[str, str], timeout: int = 15) -> subprocess.CompletedProcess[str]`: runs `["bash", str(SCRIPT)]` with `cwd=REPO_ROOT`, `capture_output=True`, `text=True`, `timeout=timeout`.
  - `write_kubectl_stub(tmp_path: Path, mode: str, host: str = "example.elb.amazonaws.com") -> Path`: writes executable `tmp_path / "kubectl"` Bash stub. It appends `"$*"` to `$KUBECTL_LOG`; `mode="host"` prints `host` and exits 0; `mode="empty"` prints nothing and exits 0; `mode="fail"` prints `Error from server (NotFound)` to stderr and exits 1; `mode="second"` reads `$KUBECTL_COUNT_FILE`, increments it, and prints `host` only when the count is at least 2, otherwise prints nothing and exits 0.
  - `write_sleep_stub(tmp_path: Path) -> Path`: writes executable `tmp_path / "sleep"` that appends `"$*"` to `$SLEEP_LOG` and exits 0.
  - `env_for(tmp_path: Path, **overrides: str | None) -> dict[str, str]`: copies `os.environ`, prepends `str(tmp_path)` to `PATH`, sets `KUBECTL_LOG=str(tmp_path / "kubectl.log")`, removes `SERVICE`, `NAMESPACE`, `TIMEOUT_SECONDS`, `INTERVAL_SECONDS` when the override is `None`, and updates non-`None` overrides.
  - Test `test_script_syntax_is_valid`: run `["bash", "-n", str(SCRIPT)]`; assert return code 0.
  - Test `test_missing_service_exits_nonzero_without_stdout`: call `run_script(env_for(tmp_path))` with no `SERVICE`; assert return code is non-zero, `stdout == ""`, and `"SERVICE"` in `stderr`.
  - Test `test_queries_default_namespace_and_prints_only_url`: create `kubectl` stub `"host"`; run with `SERVICE="video-streaming"` and no `NAMESPACE`; assert return code 0, `stdout == "http://example.elb.amazonaws.com\n"`, `stderr == ""`; read `tmp_path / "kubectl.log"` and assert the line contains `get svc video-streaming --namespace default -o jsonpath={.status.loadBalancer.ingress[0].hostname}`.
  - Test `test_default_interval_is_15_seconds`: create `kubectl` stub `"second"` and `sleep` stub; set `KUBECTL_COUNT_FILE` and `SLEEP_LOG`; run with only `SERVICE="video-streaming"`; assert return code 0, `stdout == "http://example.elb.amazonaws.com\n"`, and `(tmp_path / "sleep.log").read_text() == "15\n"`.
  - Test `test_default_timeout_constant_is_600`: read `SCRIPT` text and assert the literal assignment `TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-600}"` appears.
  - Test `test_polls_again_after_empty_host`: create `kubectl` stub `"second"` with `KUBECTL_COUNT_FILE`; run with `SERVICE="video-streaming"` and `INTERVAL_SECONDS="1"`; assert return code 0, `stdout == "http://example.elb.amazonaws.com\n"`, and `len((tmp_path / "kubectl.log").read_text().splitlines()) == 2`.
  - Test `test_timeout_exits_one_without_stdout`: create `kubectl` stub `"empty"`; run with `SERVICE="video-streaming"`, `TIMEOUT_SECONDS="2"`, `INTERVAL_SECONDS="1"`; assert return code 1, `stdout == ""`, and `"timed out"` in `stderr.lower()`.
  - Test `test_kubectl_failure_exits_one_without_stdout`: create `kubectl` stub `"fail"`; run with `SERVICE="video-streaming"`; assert return code 1, `stdout == ""`, and `stderr != ""`.
  - Teardown is filesystem-only under pytest `tmp_path`; no server process or background thread is started by these tests.

**Definition of done:**
- [ ] `tests/test_wait_for_endpoint.py`, `test_script_syntax_is_valid`: proves spec behaviour 15 with `bash -n`.
- [ ] `tests/test_wait_for_endpoint.py`, `test_missing_service_exits_nonzero_without_stdout`: proves spec behaviour 16 by unsetting `SERVICE`, asserting non-zero, empty stdout, and `SERVICE` in stderr.
- [ ] `tests/test_wait_for_endpoint.py`, `test_queries_default_namespace_and_prints_only_url`: proves spec behaviour 17 by recording the fake `kubectl` arguments and asserting exact successful stdout.
- [ ] `tests/test_wait_for_endpoint.py`, `test_default_interval_is_15_seconds`: proves the `INTERVAL_SECONDS` default in spec behaviour 19 by making the first kubectl response empty, replacing `sleep` with a recorder, and asserting the recorded argument is `15`.
- [ ] `tests/test_wait_for_endpoint.py`, `test_default_timeout_constant_is_600`: proves the `TIMEOUT_SECONDS` default in spec behaviour 19 by asserting the exact default assignment in the real script.
- [ ] `tests/test_wait_for_endpoint.py`, `test_polls_again_after_empty_host`: proves spec behaviour 18 by returning empty then a host and requiring two recorded kubectl calls and success.
- [ ] `tests/test_wait_for_endpoint.py`, `test_timeout_exits_one_without_stdout`: proves spec behaviour 20 with `TIMEOUT_SECONDS=2`, asserting exit 1, empty stdout, and a timeout message on stderr.
- [ ] `tests/test_wait_for_endpoint.py`, `test_kubectl_failure_exits_one_without_stdout`: proves spec behaviour 21 with a kubectl stub that exits non-zero, asserting exit 1, empty stdout, and non-empty stderr.
- [ ] Observable CLI check: `bash -n scripts/wait-for-endpoint.sh` exits 0; running the script with `SERVICE=video-streaming` against the `"host"` stub prints only `http://example.elb.amazonaws.com` and exits 0.

**Verify:**
```bash
bash -n scripts/wait-for-endpoint.sh
python -m pytest tests/test_wait_for_endpoint.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Repository hygiene and additive scope guard

<!-- phase: 3 -->
<!-- targets: .gitignore, tests/test_scope_guard.py -->
<!-- frozen: e2e/**, scripts/wait-for-endpoint.sh, tests/test_e2e_harness.py, tests/test_wait_for_endpoint.py, tests/test_deploy_workflow.py, video-streaming/**, s3-storage/**, kubernetes/**, terraform/**, db-fixture/**, scripts/build-images.sh, scripts/delete.sh, scripts/deploy.sh, scripts/push-images.sh, scripts/seed-db.sh, scripts/verify-cluster.sh -->

**Goal:** A reviewer can run the scope-guard pytest file plus the earlier wait and workflow tests and see that only the three allowed `.gitignore` lines were appended, no forbidden existing file changed, and the existing workflow tests still pass.

**Changes:**
- `.gitignore`: append exactly these three lines, preserving all existing content and ensuring the appended block starts on its own line only if the current file does not already end with a newline:
  ```text
  e2e/node_modules/
  e2e/test-results/
  e2e/playwright-report/
  ```
- `tests/test_scope_guard.py`: add pytest coverage with imports `subprocess`, `pathlib.Path`.
  - Constants: `REPO_ROOT = Path(__file__).resolve().parent.parent`; `TAG = "sdlc/002-playwright-e2e-piece-1-harness-and/approved"`; `ALLOWED_CHANGED_PATHS = {".gitignore", "e2e/package.json", "e2e/package-lock.json", "e2e/playwright.config.js", "e2e/tests/deployment.spec.js", "scripts/wait-for-endpoint.sh", "tests/test_e2e_harness.py", "tests/test_wait_for_endpoint.py", "tests/test_scope_guard.py"}`.
  - `def git(*args: str) -> str`: runs `["git", *args]` from `REPO_ROOT`, `check=True`, `capture_output=True`, `text=True`, returns stdout.
  - `def changed_paths() -> set[str]`: unions `git("diff", "--name-only", TAG, "--").splitlines()` with paths parsed from `git("status", "--porcelain", "--untracked-files=all")`; handles `old -> new` lines by adding both paths; filters empty strings, paths starting with `.pytest_cache/`, paths containing `/__pycache__/`, paths starting with `__pycache__/`, paths ending with `.pyc`, and the three generated `e2e/` prefixes.
  - `def exists_in_tag(path: str) -> bool`: returns `True` only when `subprocess.run(["git", "cat-file", "-e", f"{TAG}:{path}"], cwd=REPO_ROOT, capture_output=True)` exits 0.
  - Test `test_gitignore_adds_exactly_three_lines`: read base text with `git("show", f"{TAG}:.gitignore")`; normalize base to end with `"\n"`; read current `.gitignore`; assert current starts with normalized base and `current[len(normalized_base):] == "e2e/node_modules/\ne2e/test-results/\ne2e/playwright-report/\n"`.
  - Test `test_change_set_contains_only_allowed_new_files_and_gitignore`: assert `changed_paths() <= ALLOWED_CHANGED_PATHS`, and on failure report `changed_paths() - ALLOWED_CHANGED_PATHS`.
  - Test `test_no_existing_file_is_modified_except_gitignore`: for every path in `changed_paths()` except `.gitignore`, assert `exists_in_tag(path) is False`, proving the path is newly added and not an edit to an existing file.
  - Test `test_no_playwright_install_or_browser_project`: read the real `e2e/package.json`, `e2e/playwright.config.js`, and `e2e/tests/deployment.spec.js`; assert none contains `playwright install`; assert neither config nor spec contains `browserName`; assert the config does not contain a `projects` key.
  - The scope test deliberately reads the approved tag, never `HEAD`, so it remains valid after later commits.

**Definition of done:**
- [ ] `tests/test_scope_guard.py`, `test_gitignore_adds_exactly_three_lines`: proves spec behaviour 22 by comparing current `.gitignore` with `git show <approved-tag>:.gitignore` and requiring the appended text to be exactly the three allowed lines.
- [ ] `tests/test_scope_guard.py`, `test_change_set_contains_only_allowed_new_files_and_gitignore`: proves the additive part of spec behaviour 23 by allowing only the new e2e files, the new wait script, the new pytest files, and `.gitignore`.
- [ ] `tests/test_scope_guard.py`, `test_no_existing_file_is_modified_except_gitignore`: proves the no-existing-file-edits part of spec behaviour 23 by checking every non-`.gitignore` changed path does not exist at the approved tag.
- [ ] `tests/test_scope_guard.py`, `test_no_playwright_install_or_browser_project`: proves the no-browser-install/no-browser-project part of spec behaviour 23 by scanning the real harness files for forbidden commands and keys.
- [ ] Verify re-runs `tests/test_wait_for_endpoint.py`, including `test_timeout_exits_one_without_stdout` and `test_kubectl_failure_exits_one_without_stdout`, to re-prove spec behaviours 20 and 21 for the missing-service/timeout portion of intent item 5.
- [ ] Verify runs `tests/test_deploy_workflow.py`, proving spec behaviour 24 for the existing `tests/` workflow suite.

**Verify:**
```bash
python -m pytest tests/test_scope_guard.py tests/test_wait_for_endpoint.py tests/test_deploy_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `npm --prefix e2e ci` may need the pinned Playwright package in the test npm cache; Phase 1 Verify fails immediately if the cache or lockfile is wrong. The lockfile must be generated, committed, and kept in sync with `e2e/package.json`.
- Playwright version drift could make `npm ci` or the exact lockfile assertion fail; Phase 1’s package and lockfile tests catch that before the API tests run.
- The loopback stub server could leak threads or ports; Phase 1’s `stub_server` fixture shuts down every server and joins its thread, and `clean_reports` removes generated report directories so tests remain repeatable.
- The wait script’s `SECONDS`-based timeout could hang if `TIMEOUT_SECONDS` or `INTERVAL_SECONDS` is non-numeric; Phase 2’s explicit `TIMEOUT_SECONDS=2` test would catch a hang by failing its subprocess timeout.
- The scope guard depends on the approved tag existing in the checkout; Phase 3 fails with a clear git error if the pipeline did not create it. The assumption is recorded below.
- Generated `e2e/test-results/`, `e2e/playwright-report/`, and `.pytest_cache/` could appear as untracked; Phase 3’s `.gitignore` and cache filters keep `changed_paths()` focused on source changes.
- Existing tests could regress if any frozen file is touched; Phase 3’s exact changed-path test and the `tests/test_deploy_workflow.py` run catch that.

## Open questions
- Exact `@playwright/test` version: the approved intent leaves it open. Assumption: pin `1.49.0`; if unavailable in the build environment, update both `e2e/package.json` and the generated `e2e/package-lock.json` together in Phase 1, never only one.
- Approved tag availability: Phase 3’s scope guard assumes `sdlc/002-playwright-e2e-piece-1-harness-and/approved` exists in the verify checkout, as stated in the feature metadata.
- Local stub server deliverable: the spec allows an ad hoc verification aid. Assumption: the stub lives only inside `tests/test_e2e_harness.py` and is not committed under `e2e/`.
- Missing `SERVICE` exit code: spec behaviour 16 requires non-zero, while the timeout/kubectl-failure path requires `1`. Assumption: the missing `SERVICE` variable exits `2`, and a missing Kubernetes service or kubectl failure exits `1`; both write no stdout.
- `npm ci` network/cache behavior: the Verify block sets `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1` but still relies on the pinned package being available to the test npm cache. If the environment is fully offline with an empty cache, Phase 1 cannot pass and the cache must be seeded outside this plan.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/002-playwright-e2e-piece-1-harness-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/002-playwright-e2e-piece-1-harness-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

