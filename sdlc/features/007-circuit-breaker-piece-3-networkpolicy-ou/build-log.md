# Build log: 007-circuit-breaker-piece-3-networkpolicy-ou

## Phase 1: Deployment breaker settings and VPC CNI addon

**Status:** built; phase check passed.

**Files changed:**
- `kubernetes/deploy.yaml`
- `terraform/kubernetes-cluster.tf`
- `tests/test_s3_storage_demo.py` (new)

**What was built:** The `s3-storage` container now gets `CB_FAILURE_THRESHOLD "5"`, `CB_RESET_TIMEOUT_MS "15000"`, `S3_CONNECTION_TIMEOUT_MS "1000"` and `S3_REQUEST_TIMEOUT_MS "3000"` as literal env values (no `envsubst` change). Terraform declares the unpinned `vpc-cni` managed addon with `enableNetworkPolicy = "true"`. Two text-only pytest tests pin both changes.

**Commands and results:**
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "npm --prefix video-streaming ci && npm --prefix video-streaming test" --feature 007-circuit-breaker-piece-3-networkpolicy-ou --phase 1` → `Result: PASSED` (exit 0). Scope: 3 files, inside the targets; frozen files untouched.
  - `npm --prefix s3-storage ci && npm --prefix s3-storage test` → 28/28 pass.
  - `python -m pytest tests/test_s3_storage_demo.py -v` → 2 passed.

**Deviations:**
- A two-line comment above the new `aws_eks_addon` resource explains why it exists. The resource block itself is exactly the plan's five lines, which the test asserts.
- `terraform validate` was not run: there is no Terraform CLI in this environment. The pipeline's `setup` job validates and plans it before any apply.

## Phase 2: S3 outage NetworkPolicy and policy tests

**Status:** built; phase check passed.

**Files changed:**
- `s3-storage/demo/s3-outage-networkpolicy.yaml` (new)
- `tests/test_s3_storage_demo.py`

**What was built:** The `s3-storage-outage` NetworkPolicy is the plan's exact content. It selects `app: s3-storage`, has an `Egress` policy type only, and has one egress rule that allows only UDP/TCP 53, so the pod can resolve names but can't reach S3. A text-only test pins its shape and its apply/delete comment.

**Commands and results:**
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "npm --prefix video-streaming ci && npm --prefix video-streaming test" --feature 007-circuit-breaker-piece-3-networkpolicy-ou --phase 2` → `Result: PASSED` (exit 0). Scope: 2 files, inside the targets; frozen files untouched.
  - `npm --prefix s3-storage ci && npm --prefix s3-storage test` → 28/28 pass.
  - `python -m pytest tests/test_s3_storage_demo.py -v` → 3 passed.
- Extra local check (not in the plan): `yaml.safe_load` of the policy gives `policyTypes: ["Egress"]` and `egress: [{ports: [{UDP 53}, {TCP 53}]}]`, as intended.

**Deviations:** none.

## Phase 3: Demo README, root README link, and final test/verify contract

**Status:** built; full check passed.

**Files changed:**
- `s3-storage/demo/README.md` (new)
- `README.md` (one `## S3 outage demo` section after the Layout block)
- `tests/test_s3_storage_demo.py`

**What was built:** The operator guide covers:
- the fig. 11.16 mapping to CLOSED / OPEN / HALF_OPEN;
- prerequisites, including how to check the `vpc-cni` addon and enable it with `update-addon`/`create-addon`;
- the three terminals, the seven-step table, and the expected log lines;
- troubleshooting and safety.

The root README links to it, and three text-only tests pin the files, the required commands and strings, and the link.

**Commands and results:**
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "npm --prefix video-streaming ci && npm --prefix video-streaming test" --feature 007-circuit-breaker-piece-3-networkpolicy-ou --phase 3 --full` → `Result: PASSED` (exit 0). Whole suite ✅, Phase 1 ✅, Phase 2 ✅, Phase 3 ✅ (`python -m pytest tests -q` → 43 passed; s3-storage 28/28).
  - First run → FAILED: `test_demo_readme_documents_network_policy_outage` couldn't find `curl -r 0-1023 -w "%{http_code} %{time_total}s"`, because the plan's README template writes the format as `"%{http_code} %{time_total}s\n"`. Fixed in the README (see deviations); the test is unchanged.
- `bash -n` over the README's bash blocks → syntax ok.

**Deviations (README text; every string the test requires is present):**
- Terminal 3's loop is `curl -r 0-1023 -w "%{http_code} %{time_total}s" -s -o /dev/null "…"; echo`: the plan's template contradicted its own test (`\n` inside the format), and without `-s -o /dev/null` the loop would print video bytes to the terminal.
- Terminal 2 runs the port-forward in the background (`&`) and loops `curl localhost:8080/health/circuit`. The template ran it in the foreground, which blocks before the `curl`.
- The step-3 row says `~1 s` (the connection timeout), matching the design and the test; the template said "about `1 s`" and lacked the `~1 s` string the test requires.
- Troubleshooting says the reused keep-alive connection is `s3-storage`'s connection to S3, not the client's. The `aws eks` commands take `--region "${AWS_REGION:-eu-west-1}"`.
- Added beyond the template: a small table mapping the book's four steps to states, the `HALF_OPEN -> OPEN` / `OPEN -> HALF_OPEN` / `HALF_OPEN -> CLOSED` log lines, a note that `/health/circuit` changes only on the next request, and `kubectl delete networkpolicy s3-storage-outage` as the by-name cleanup.
- Bug outside the plan: the first Phase check on PR #40 failed. Phase 3's Verify (`python -m pytest tests -q`) ran the 8 Playwright tests in `tests/test_e2e_harness.py`, which exit 127 on a fresh runner because `e2e/node_modules` is never installed. Reproduced on `main` before any piece-3 change. With the user's OK it was fixed on `main` in #41 (a module-scoped fixture runs `npm --prefix e2e ci` once when `@playwright/test` is missing), and `main` was merged into `feature/007-circuit-breaker-piece-3-networkpolicy-ou`. `rm -rf e2e/node_modules && python -m pytest tests -q` → 37 passed on `main`.
