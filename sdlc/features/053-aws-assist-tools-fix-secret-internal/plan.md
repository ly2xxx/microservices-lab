<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tools-fix.md#fix,docs/aws-assist-tools-fix.md#facts-the-plan-must-not-guess@785a31c -->
## Approach
Make the smallest coherent change: give `aws-assist-tools` its own Secret written through `kubectl apply -f -`, derive a pod-template hash from that token, remove the load-balancer read and add a rollout wait, then make the Service ClusterIP with a NetworkPolicy, wire the AWS assist UI’s `ASSIST_TOOLS_URL`, update the README and `docs/settings.md`, and update/add offline pytest coverage so every behaviour is checked without network, secrets or a Kubernetes cluster.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The tools server's `INSPECTOR_TOKEN` comes from Secret `aws-assist-tools` key `inspector_token`, filled by the deploy from `LITELLM_MASTER_KEY`; an empty token is allowed, and a token change restarts the pod. | 1–10 | 1 |
| The tools Service is internal-only ClusterIP with port 80 to 8080 and the same selector, and a NetworkPolicy allows ingress only from AWS assist UI pods on TCP 8080; the README documents in-cluster or port-forward access rather than an NLB hostname. | 14–16 | 2 |
| The tools deploy waits for the Deployment rollout to complete, fails if the pod cannot start, no longer prints a load balancer hostname, and ends with the in-cluster MCP URL. | 11–13 | 1 |
| The AWS assist UI Deployment sets `ASSIST_TOOLS_URL` to the in-cluster tools MCP URL, and `docs/settings.md` records the `INSPECTOR_TOKEN` Secret source and that the manifest sets `ASSIST_TOOLS_URL`. | 17–19 | 3 |
| The formerly pinned tests no longer assert the removed LoadBalancer/NLB or old `pod-inspector` Secret wiring, and new offline tests cover the Secret, internal-only access, rollout wait, and UI/docs wiring. | 20–21 | 1, 2, 3 |
| The existing tests still pass. | 22 | 1–3; final verification runs the full suite |

## Phase 1: Own Secret and rollout wait
<!-- phase: 1 -->
<!-- targets: .github/workflows/deploy.yaml, aws-assist-tools/deploy/up.sh, aws-assist-tools/deploy/aws-assist-tools.yaml, tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_tools_fix.py -->
<!-- frozen: tests/test_aws_assist_companion_4_workflow.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_tutor_deploy.py -->

**Goal:** The tools deploy writes Secret `aws-assist-tools`, renders a token-derived pod annotation, waits for rollout, prints only the in-cluster MCP URL, and fails when rollout fails.

**Changes:**
- `.github/workflows/deploy.yaml`: in the existing `Deploy AWS assist tools` step, keep its position immediately after `Deploy AWS assist UI` and keep `run: aws-assist-tools/deploy/up.sh`; add:
  ```yaml
        env:
          INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}
  ```
- `aws-assist-tools/deploy/up.sh`: replace the body after the `AWS_ASSIST_TOOLS_IMAGE` check with exactly this behaviour:
  - `token="${INSPECTOR_TOKEN:-}"`
  - `token_b64="$(printf '%s' "${token}" | base64 | tr -d '\n')"`
  - `secret_sha256="$(printf '%s' "${token_b64}" | sha256sum | cut -c1-64)"`
  - Write this Secret through stdin, never through an argument:
    ```bash
    cat <<EOF | kubectl apply -f - >&2
    apiVersion: v1
    kind: Secret
    metadata:
      name: aws-assist-tools
      namespace: aws-assist
    type: Opaque
    data:
      inspector_token: "${token_b64}"
    EOF
    ```
  - Render the manifest with one `sed` replacing both placeholders:
    ```bash
    sed -e "s|__IMAGE__|${AWS_ASSIST_TOOLS_IMAGE}|g" \
        -e "s|__SECRET_SHA256__|${secret_sha256}|g" \
        "${manifest}" > "${tmp}"
    ```
  - Run `kubectl apply -f "${tmp}" >&2`.
  - Run `kubectl rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s >&2`.
  - Print exactly as the last stdout line:
    ```bash
    printf '%s\n' 'AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)'
    ```
  - Remove the `kubectl get service aws-assist-tools ...` call and any load-balancer hostname printing.
  - Keep `set -euo pipefail` and the `mktemp`/`trap 'rm -f "${tmp}"' EXIT` cleanup.
- `aws-assist-tools/deploy/aws-assist-tools.yaml`: in the Deployment pod template, add:
  ```yaml
      annotations:
        aws-assist-tools/secret-sha256: "__SECRET_SHA256__"
  ```
  Change env `INSPECTOR_TOKEN`’s `secretKeyRef` to `name: aws-assist-tools`, `key: inspector_token`. Keep env `ASSIST_UI_TOKEN` as `secretKeyRef: name: aws-assist-ui`, `key: token`. Do not change the Service in this phase; phase 2 removes its `type`.
