<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#piece-1@86c0814 -->
## Approach
Add a small, testable preflight script first, then harden Terraform’s node type and node-group behaviour, then wire the preflight into the setup job with bounded workflow timeouts. Each phase reads existing workflows/Terraform as text and runs scripts with fake `aws`, so no AWS, network, secrets, or exploratory probes are needed.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The node instance type preflight fails fast with one clear `::error::` line naming the type and reason when the type is not offered in every default-subnet availability zone, or when free-tier-only is enabled and the type is not free-tier eligible; otherwise it prints one success decision line. | 3, 4, 5, 6 | Phase 1 |
| Missing required inputs to the preflight fail with the standard exit 2 and `set <NAME>` message before any AWS work is attempted. | 1, 2 | Phase 1 |
| Terraform variable validation rejects values that do not look like EC2 instance type names and accepts valid names. | 8, 9 | Phase 2 |
| The EKS default node group has bounded create, update, and delete timeouts so Terraform fails cleanly instead of being killed. | 10 | Phase 2 |
| The setup and destroy jobs each have a 60-minute timeout, and setup resolves the node instance type and runs the preflight before Terraform plan. | 11, 12, 13, 14, 15 | Phase 3 |
| The new tests cover the preflight cases, Terraform validation, node-group timeouts, workflow step order and timeouts, and the corrected node instance type default expectation. | 7, 16, 17, 18 | Phase 1, 2, 3 |
| The existing tests still pass. | 19 | Phase 1–3 and final whole suite |

## Phase 1: Preflight node type script
<!-- phase: 1 -->
<!-- targets: scripts/preflight-node-type.sh, tests/test_eks_preflight.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py -->

**Goal:** `bash scripts/preflight-node-type.sh` validates required environment, checks default-subnet AZ offers and optional free-tier eligibility, and prints exactly one decision line.

**Changes:**
- `scripts/preflight-node-type.sh`: create a Bash script with `#!/usr/bin/env bash` and `set -euo pipefail`. Use this exact logic:

```bash
#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${AWS_REGION:-}" ]]; then
  echo "set AWS_REGION" >&2
  exit 2
fi

if [[ -z "${NODE_INSTANCE_TYPE:-}" ]]; then
  echo "set NODE_INSTANCE_TYPE" >&2
  exit 2
fi

default_azs_raw="$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].AvailabilityZone' --output text)"
read -r -a default_azs <<< "$default_azs_raw"

offered_azs_raw="$(aws ec2 describe-instance-type-offerings --location-type availability-zone --filters "Name=instance-type,Values=$NODE_INSTANCE_TYPE" --query 'InstanceTypeOfferings[].Location' --output text)"
read -r -a offered_azs <<< "$offered_azs_raw"

missing_azs=()
for az in "${default_azs[@]}"; do
  found=false
  for offered in "${offered_azs[@]}"; do
    if [[ "$offered" == "$az" ]]; then
      found=true
      break
    fi
  done
  if [[ "$found" == false ]]; then
    missing_azs+=("$az")
  fi
done

if (( ${#missing_azs[@]} > 0 )); then
  joined_missing="$(IFS=', '; echo "${missing_azs[*]}")"
  echo "::error::Instance type $NODE_INSTANCE_TYPE is not offered in availability zone(s): $joined_missing"
  exit 1
fi

if [[ "${FREE_TIER_ONLY:-true}" != "false" ]]; then
  eligibility="$(aws ec2 describe-instance-types --instance-types "$NODE_INSTANCE_TYPE" --query 'InstanceTypes[0].FreeTierEligible')"
  if [[ "$eligibility" != "True" ]]; then
    echo "::error::Instance type $NODE_INSTANCE_TYPE is not free-tier eligible (FreeTierEligible: $eligibility)"
    exit 1
  fi
  echo "Instance type $NODE_INSTANCE_TYPE is offered in every default-subnet availability zone and is free-tier eligible"
else
  echo "Instance type $NODE_INSTANCE_TYPE is offered in every default-subnet availability zone"
fi
```

