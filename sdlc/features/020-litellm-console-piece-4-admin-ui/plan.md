<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-4@c08a9cf -->
## Approach
Add a rendered `litellm-ui` Service and NetworkPolicy template, extend `scripts/litellm-up.sh` to validate CIDRs, apply or delete the UI resources, wait for the NLB hostname, and report the console URL, then wire the same variable into both workflows, add the orphaned-NLB sweeper and destroy step, document the console, and prove every behaviour with pytest fakes for `kubectl` and `aws`.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With `LITELLM_UI_ALLOWED_CIDRS` set to comma-separated IPv4 CIDRs, `scripts/litellm-up.sh` applies Service `litellm-ui` as an NLB with `loadBalancerSourceRanges`, applies NetworkPolicy `litellm-ui` with one `ipBlock` per CIDR, waits up to 300 s, prints `LiteLLM console: http://<host>/ui`, and appends it to `$GITHUB_STEP_SUMMARY` when set. | 1, 2, 3, 6, 7 | Phase 1 |
| With an empty `LITELLM_UI_ALLOWED_CIDRS`, the script deletes Service and NetworkPolicy `litellm-ui`; with a malformed CIDR or `0.0.0.0/0`, it exits 2. | 4, 5 | Phase 1 |
| Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` pass `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`. | 8, 9 | Phase 2 |
| The destroy job runs `Sweep orphaned LiteLLM UI load balancer` immediately after `Sweep orphaned Kubernetes Classic ELBs`, and `scripts/sweep-litellm-ui-lb.sh` deletes NLBs tagged `kubernetes.io/service-name=llm/litellm-ui`. | 10, 11, 12, 13 | Phase 2 |
| README has a `## LiteLLM console` section documenting the variable, URL, admin login with the master key, what the UI shows, plain HTTP warning, and port-forward fallback. | 14, 15, 16, 17 | Phase 3 |
| `tests/test_litellm_ui.py` covers the UI manifest, script behaviour, workflow wiring, sweep step and README; the existing tests still pass. | 18, 19 | Phases 1–3 |
| The existing tests still pass. | 18 (regression) | Phases 1–3 |

## Phase 1: Render and apply the restricted UI, or delete it
<!-- phase: 1 -->
<!-- targets: kubernetes/litellm-ui.yaml, scripts/litellm-up.sh, tests/test_litellm_ui.py, tests/test_litellm_gateway.py, tests/test_litellm_db.py -->
<!-- frozen: kubernetes/litellm.yaml, kubernetes/litellm-db.yaml, kubernetes/storage-class.yaml, scripts/litellm-down.sh, scripts/sweep-ebs-volumes.sh, tests/test_litellm_storage.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py, tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py, tests/test_readme_personal_instances.py, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, README.md -->

**Goal:** Running `scripts/litellm-up.sh` with CIDRs applies the rendered NLB Service and NetworkPolicy and prints the console URL; with no CIDRs it deletes them; malformed or open CIDRs exit 2.