- `tests/test_aws_assist_companion_4_deploy.py`: update `FAKE_KUBECTL` to support `apply -f -` by reading stdin to `/dev/null` and exiting 0, and support `rollout` by exiting `${FAKE_ROLLOUT_EXIT:-0}`. Keep the existing recording format used by `_calls(record)`. Update `test_manifest_contract()` to assert the new `aws-assist-tools` / `inspector_token` secretRef and the `aws-assist-tools/secret-sha256: "__SECRET_SHA256__"` annotation. Update `test_up_script_applies_replaced_manifest_and_prints_address(tmp_path)` to assert: `apply -f -` is called; a second `apply -f <rendered>` is called; `rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s` is called; no `get service` call occurs; last stdout line is `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)`; stdout/stderr does not contain the token or its base64 form.
- `tests/test_aws_assist_tools_fix.py`: create the offline module with stdlib + pytest only. Helpers:
  - `def _run_up(tmp_path: Path, token: str | None, rollout_exit: int = 0) -> tuple[subprocess.CompletedProcess[str], Path, Path]`
  - `def _calls(record: Path) -> list[list[str]]`
  - Fake `kubectl` executable script records each call as `---CALL---\n` followed by one argument per line; on `apply -f -` writes stdin to `stdin_dir / "apply-stdin.yaml"`; on `apply -f <path>` copies the path to `stdin_dir / ("applied-" + basename(path) + ".yaml")`; on `rollout` exits `FAKE_ROLLOUT_EXIT`; on `get` exits 42 with `unexpected get` on stderr. `_run_up` sets `AWS_ASSIST_TOOLS_IMAGE=registry.example/aws-assist-tools:test`, `INSPECTOR_TOKEN` only when `token is not None`, `PATH` with fake `kubectl` first, `RECORD`, `STDIN_DIR`, `FAKE_ROLLOUT_EXIT`, runs `subprocess.run(["bash", "aws-assist-tools/deploy/up.sh"], cwd=ROOT, env=env, text=True, capture_output=True, timeout=30, check=False)`. No background processes are left running; pytest `tmp_path` handles cleanup.

**Definition of done:**
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_workflow_tools_deploy_step_sets_inspector_token_from_litellm_master_key`: proves spec 1. Read `.github/workflows/deploy.yaml` as text, locate the `deploy` job block and the `Deploy AWS assist tools` step block, assert the step directly follows `Deploy AWS assist UI`, assert `aws-assist-tools/deploy/up.sh` is present, and assert the step contains `INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_manifest_inspector_token_secret_and_annotation`: proves spec 6–8. Read `aws-assist-tools/deploy/aws-assist-tools.yaml`, split documents on `\n---\n`, select the Deployment `aws-assist-tools`; assert env `INSPECTOR_TOKEN` uses `secretKeyRef.name: aws-assist-tools` and `secretKeyRef.key: inspector_token`; assert env `ASSIST_UI_TOKEN` still uses `secretKeyRef.name: aws-assist-ui` and `secretKeyRef.key: token`; assert pod template annotation `aws-assist-tools/secret-sha256: "__SECRET_SHA256__"`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_up_requires_image_and_accepts_empty_token`: proves spec 2–4. Run with no `AWS_ASSIST_TOOLS_IMAGE`: assert exit 1 and stderr contains `AWS_ASSIST_TOOLS_IMAGE`. Run with `AWS_ASSIST_TOOLS_IMAGE` and empty `INSPECTOR_TOKEN`: assert exit 0, and the captured Secret stdin contains `name: aws-assist-tools`, `namespace: aws-assist`, and `inspector_token: ""`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_up_applies_secret_through_stdin_and_never_prints_token`: proves spec 4–5, 9, 11, 13. Use token `tok-plan-123`; compute `token_b64 = base64.b64encode(token.encode()).decode()` and `secret_sha256 = hashlib.sha256(token_b64.encode()).hexdigest()`. Assert exit 0; Secret stdin contains `inspector_token: "<token_b64>"`; rendered applied manifest contains `image: registry.example/aws-assist-tools:test` and `aws-assist-tools/secret-sha256: "<secret_sha256>"`; calls include `["apply", "-f", "-"]` and `["rollout", "status", "deployment/aws-assist-tools", "-n", "aws-assist", "--timeout=180s"]`; no call starts with `get`; last stdout line is exactly `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)`; token and base64 token do not appear in stdout, stderr, or any recorded argument.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_up_rollout_status_failure_does_not_print_success`: proves spec 12. Run with `FAKE_ROLLOUT_EXIT=1`; assert return code is non-zero and stdout does not contain `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_secret_hash_annotation_changes_with_token`: proves spec 10. Run `_run_up` with two different non-empty tokens and assert the two rendered `aws-assist-tools/secret-sha256` annotation values differ; run twice with the same token and assert the annotation values match.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`: the updated pinned tests above pass, proving spec 20’s old `pod-inspector` Secret assertion is gone and the fake `kubectl` supports `-f -` and `rollout`.
- [ ] Observable check: `bash -n aws-assist-tools/deploy/up.sh` exits 0. No network, no Kubernetes, no real Secret values are used.

**Verify:**
```bash
bash -n aws-assist-tools/deploy/up.sh
python -m pytest tests/test_aws_assist_companion_4_deploy.py tests/test_aws_assist_tools_fix.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Internal-only Service and NetworkPolicy
<!-- phase: 2 -->
<!-- targets: aws-assist-tools/deploy/aws-assist-tools.yaml, aws-assist-tools/README.md, tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_tools_fix.py -->
<!-- frozen: .github/workflows/deploy.yaml, aws-assist-tools/deploy/up.sh, tests/test_aws_assist_companion_4_workflow.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_tutor_deploy.py -->

