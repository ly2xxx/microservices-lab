<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tools-fix.md#fix,docs/aws-assist-tools-fix.md#facts-the-plan-must-not-guess@7896ac7 -->
## Summary
The AWS assist tools deploy now uses its own `aws-assist-tools` Secret for `INSPECTOR_TOKEN`, exposes the tools Service only inside the cluster with a `NetworkPolicy`, waits for rollout success before reporting success, and wires the AWS assist UI to the tools MCP URL. Operators get internal-only access by UI pods or admin port-forward, and the tests and docs describe the new Secret, internal-only Service, rollout wait and UI setting.

## Behaviour
1. Given `.github/workflows/deploy.yaml`, when the deploy job is read, then the step `Deploy AWS assist tools` directly follows `Deploy AWS assist UI`, still runs `aws-assist-tools/deploy/up.sh`, and contains `env: INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`.
2. Given `aws-assist-tools/deploy/up.sh`, when `AWS_ASSIST_TOOLS_IMAGE` is unset or empty, then the script exits 1 with an error naming `AWS_ASSIST_TOOLS_IMAGE`.
3. Given `aws-assist-tools/deploy/up.sh`, when `AWS_ASSIST_TOOLS_IMAGE` is set and `INSPECTOR_TOKEN` is unset or empty, then the script accepts the empty token and applies Secret `aws-assist-tools` in namespace `aws-assist` with an empty `data.inspector_token`.
4. Given `aws-assist-tools/deploy/up.sh` with a non-empty `INSPECTOR_TOKEN`, when it applies the Secret, then the `kubectl apply -f -` stdin contains Secret `aws-assist-tools` in namespace `aws-assist` with `data.inspector_token` equal to the base64 encoding of the token.
5. Given `aws-assist-tools/deploy/up.sh`, when it invokes `kubectl`, then neither the raw token nor its base64 form appears in any command-line argument or in stdout/stderr.
6. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when the Deployment is read, then env `INSPECTOR_TOKEN` uses `secretKeyRef.name: aws-assist-tools` and `secretKeyRef.key: inspector_token`.
7. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when the Deployment is read, then env `ASSIST_UI_TOKEN` keeps `secretKeyRef.name: aws-assist-ui` and `secretKeyRef.key: token`.
8. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when the Deployment pod template is read, then annotation `aws-assist-tools/secret-sha256` exists with placeholder `__SECRET_SHA256__`.
9. Given `aws-assist-tools/deploy/up.sh`, when it renders the manifest, then `__SECRET_SHA256__` is replaced by `printf '%s' "$token_b64" | sha256sum | cut -c1-64` in the same `sed` as `__IMAGE__`.
10. Given `aws-assist-tools/deploy/up.sh` with two different token values, when the manifest is rendered, then the `aws-assist-tools/secret-sha256` annotation values differ; with the same token, the values match.
11. Given `aws-assist-tools/deploy/up.sh`, when the manifest has been applied, then it runs `kubectl rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s` before printing success.
12. Given `aws-assist-tools/deploy/up.sh` and a fake `kubectl` whose rollout status fails, when the script runs, then it exits non-zero and does not print the success URL line.
13. Given `aws-assist-tools/deploy/up.sh` and a successful fake rollout, when the script runs, then its last stdout line is `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)`, and it does not call `kubectl get service aws-assist-tools` or print a load balancer hostname.
14. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when Service `aws-assist-tools` is read, then it has no `type` field, selector `app: aws-assist-tools`, and port `name: http`, `port: 80`, `targetPort: 8080`.
15. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when NetworkPolicy `aws-assist-tools` is read, then it is in namespace `aws-assist`, selects `app: aws-assist-tools`, has `policyTypes: [Ingress]`, and allows ingress only from pods selecting `app: aws-assist-ui` on TCP 8080.
16. Given `aws-assist-tools/README.md`, when the “Running in the cluster” section is read, then it keeps `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, the `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80` line, and `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`; it does not present an NLB hostname and says the server is reachable only from AWS assist UI pods via NetworkPolicy or a port-forward because it has no login of its own.
17. Given `aws-assist-ui/deploy/aws-assist-ui.yaml`, when the AWS assist UI container env list is read, then `ASSIST_TOOLS_URL` appears after `TUTOR_DAILY_LIMIT` with value `"http://aws-assist-tools.aws-assist.svc.cluster.local/mcp"`.
18. Given `docs/settings.md`, when the `INSPECTOR_TOKEN` row is read, then it says the tools server reads the value from Secret `aws-assist-tools` key `inspector_token` and that the deploy sets it from `LITELLM_MASTER_KEY`.
19. Given `docs/settings.md`, when the `ASSIST_TOOLS_URL` row is read, then it says the manifest sets it.
20. Given `tests/test_aws_assist_companion_4_deploy.py`, when inspected, then no test asserts `type: LoadBalancer`, `"NLB" in text`, or `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`, and the fake `kubectl` supports `-f -` stdin applies and `rollout`.
21. Given `tests/test_aws_assist_tools_fix.py`, when pytest collects it, then it contains offline tests covering the tools Secret and empty token, internal-only Service and NetworkPolicy, rollout wait/failure and final URL, and UI/docs wiring, without network access or a real Kubernetes cluster.
22. Given the full test suite, when run with no network access, no secrets, no Kubernetes and no manual steps, then all existing tests and the new tests pass.

## Interfaces

No Python function, method, route or JSON response in `aws-assist-tools/server.py` changes.

**`.github/workflows/deploy.yaml`**
- Step `Deploy AWS assist tools`: add `env.INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`. Its existing `run:` line and step position stay unchanged.

**`aws-assist-tools/deploy/up.sh`**
- Environment inputs: `AWS_ASSIST_TOOLS_IMAGE` (required; unset/empty exits 1 naming it) and `INSPECTOR_TOKEN` (string; may be empty).
- Writes Secret `aws-assist-tools` in namespace `aws-assist`, with `data.inspector_token` set to the base64 encoding of `INSPECTOR_TOKEN`, through `kubectl apply -f -`.
- Renders `aws-assist-tools/deploy/aws-assist-tools.yaml`, replacing `__IMAGE__` and `__SECRET_SHA256__` in one `sed`; `__SECRET_SHA256__` is `printf '%s' "$token_b64" | sha256sum | cut -c1-64`.
- Calls `kubectl rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s`.
- Final stdout line: `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)`.

**`aws-assist-tools/deploy/aws-assist-tools.yaml`**
- Deployment `aws-assist-tools`, namespace `aws-assist`: pod template annotation `aws-assist-tools/secret-sha256: "__SECRET_SHA256__"`; env `INSPECTOR_TOKEN` from `secretKeyRef` `aws-assist-tools` / `inspector_token`; env `ASSIST_UI_TOKEN` from `secretKeyRef` `aws-assist-ui` / `token`.
- Service `aws-assist-tools`, namespace `aws-assist`: no `type` field; selector `app: aws-assist-tools`; port `name: http`, `port: 80`, `targetPort: 8080`.
- NetworkPolicy `aws-assist-tools`, namespace `aws-assist`: `spec.podSelector.matchLabels.app: aws-assist-tools`; `spec.policyTypes: [Ingress]`; `spec.ingress[0].from[0].podSelector.matchLabels.app: aws-assist-ui`; `spec.ingress[0].ports[0].protocol: TCP`; `spec.ingress[0].ports[0].port: 8080`.

**`aws-assist-ui/deploy/aws-assist-ui.yaml`**
- AWS assist UI container env, after `TUTOR_DAILY_LIMIT`:
  - `name: ASSIST_TOOLS_URL`
  - `value: "http://aws-assist-tools.aws-assist.svc.cluster.local/mcp"`

**`aws-assist-tools/README.md`**
- Update “Running in the cluster” to keep the in-cluster URL, port-forward line and `claude mcp add` line, remove NLB-hostname text, and state access is only from AWS assist UI pods via NetworkPolicy or a port-forward because the server has no login.

**`docs/settings.md`**
- `INSPECTOR_TOKEN` row: the tools server reads it from Secret `aws-assist-tools` key `inspector_token`; the deploy sets it from `LITELLM_MASTER_KEY`.
- `ASSIST_TOOLS_URL` row: the manifest sets it.

**Tests**
- `tests/test_aws_assist_companion_4_deploy.py`: update existing `test_manifest_contract()`, `test_up_script_applies_replaced_manifest_and_prints_address(tmp_path)` and `test_readme_documents_cluster_access()`; extend the fake `kubectl` for `-f -` stdin applies and `rollout`.
- `tests/test_aws_assist_tools_fix.py`: new offline pytest module for the new behaviour; no network, no Kubernetes, and scripts run as `bash <script>` with fake `kubectl` on `PATH`.

## Out of scope
Adding a login to the tools server, changing its read-only tool behaviour, adding new GitHub Actions secrets or variables, changing AWS assist UI behaviour beyond the tools URL setting, and altering other components’ networking or deployment behaviour.

## Open questions
None