**Changes:**
- `kubernetes/litellm-ui.yaml`: create this two-document template exactly:
```yaml
apiVersion: v1
kind: Service
metadata:
  name: litellm-ui
  namespace: llm
  annotations:
    service.beta.kubernetes.io/aws-load-balancer-type: nlb
spec:
  type: LoadBalancer
  externalTrafficPolicy: Local
  selector:
    app: litellm
  ports:
    - name: http
      protocol: TCP
      port: 80
      targetPort: 4000
  loadBalancerSourceRanges:
    # __LITELLM_UI_SOURCE_RANGES__
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: litellm-ui
  namespace: llm
spec:
  podSelector:
    matchLabels:
      app: litellm
  policyTypes:
    - Ingress
  ingress:
    - from:
        # __LITELLM_UI_IP_BLOCKS__
      ports:
        - protocol: TCP
          port: 4000
```
- `scripts/litellm-up.sh`: keep all existing required-variable checks, manifest applies, rollouts, and healthcheck logic unchanged. Add optional `LITELLM_UI_ALLOWED_CIDRS` handling with these exact functions:
```bash
trim_cidr() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

parse_ui_cidrs() {
  local raw="${LITELLM_UI_ALLOWED_CIDRS:-}" item ip octet
  local -a parts octets
  UI_CIDRS=()
  if [ -z "${raw//[[:space:]]/}" ]; then
    return 0
  fi
  IFS=',' read -r -a parts <<< "$raw"
  for item in "${parts[@]}"; do
    item="$(trim_cidr "$item")"
    if [ -z "$item" ] || ! [[ "$item" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$ ]]; then
      echo "LITELLM_UI_ALLOWED_CIDRS must be comma-separated IPv4 CIDRs: $item" >&2
      exit 2
    fi
    if [ "$item" = "0.0.0.0/0" ]; then
      echo "LITELLM_UI_ALLOWED_CIDRS must not contain 0.0.0.0/0" >&2
      exit 2
    fi
    ip="${item%/*}"
    IFS='.' read -r -a octets <<< "$ip"
    for octet in "${octets[@]}"; do
      if ((10#$octet > 255)); then
        echo "LITELLM_UI_ALLOWED_CIDRS has an invalid IPv4 address: $item" >&2
        exit 2
      fi
    done
    UI_CIDRS+=("$item")
  done
}

render_ui_manifest() {
  local ranges="" blocks="" cidr
  for cidr in "${UI_CIDRS[@]}"; do
    ranges+="    - \"${cidr}\""$'\n'
    blocks+="        - ipBlock:"$'\n'"            cidr: \"${cidr}\""$'\n'
  done
  awk -v ranges="$ranges" -v blocks="$blocks" '
    /__LITELLM_UI_SOURCE_RANGES__/ { printf "%s", ranges; next }
    /__LITELLM_UI_IP_BLOCKS__/ { printf "%s", blocks; next }
    { print }
  ' kubernetes/litellm-ui.yaml
}

wait_for_ui_hostname() {
  local attempt host
  for attempt in $(seq 0 30); do
    if ! host="$(kubectl get service litellm-ui -n llm -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null)"; then
      echo "kubectl failed while reading service litellm-ui" >&2
      exit 1
    fi
    if [ -n "$host" ]; then
      printf '%s\n' "$host"
      return 0
    fi
    if [ "$attempt" -eq 30 ]; then
      break
    fi
    sleep 10
  done
  echo "Timed out after 300s waiting for litellm-ui hostname" >&2
  exit 1
}

apply_or_delete_ui() {
  local host line
  if [ "${#UI_CIDRS[@]}" -eq 0 ]; then
    kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found
    return 0
  fi
  render_ui_manifest | kubectl apply -f -
  host="$(wait_for_ui_hostname)"
  line="LiteLLM console: http://${host}/ui"
  printf '%s\n' "$line"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf '%s\n' "$line" >> "$GITHUB_STEP_SUMMARY"
  fi
}
```
Call `parse_ui_cidrs` once after the existing required-variable checks and before the first `kubectl` call. Call `apply_or_delete_ui` immediately after the existing LiteLLM healthcheck succeeds and its output contains `"db":"connected"`. Do not add positional parameters; do not print secret values.
- `tests/test_litellm_gateway.py`: update `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` from 12 expected `kubectl` calls to 13, appending the final call `["delete", "service,networkpolicy", "litellm-ui", "-n", "llm", "--ignore-not-found"]` after the healthcheck call.
- `tests/test_litellm_db.py`: update `test_script_orders_storage_database_and_litellm` so the final UI delete call is allowed after the healthcheck; keep the existing storage/database/LiteLLM order assertions unchanged.
- `tests/test_litellm_ui.py`: create the pytest module with helpers `_fake_kubectl(tmp_path)`, `_run_up(tmp_path, env, ui_hostname=None, fake_sleep=False)`, `_recorded_calls(record_dir)`, and `_ui_apply_stdin(calls)`. The fake `kubectl` records argv to `$RECORD_DIR/args-<n>.txt`, records stdin for any argv containing `-f -` to `$RECORD_DIR/stdin-<n>.yaml`, prints `{"status":"healthy","db":"connected"}` for `run litellm-healthcheck`, prints `$UI_HOSTNAME` for `get service litellm-ui -n llm -o jsonpath=...`, and exits 0 otherwise. Use `tmp_path` only; no background threads or servers.