**Goal:** The tools Service is internal-only ClusterIP, a NetworkPolicy allows only AWS assist UI pods on TCP 8080, and the README documents in-cluster or port-forward access without an NLB hostname.

**Changes:**
- `aws-assist-tools/deploy/aws-assist-tools.yaml`: remove the Service `type: LoadBalancer` line and keep:
  ```yaml
  spec:
    selector:
      app: aws-assist-tools
    ports:
      - name: http
        port: 80
        targetPort: 8080
  ```
  After the Service document, append:
  ```yaml
  ---
  apiVersion: networking.k8s.io/v1
  kind: NetworkPolicy
  metadata:
    name: aws-assist-tools
    namespace: aws-assist
  spec:
    podSelector:
      matchLabels:
        app: aws-assist-tools
    policyTypes:
      - Ingress
    ingress:
      - from:
          - podSelector:
              matchLabels:
                app: aws-assist-ui
        ports:
          - protocol: TCP
            port: 8080
  ```
  Update the file comment to say the Service is internal-only and admins use `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`; remove the old load-balancer wording.
- `aws-assist-tools/README.md`: in the `## Running in the cluster` section, keep the in-cluster URL `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, keep `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, and keep `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`. Remove the `kubectl get service ... status.loadBalancer.ingress[0].hostname` block and any NLB-hostname text. Add a sentence that the server has no login of its own, so it is reachable only from AWS assist UI pods via the NetworkPolicy or from an admin’s port-forward.
- `tests/test_aws_assist_companion_4_deploy.py`: update `test_manifest_contract()` to assert the Service document has no `type:` field, still has selector `app: aws-assist-tools`, port `name: http`, `port: 80`, `targetPort: 8080`, and assert the NetworkPolicy document has the exact spec fields above. Update `test_readme_documents_cluster_access()` to assert the section contains the in-cluster URL, port-forward line, `claude mcp add` line, `NetworkPolicy`, `port-forward`, and a no-login statement, and that `"NLB"` is not in the README text. Do not change `FAKE_KUBECTL` further unless the existing fake still has an unused `get` branch; phase 1 already removed the deploy’s `get` call.
- `tests/test_aws_assist_tools_fix.py`: append phase 2 tests. Reuse the phase 1 document-splitting helper if useful; no new dependencies. All fixtures use `tmp_path` or read repository files; no process teardown is needed.

**Definition of done:**
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_service_is_internal_only_cluster_ip`: proves spec 14. Read `aws-assist-tools/deploy/aws-assist-tools.yaml`, select the Service `aws-assist-tools`, assert `"\n  type:" not in block`, assert `selector:\n    app: aws-assist-tools`, assert `- name: http\n      port: 80\n      targetPort: 8080`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_network_policy_allows_only_ui_pods_on_8080`: proves spec 15. Select the NetworkPolicy `aws-assist-tools`; assert `namespace: aws-assist`, `podSelector:\n    matchLabels:\n      app: aws-assist-tools`, `policyTypes:\n    - Ingress`, `from:\n        - podSelector:\n            matchLabels:\n              app: aws-assist-ui`, `ports:\n        - protocol: TCP\n          port: 8080`, and exactly one `- from:` entry.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_readme_documents_internal_access_and_port_forward`: proves spec 16. Read `aws-assist-tools/README.md`; take the text from `## Running in the cluster` to the next `##` heading; assert it contains `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`, `NetworkPolicy`, `port-forward`, and `no login`; assert `"NLB"` is not in the section.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`: the updated `test_manifest_contract()` and `test_readme_documents_cluster_access()` pass, proving spec 20’s old `type: LoadBalancer` and `"NLB" in text` assertions are gone.
- [ ] Observable check: no `kubectl get service` or `loadBalancer.ingress` string remains in `aws-assist-tools/deploy/up.sh` or `aws-assist-tools/README.md`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_4_deploy.py tests/test_aws_assist_tools_fix.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Wire the UI and settings documentation
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/aws-assist-ui.yaml, docs/settings.md, tests/test_aws_assist_tools_fix.py -->
<!-- frozen: .github/workflows/deploy.yaml, aws-assist-tools/deploy/up.sh, aws-assist-tools/deploy/aws-assist-tools.yaml, aws-assist-tools/README.md, tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_companion_4_workflow.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_tutor_deploy.py -->