- `tests/test_eks_preflight.py`: create with `from pathlib import Path`, `import os`, `import re`, `import subprocess`; `REPO_ROOT = Path(__file__).resolve().parents[1]`. Add helper:

```python
def run_preflight(
    tmp_path: Path,
    *,
    subnets: str = "A\tB",
    offerings: str = "A\tB",
    free_tier: str = "True",
    env: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess, list[str]]:
```

The helper writes a fake executable `tmp_path / "bin" / "aws"` that logs `$*` to `$FAKE_AWS_LOG` and responds to:
- `ec2 describe-subnets` with `$FAKE_SUBNETS`
- `ec2 describe-instance-type-offerings` with `$FAKE_OFFERINGS`
- `ec2 describe-instance-types` with `$FAKE_FREE_TIER`

It removes `AWS_REGION`, `NODE_INSTANCE_TYPE`, and `FREE_TIER_ONLY` from the inherited environment, applies `env`, prepends the fake `bin` to `PATH`, and runs `["bash", "scripts/preflight-node-type.sh"]` with `cwd=REPO_ROOT`, `text=True`, `capture_output=True`. It returns `(proc, aws_calls)` where `aws_calls` is the log split into lines.

**Definition of done:**
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_requires_aws_region`: run with `NODE_INSTANCE_TYPE=t3.medium` and no `AWS_REGION`; assert `returncode == 2`, `"set AWS_REGION" in proc.stderr`, and `aws_calls == []`. Proves spec behaviours 1, 2.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_requires_node_instance_type`: run with `AWS_REGION=eu-west-1` and no `NODE_INSTANCE_TYPE`; assert `returncode == 2`, `"set NODE_INSTANCE_TYPE" in proc.stderr`, and `aws_calls == []`. Proves spec behaviour 2.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_success_offered_and_free_tier_eligible`: run with `AWS_REGION=eu-west-1`, `NODE_INSTANCE_TYPE=t3.medium`, free tier unset; assert `returncode == 0`, `proc.stderr == ""`, `proc.stdout == "Instance type t3.medium is offered in every default-subnet availability zone and is free-tier eligible\n"`, and `any("describe-instance-types" in call for call in aws_calls)`. Proves spec behaviours 3, 16.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_skips_free_tier_check_when_disabled`: run with `FREE_TIER_ONLY=false`, `free_tier="False"`; assert `returncode == 0`, `proc.stdout == "Instance type t3.medium is offered in every default-subnet availability zone\n"`, and no `describe-instance-types` call. Proves spec behaviours 4, 16.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_rejects_not_free_tier_eligible`: run with `FREE_TIER_ONLY=true`, `free_tier="False"`; assert `returncode == 1`, `proc.stdout == "::error::Instance type t3.medium is not free-tier eligible (FreeTierEligible: False)\n"`, and no success line. Proves spec behaviours 5, 16.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_rejects_type_missing_in_one_zone`: run with `subnets="A\tB"`, `offerings="A"`; assert `returncode == 1`, `proc.stdout == "::error::Instance type t3.medium is not offered in availability zone(s): B\n"`, and no `describe-instance-types` call. Proves spec behaviours 6, 16.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_script_passes_bash_syntax_check`: run `subprocess.run(["bash", "-n", "scripts/preflight-node-type.sh"], cwd=REPO_ROOT, check=True)`. Proves spec behaviour 7.

**Verify:**
```bash
python -m pytest tests/test_eks_preflight.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Terraform node type validation and node-group timeouts
<!-- phase: 2 -->
<!-- targets: terraform/variables.tf, terraform/kubernetes-cluster.tf, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py -->

**Goal:** Terraform rejects malformed `node_instance_type` values, accepts valid EC2 instance type names, and the default node group has bounded create/update/delete timeouts.

**Changes:**
- `terraform/variables.tf`: keep the existing `node_instance_type` variable and its `default = "c7i-flex.large"`. Add this exact `validation` block inside the variable block:

```hcl
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]*\\.[a-z0-9]+$", var.node_instance_type))
    error_message = "node_instance_type must be a valid EC2 instance type name, for example c7i-flex.large."
  }
```