**Definition of done:**
- [ ] `tests/test_litellm_ui.py`, test `test_ui_manifest_service_and_networkpolicy_render_from_cidrs`: run `scripts/litellm-up.sh` with `LITELLM_UI_ALLOWED_CIDRS=10.0.0.0/8, 192.168.1.0/24`; assert the recorded UI `apply -f -` stdin contains `kind: Service`, `name: litellm-ui`, `type: LoadBalancer`, `service.beta.kubernetes.io/aws-load-balancer-type: nlb`, `externalTrafficPolicy: Local`, `port: 80`, `targetPort: 4000`, both source ranges, `kind: NetworkPolicy`, `name: litellm-ui`, `app: litellm`, two `ipBlock` entries, and `port: 4000`. Proves behaviours 1, 2 and 3.
- [ ] `tests/test_litellm_ui.py`, test `test_script_deletes_ui_when_cidrs_unset_or_empty`: parametrize unset, `""`, and whitespace-only; assert `kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found` was recorded and no rendered UI apply occurred. Proves behaviour 4.
- [ ] `tests/test_litellm_ui.py`, test `test_script_rejects_malformed_or_open_cidrs`: parametrize `10.0.0.0`, `10.0.0.0/33`, `300.0.0.0/8`, `0.0.0.0/0`, and `10.0.0.0/8,,192.168.0.0/24`; assert return code 2 and no recorded `kubectl` call. Proves behaviour 5.
- [ ] `tests/test_litellm_ui.py`, test `test_script_prints_and_appends_console_line`: set `UI_HOSTNAME=abc.elb.amazonaws.com` and `GITHUB_STEP_SUMMARY` under `tmp_path`; assert stdout contains exactly `LiteLLM console: http://abc.elb.amazonaws.com/ui` and the summary file contains the same line. Proves behaviours 6 and 7.
- [ ] `tests/test_litellm_ui.py`, test `test_script_times_out_when_hostname_never_appears`: fake `kubectl` returns an empty hostname for `get service litellm-ui`, fake `sleep` is a no-op executable on `PATH`; assert return code 1, stderr contains `Timed out after 300s`, stdout has no console line, and 31 hostname lookups occurred. Proves the 300 s wait bound and failure path.
- [ ] `tests/test_litellm_ui.py`, test `test_script_passes_bash_syntax_check`: run `bash -n scripts/litellm-up.sh` and assert return code 0. Proves behaviour 19 for the changed script.
- [ ] Updated existing tests above pass, proving the added UI delete call does not break the LiteLLM gateway and database call-order contracts.

**Verify:**
```bash
python -m pytest tests/test_litellm_ui.py tests/test_litellm_gateway.py tests/test_litellm_db.py -v
bash -n scripts/litellm-up.sh
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Wire CIDRs into workflows and sweep orphaned UI NLBs
<!-- phase: 2 -->
<!-- targets: .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, scripts/sweep-litellm-ui-lb.sh, tests/test_litellm_ui.py -->
<!-- frozen: kubernetes/litellm-ui.yaml, scripts/litellm-up.sh, README.md, tests/test_litellm_gateway.py, tests/test_litellm_db.py, tests/test_litellm_storage.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py, tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py, tests/test_readme_personal_instances.py -->

**Goal:** Both workflows pass the UI CIDR variable, and the destroy job runs a new sweeper immediately after the Classic ELB sweeper, with the sweeper deleting only matching NLBs.

**Changes:**
- `.github/workflows/deploy.yaml`: in the env block of step `Deploy LiteLLM gateway`, add `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`. In the destroy job, insert this step immediately after `Sweep orphaned Kubernetes Classic ELBs`:
```yaml
      - name: Sweep orphaned LiteLLM UI load balancer
        run: bash scripts/sweep-litellm-ui-lb.sh
```
- `.github/workflows/gco-dev.yaml`: in the env block of step `Start or update gco dev instance with LiteLLM`, add `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`.
- `scripts/sweep-litellm-ui-lb.sh`: create executable Bash script:
```bash
#!/usr/bin/env bash
#
# Deletes NLBs tagged kubernetes.io/service-name=llm/litellm-ui.
set -euo pipefail

