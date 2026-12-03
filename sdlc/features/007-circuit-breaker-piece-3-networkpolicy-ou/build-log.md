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