- `terraform/kubernetes-cluster.tf`: inside `resource "aws_eks_node_group" "default"`, add after the `update_config` block and before `depends_on`:

```hcl
  timeouts {
    create = "15m"
    update = "20m"
    delete = "15m"
  }
```

- `tests/test_gco_dev_platform.py`: in `test_terraform_node_instance_type_and_count_variables`, change the expected default from `"t3\.medium"` to `"c7i-flex\.large"`. The assertion becomes:

```python
assert re.search(r"type\s*=\s*string", instance) and re.search(r'default\s*=\s*"c7i-flex\.large"', instance)
```

- `tests/test_eks_preflight.py`: add helper `terraform_node_instance_type_block() -> str` that reads `terraform/variables.tf` and returns the body of `variable "node_instance_type"` using `re.search(r'variable "node_instance_type" \{(.*?)\n\}', text, re.S).group(1)`. Add tests described below.

**Definition of done:**
- [ ] `tests/test_eks_preflight.py`, test `test_terraform_node_instance_type_validation_regex`: extract the regex from the variable block with `re.search(r'regex\("([^"]+)"', block).group(1)`, convert HCL escaping with `pattern = source_pattern.replace("\\\\", "\\")`, then assert `re.fullmatch(pattern, value)` for `t3.medium`, `c7i-flex.large`, and `m7g.xlarge`, and `not re.fullmatch(pattern, value)` for `C7i-flex.large`, `t3`, `t3.medium.extra`, and `t3_medium`. Also assert `"validation {"` and `"error_message"` are in the block. Proves spec behaviours 8, 9, 17.
- [ ] `tests/test_eks_preflight.py`, test `test_eks_node_group_default_has_bounded_timeouts`: read `terraform/kubernetes-cluster.tf`, extract `resource "aws_eks_node_group" "default"` with `re.search(r'resource "aws_eks_node_group" "default" \{(.*?)\n\}', text, re.S)`, assert `re.search(r'timeouts\s*\{', block)`, and assert the block contains `create = "15m"`, `update = "20m"`, and `delete = "15m"`. Proves spec behaviours 10, 17.
- [ ] `tests/test_gco_dev_platform.py::test_terraform_node_instance_type_and_count_variables`: now expects `default = "c7i-flex.large"` and passes. Proves spec behaviour 18.

**Verify:**
```bash
python -m pytest tests/test_eks_preflight.py -v
python -m pytest tests/test_gco_dev_platform.py::test_terraform_node_instance_type_and_count_variables -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Workflow timeouts and setup preflight wiring
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_eks_preflight.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py -->

**Goal:** Setup and destroy jobs time out at 60 minutes, and setup resolves `NODE_INSTANCE_TYPE` then runs the preflight after `Terraform validate` and before `Terraform plan`.

**Changes:**
- `.github/workflows/deploy.yaml`:
  - In job `setup`, change `timeout-minutes: 40` to `timeout-minutes: 60`.
  - In job `destroy`, change `timeout-minutes: 45` to `timeout-minutes: 60`.
  - Insert this step immediately after the `Terraform validate` step and before the `Terraform plan` step:

```yaml
      - name: Resolve node instance type
        run: |
          NODE_INSTANCE_TYPE=$(echo 'var.node_instance_type' | terraform console)
          NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE%\"}"
          NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE#\"}"
          echo "NODE_INSTANCE_TYPE=$NODE_INSTANCE_TYPE" >> "$GITHUB_ENV"
```

  - Insert this step immediately after `Resolve node instance type` and before `Terraform plan`:

```yaml
      - name: Preflight node instance type
        run: bash ../scripts/preflight-node-type.sh
        env:
          FREE_TIER_ONLY: ${{ vars.FREE_TIER_ONLY || 'true' }}
```

  - Do not change the deploy job or the destroy step order.

- `tests/test_eks_preflight.py`: add helpers:

```python
def workflow_text() -> str:
    return read(".github/workflows/deploy.yaml")


