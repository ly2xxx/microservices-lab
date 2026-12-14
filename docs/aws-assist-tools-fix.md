# AWS assist tools: the Secret, internal-only access and the UI wiring

The tools server (`aws-assist-tools/`, deployed by `aws-assist-tools/deploy/up.sh` into namespace `aws-assist`)
never started after its first real deploy: its pod stays in `CreateContainerConfigError` because
`aws-assist-tools/deploy/aws-assist-tools.yaml` reads `INSPECTOR_TOKEN` from Secret `pod-inspector`, which lives in
namespace `pod-inspector` (a pod can only read Secrets in its own namespace). The deploy did not notice: `up.sh`
applies and prints a hostname without waiting for the rollout. Two more gaps sit behind it: the Service is
`type: LoadBalancer` although the MCP endpoint has no login of its own (it holds the AWS assist UI's and the pod
inspector's tokens), and the AWS assist UI is never given `ASSIST_TOOLS_URL`, so the tutor would never call it. This
fix closes all four, in at most four phases.

## Fix

**1. The tools server's own Secret** (`aws-assist-tools/deploy/up.sh`, `aws-assist-tools/deploy/aws-assist-tools.yaml`,
`.github/workflows/deploy.yaml`).
- The workflow step `Deploy AWS assist tools` gets `env: INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}` (the
  same value the pod inspector's login uses, `POD_INSPECTOR_TOKEN`); its `run:` line and position stay.
- `up.sh` keeps requiring `AWS_ASSIST_TOOLS_IMAGE` (exit 1 naming it). `INSPECTOR_TOKEN` may be empty (no login, as
  the pod inspector allows). It applies, through stdin (`kubectl apply -f -`, base64, never on a command line, never
  printed), Secret `aws-assist-tools` in namespace `aws-assist` with key `inspector_token`.
- The manifest's `INSPECTOR_TOKEN` reads `secretKeyRef: name: aws-assist-tools, key: inspector_token`;
  `ASSIST_UI_TOKEN` keeps Secret `aws-assist-ui` key `token` (same namespace).
- The pod template gets annotation `aws-assist-tools/secret-sha256: "__SECRET_SHA256__"`; `up.sh` replaces it with
  `printf '%s' "$token_b64" | sha256sum | cut -c1-64` in the same `sed` as `__IMAGE__`, so a new token restarts the
  pod (the pattern of `aws-assist-ui/deploy/up.sh`).

**2. Internal only** (`aws-assist-tools/deploy/aws-assist-tools.yaml`, `aws-assist-tools/README.md`).
- The Service `aws-assist-tools` has no `type:` (ClusterIP); port 80 → targetPort 8080 and its selector stay.
  Changing it removes the old load balancer.
- A `NetworkPolicy` `aws-assist-tools` (namespace `aws-assist`): `podSelector` `app: aws-assist-tools`,
  `policyTypes: [Ingress]`, ingress only `from` `podSelector` `app: aws-assist-ui` on TCP 8080. `kubectl
  port-forward` still works for an admin.
- The README's "Running in the cluster" keeps `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp` and the
  port-forward / `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp` lines, drops the NLB
  hostname text, and says the server is reachable only from the AWS assist UI's pods (NetworkPolicy) or a
  port-forward, because it has no login of its own.

**3. The deploy waits** (`aws-assist-tools/deploy/up.sh`).
- After the apply: `kubectl rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s`, so a pod
  that cannot start fails the Deploy instead of passing silently. It no longer reads or prints a load balancer
  hostname; its last line is `AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp
  (in-cluster only)`.

**4. The UI uses it** (`aws-assist-ui/deploy/aws-assist-ui.yaml`, `docs/settings.md`).
- The AWS assist UI container gets `- name: ASSIST_TOOLS_URL` / `value:
  "http://aws-assist-tools.aws-assist.svc.cluster.local/mcp"` after `TUTOR_DAILY_LIMIT`.
- `docs/settings.md`: the `INSPECTOR_TOKEN` row says the tools server reads it from Secret `aws-assist-tools` key
  `inspector_token` (the deploy sets it from `LITELLM_MASTER_KEY`); the `ASSIST_TOOLS_URL` row says the manifest sets
  it. No new action secret or variable.

## Facts the plan must not guess

- Pinned tests this fix changes, which the plan updates and must not freeze, all in
  `tests/test_aws_assist_companion_4_deploy.py`: `test_manifest_contract` (pins `type: LoadBalancer` and
  `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`), `test_up_script_applies_replaced_manifest_and_prints_address`
  (pins stdout `tools.example.com` and calls `apply -f` then `get service`), `test_readme_documents_cluster_access`
  (pins `"NLB" in text`). Its fake `kubectl` (`FAKE_KUBECTL`) copies the file after `-f` and answers `get` with a
  hostname; the file may be extended for stdin applies (`-f -`) and `rollout`. Every other test there and in
  `tests/test_aws_assist_companion_4_workflow.py` / `_docs.py`, `tests/test_aws_assist_ui_deploy.py` and
  `tests/test_aws_assist_ui_tutor_deploy.py` keeps passing unchanged (they check presence with regexes).
- `aws-assist-ui/deploy/aws-assist-ui.yaml`'s env list ends with `TUTOR_DAILY_LIMIT` (`value: "50"`); the UI reads
  `ASSIST_TOOLS_URL` already (`app.load_settings`, blank = no tools).
- `aws-assist-tools/server.py` reads `INSPECTOR_TOKEN` only when a pod-inspector tool runs (`_required`, an empty
  value names the variable in the tool's error), so an empty token is safe.
- New tests go in `tests/test_aws_assist_tools_fix.py`; no network, no Kubernetes; scripts run as `bash <script>`
  with fake `kubectl` on PATH, as the companion tests do. Tests never read git history.