**Goal:** The AWS assist UI Deployment points at the in-cluster tools MCP endpoint, and `docs/settings.md` documents the new Secret source and manifest-set UI setting.

**Changes:**
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: in the `aws-assist-ui` container env list, after the existing `TUTOR_DAILY_LIMIT` entry (`value: "50"`), add exactly:
  ```yaml
              - name: ASSIST_TOOLS_URL
                value: "http://aws-assist-tools.aws-assist.svc.cluster.local/mcp"
  ```
  Keep the existing indentation of sibling env entries.
- `docs/settings.md`: update the `INSPECTOR_TOKEN` row so it says the AWS assist tools server reads the value from Secret `aws-assist-tools`, key `inspector_token`, and the deploy sets it from `LITELLM_MASTER_KEY`. Update the `ASSIST_TOOLS_URL` row so it says the AWS assist UI manifest sets it. Do not add new action secrets or variables.
- `tests/test_aws_assist_tools_fix.py`: append phase 3 tests. Read repository files only; no subprocess, network, Kubernetes, or teardown beyond pytest `tmp_path` if a temporary file is used. No dependency changes.

**Definition of done:**
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_ui_deployment_sets_assist_tools_url_after_tutor_daily_limit`: proves spec 17. Read `aws-assist-ui/deploy/aws-assist-ui.yaml`, select Deployment `aws-assist-ui`, take its env text from `env:` to `readinessProbe:`, assert the regex `- name: TUTOR_DAILY_LIMIT\n\s+value: "50"\n\s+- name: ASSIST_TOOLS_URL\n\s+value: "http://aws-assist-tools\.aws-assist\.svc\.cluster\.local/mcp"`.
- [ ] `tests/test_aws_assist_tools_fix.py`, test `test_settings_docs_inspector_token_and_assist_tools_url_rows`: proves spec 18–19. Read `docs/settings.md`; find the line containing `INSPECTOR_TOKEN` and assert it contains `aws-assist-tools`, `inspector_token`, and `LITELLM_MASTER_KEY`; find the line containing `ASSIST_TOOLS_URL` and assert it contains `manifest` and indicates the manifest sets it, e.g. assert `"manifest"` and `"sets it"` are both present.
- [ ] `tests/test_aws_assist_ui_deploy.py` and `tests/test_aws_assist_ui_tutor_deploy.py` remain unchanged and pass, proving existing UI assertions still work with the new trailing env variable and docs text.
- [ ] Observable check: `grep -F 'ASSIST_TOOLS_URL' aws-assist-ui/deploy/aws-assist-ui.yaml docs/settings.md` finds the setting in both files. No network, no Kubernetes, no secrets.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_tutor_deploy.py tests/test_aws_assist_tools_fix.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The Secret token could leak through a command argument or stdout: phase 1 asserts the token and its base64 form are absent from arguments, stdout and stderr.
- An empty token could render as YAML `null` instead of an empty string: phase 1 asserts the Secret stdin contains `inspector_token: ""`.
- The pod annotation could fail to change when the token changes: phase 1’s `test_secret_hash_annotation_changes_with_token` compares rendered annotations for different and identical tokens.
- A failed rollout could still print success: phase 1 runs the script with `FAKE_ROLLOUT_EXIT=1` and asserts non-zero exit and no success URL.
- The Service could accidentally keep a load balancer: phase 2 asserts the Service block has no `type:` field and the README has no `NLB`.
- NetworkPolicy text parsing could miss a wrong field: phase 2 asserts the exact podSelector, ingress-from, protocol and port values.
- The UI env variable could be inserted in the wrong order or indentation: phase 3’s regex anchors it immediately after `TUTOR_DAILY_LIMIT`.
- Docs wording could drift from the required sources: phase 3 asserts the `INSPECTOR_TOKEN` row names Secret `aws-assist-tools`, key `inspector_token`, and `LITELLM_MASTER_KEY`, and the `ASSIST_TOOLS_URL` row says the manifest sets it.
- Existing pinned tests could still assert old behaviour: phase 1 updates the old `pod-inspector` Secret assertion and rollout fake; phase 2 removes the old LoadBalancer/NLB assertions.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/053-aws-assist-tools-fix-secret-internal/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/053-aws-assist-tools-fix-secret-internal`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