if [ -z "${AWS_REGION:-}" ]; then
  echo "set AWS_REGION" >&2
  exit 2
fi

load_balancers="$(aws elbv2 describe-load-balancers --region "${AWS_REGION}" --output json)"
arns="$(printf '%s\n' "${load_balancers}" | jq -r '(.LoadBalancers // [])[] | select(.Type == "network") | .LoadBalancerArn')"

while IFS= read -r arn; do
  [ -n "${arn}" ] || continue
  tags="$(aws elbv2 describe-tags --region "${AWS_REGION}" --resource-arns "${arn}" --output json)"
  if printf '%s\n' "${tags}" | jq -e --arg arn "${arn}" '.TagDescriptions[] | select(.ResourceArn == $arn) | .Tags[] | select(.Key == "kubernetes.io/service-name" and .Value == "llm/litellm-ui")' >/dev/null; then
    aws elbv2 delete-load-balancer --region "${AWS_REGION}" --load-balancer-arn "${arn}" >/dev/null
    printf 'Deleted NLB %s\n' "${arn}"
  fi
done <<< "${arns}"
```
- `tests/test_litellm_ui.py`: extend with `_fake_aws(tmp_path, load_balancers, tags, fail_on=None)`, `_workflow_text()`, `_job_block(text, job)`, `_step_names(block)`, and `_step_block(block, name)` helpers copied from the existing `tests/test_eks_cleanup.py` style. Fake `aws` records argv under `$RECORD_DIR`, prints the supplied JSON for `elbv2 describe-load-balancers` and `elbv2 describe-tags`, appends the ARN to `$RECORD_DIR/deletes.txt` for `elbv2 delete-load-balancer`, and exits 1 when a recorded call contains `FAIL_ON`.

**Definition of done:**
- [ ] `tests/test_litellm_ui.py`, test `test_sweep_requires_aws_region`: run the sweeper without `AWS_REGION`; assert return code 2 and no fake `aws` calls. Proves the sweeper’s documented required environment.
- [ ] `tests/test_litellm_ui.py`, test `test_sweep_deletes_each_matching_nlb`: fake AWS returns two network NLBs, both tagged `kubernetes.io/service-name=llm/litellm-ui`; assert return code 0, two `Deleted NLB` lines, and both ARNs in `deletes.txt`. Proves behaviour 12.
- [ ] `tests/test_litellm_ui.py`, test `test_sweep_does_not_delete_when_no_nlb_matches`: fake AWS returns a network NLB with no matching tag; assert return code 0 and `deletes.txt` is absent or empty. Proves behaviour 13.
- [ ] `tests/test_litellm_ui.py`, test `test_sweep_fails_when_aws_call_fails`: fake AWS exits 1 for `describe-load-balancers`; assert non-zero return code. Proves the AWS failure contract.
- [ ] `tests/test_litellm_ui.py`, test `test_deploy_workflow_passes_ui_cidrs` and test `test_gco_dev_workflow_passes_ui_cidrs`: assert the exact line `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` is inside the named step blocks. Proves behaviours 8 and 9.
- [ ] `tests/test_litellm_ui.py`, test `test_destroy_sweep_step_is_immediately_after_classic_elb_and_runs_script`: parse the `destroy` job, assert `Sweep orphaned LiteLLM UI load balancer` index is exactly one after `Sweep orphaned Kubernetes Classic ELBs`, and assert its run block contains `scripts/sweep-litellm-ui-lb.sh`. Proves behaviours 10 and 11.
- [ ] `tests/test_litellm_ui.py`, test `test_sweep_script_passes_bash_syntax_check`: run `bash -n scripts/sweep-litellm-ui-lb.sh` and assert return code 0. Proves behaviour 19 for the new script.

**Verify:**
```bash
python -m pytest tests/test_litellm_ui.py tests/test_eks_cleanup.py tests/test_deploy_workflow.py tests/test_gco_dev_workflow.py -v
bash -n scripts/sweep-litellm-ui-lb.sh
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Document the LiteLLM console
<!-- phase: 3 -->
<!-- targets: README.md, tests/test_litellm_ui.py -->
<!-- frozen: kubernetes/litellm-ui.yaml, scripts/litellm-up.sh, scripts/sweep-litellm-ui-lb.sh, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, tests/test_litellm_gateway.py, tests/test_litellm_db.py, tests/test_litellm_storage.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py, tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py, tests/test_readme_personal_instances.py -->