def job_block(text: str, job: str) -> str:
    match = re.search(rf"^  {re.escape(job)}:\n(.*?)(?=^  [A-Za-z0-9_-]+:|\Z)", text, re.M | re.S)
    assert match is not None
    return match.group(0)


def step_block(text: str, name: str) -> str:
    match = re.search(rf"^      - name: {re.escape(name)}\n(.*?)(?=^      - name: |^  [A-Za-z0-9_-]+:|\Z)", text, re.M | re.S)
    assert match is not None
    return match.group(0)
```

**Definition of done:**
- [ ] `tests/test_eks_preflight.py`, test `test_setup_job_timeout_is_60`: assert `re.search(r"^    timeout-minutes: 60$", job_block(workflow_text(), "setup"), re.M)`. Proves spec behaviour 11.
- [ ] `tests/test_eks_preflight.py`, test `test_destroy_job_timeout_is_60`: assert `re.search(r"^    timeout-minutes: 60$", job_block(workflow_text(), "destroy"), re.M)`. Proves spec behaviour 12.
- [ ] `tests/test_eks_preflight.py`, test `test_setup_preflight_steps_run_before_terraform_plan`: build `order = ["Terraform validate", "Resolve node instance type", "Preflight node instance type", "Terraform plan"]`, map each name to `workflow_text().index(f"- name: {name}")`, and assert the positions are strictly increasing. Proves spec behaviour 13.
- [ ] `tests/test_eks_preflight.py`, test `test_resolve_node_instance_type_step_writes_github_env`: get `step_block(workflow_text(), "Resolve node instance type")`; assert it contains `echo 'var.node_instance_type' | terraform console`, `NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE%\\"}"`, `NODE_INSTANCE_TYPE="${NODE_INSTANCE_TYPE#\\"}"`, and `echo "NODE_INSTANCE_TYPE=$NODE_INSTANCE_TYPE" >> "$GITHUB_ENV"`. Proves spec behaviour 14.
- [ ] `tests/test_eks_preflight.py`, test `test_preflight_step_run_and_free_tier_env`: get `step_block(workflow_text(), "Preflight node instance type")`; assert `run: bash ../scripts/preflight-node-type.sh` and `FREE_TIER_ONLY: ${{ vars.FREE_TIER_ONLY || 'true' }}` are present. Proves spec behaviour 15.
- [ ] Existing workflow tests still pass: `tests/test_deploy_workflow.py` and `tests/test_gco_dev_sweep.py::test_destroy_job_has_gco_dev_step_between_existing_steps` plus `tests/test_gco_dev_sweep.py::test_destroy_gco_dev_step_has_exact_run_text`. Proves spec behaviour 19 for the touched workflow.

**Verify:**
```bash
python -m pytest tests/test_eks_preflight.py -v
python -m pytest tests/test_deploy_workflow.py -v
python -m pytest tests/test_gco_dev_sweep.py::test_destroy_job_has_gco_dev_step_between_existing_steps tests/test_gco_dev_sweep.py::test_destroy_gco_dev_step_has_exact_run_text -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The preflight parses AWS CLI text output by whitespace. The fake `aws` in Phase 1 proves the intended tab-separated shape; if real AWS output differs, Phase 1 tests would not catch it, but the script uses the exact command shapes from the approved facts.
- HCL escaping of the Terraform regex can be written incorrectly. Phase 2’s regex test extracts the pattern, unescapes `\\` to `\`, and checks every required valid/invalid value.
- YAML indentation or step insertion could put the preflight after plan or in the wrong job. Phase 3’s step-order and step-block tests, plus the existing deploy/destroy workflow tests, catch this.
- Updating `tests/test_gco_dev_platform.py` could miss the intended assertion. Phase 2 runs that exact test by node id.
- Adding setup steps could accidentally disturb destroy step order. Phase 3 runs the two destroy-step ordering tests from `tests/test_gco_dev_sweep.py`.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/011-resilient-eks-piece-1-fail-fast/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/011-resilient-eks-piece-1-fail-fast`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