**Goal:** README documents how to reach and use the restricted LiteLLM console, including the fallback.

**Changes:**
- `README.md`: add a `## LiteLLM console` section after the `## Personal gco instances` section, before the next `## ` heading. It must contain these concrete points: set the repository variable `LITELLM_UI_ALLOWED_CIDRS` to comma-separated IPv4 CIDRs, empty removes the UI load balancer and NetworkPolicy, the printed URL is `http://<host>/ui`, log in as `admin` with the master key (`LITELLM_MASTER_KEY`), the console shows models, usage, and keys, the console is plain HTTP so keep the allowed CIDRs tight, and the fallback is `kubectl port-forward -n llm svc/litellm 4000:4000` then `http://localhost:4000/ui`.
- `tests/test_litellm_ui.py`: add `test_readme_litellm_console_section_documents_operator_details`, using `README.md.split("## LiteLLM console", 1)[1].split("\n## ", 1)[0]` to isolate the section and assert every required phrase from the changes above.

**Definition of done:**
- [ ] `tests/test_litellm_ui.py`, test `test_readme_litellm_console_section_documents_operator_details`: assert the section contains `LITELLM_UI_ALLOWED_CIDRS`, `http://<host>/ui`, `admin`, `LITELLM_MASTER_KEY`, `models`, `usage`, `keys`, `plain HTTP`, `tight`, `kubectl port-forward -n llm svc/litellm 4000:4000`, and `http://localhost:4000/ui`. Proves behaviours 14, 15, 16 and 17.
- [ ] Existing `tests/test_readme_personal_instances.py` still passes because the new heading does not remove or alter the Personal gco instances section.

**Verify:**
```bash
python -m pytest tests/test_litellm_ui.py tests/test_readme_personal_instances.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Adding the final UI delete call changes the exact LiteLLM `kubectl` count from 12 to 13 for the empty-CIDR path; Phase 1 updates `tests/test_litellm_gateway.py` and `tests/test_litellm_db.py`, and its Verify block runs both.
- The template comment placeholders must render to valid YAML list items; Phase 1’s rendered-stdin assertion catches indentation or replacement mistakes.
- Inserting the destroy step could break workflow-order tests; Phase 2’s Verify block runs `tests/test_eks_cleanup.py`, `tests/test_deploy_workflow.py`, and `tests/test_gco_dev_workflow.py`.
- The sweeper could issue deletes on the wrong AWS JSON shape; Phase 2’s fake-AWS tests assert the exact `describe-load-balancers`, `describe-tags`, and `delete-load-balancer` calls and no-delete path.
- The README section split logic depends on the next `## ` heading; Phase 3’s test isolates the section and also runs the existing Personal gco instances README test.

## Open questions
- Placeholder tokens are chosen internally as `__LITELLM_UI_SOURCE_RANGES__` and `__LITELLM_UI_IP_BLOCKS__`; they are not caller inputs.
- NetworkPolicy pod selector is assumed to be `app: litellm`, matching the LiteLLM Service and Deployment labels.
- The hostname timeout exit status is assumed to be `1`; the successful path exits `0`.
- The sweeper requires `AWS_REGION` and exits `2` when it is unset, matching the destroy job’s workflow-level `AWS_REGION`.
- The existing exact 12-call LiteLLM test is assumed to become 13 calls for the default empty-CIDR path, with the final call deleting `service,networkpolicy litellm-ui`.
- Workflow job and step names are taken from the approved facts: deploy step `Deploy LiteLLM gateway`, gco-dev step `Start or update gco dev instance with LiteLLM`, destroy job `destroy`, and existing step `Sweep orphaned Kubernetes Classic ELBs`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/020-litellm-console-piece-4-admin-ui/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/020-litellm-console-piece-4-admin-ui`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

