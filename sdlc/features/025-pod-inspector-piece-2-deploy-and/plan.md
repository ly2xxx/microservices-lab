<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#done,docs/pod-inspector.md#piece-2@b5f0b60 -->
## Approach
Deliver piece 2 in four review-sized phases that each leave the repository consistent: first the operator documentation plus the `ALLOWED_USERS` allow-list entry so `docs/settings.md` describes the inspector before any manifest uses it; then the two Kubernetes manifests (private Deployment/Service/RBAC and the internet-facing public Service); then the three lifecycle scripts (`pod-inspector-up.sh`, `pod-inspector-down.sh`, and the `SERVICE_NAME`-aware sweep change) with their hermetic fake-`kubectl`/fake-`aws` tests; and finally the workflow wiring that inserts the deploy, delete and sweep steps in their required positions. Every phase adds its tests to a single new `tests/test_pod_inspector_deploy.py` and runs its own Verify block, so the manifests exist before the scripts that render them, the scripts exist before the workflow that calls them, and the existing tests that pin workflow order (`tests/test_deploy_workflow.py`, `tests/test_litellm_ui.py`, tests/test_eks_cleanup.py`) are never modified.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The deploy workflow installs the pod inspector directly after `Install AWS Load Balancer Controller`, using the existing `LITELLM_MASTER_KEY` as the inspector token and the existing `DEPLOY_PROFILE`, with no new GitHub secret or variable. | 18 | 4 |
| With `dev` and a token, the install applies the inspector resources, waits for rollout and the public hostname, prints the inspector URL and the public-exposure warning; with `production` or no token, it deletes the public service and prints the port-forward command with the reason. | 2, 3, 4, 5, 6, 7, 8, 9, 16 | 2, 3 |
| The inspector's RBAC grants only `get`/`list` on namespaces and pods and `get` on pod logs; its deployment runs non-root with a read-only root filesystem, health probes, a rendered app checksum, and no call or output contains the token. | 10, 11, 12, 13, 14, 15 | 2, 3 |
| The destroy workflow deletes the inspector namespace and cluster-scoped RBAC after the LiteLLM delete, and sweeps its load balancer after the LiteLLM UI sweep, with the sweep honoring `SERVICE_NAME` while still defaulting to `llm/litellm-ui`. | 17, 19, 20, 21, 22, 23 | 3, 4 |
| The piece's tests pass for the profile check, apply order and output, production/no-token behavior, checksum rendering, secret non-disclosure, destroy calls, workflow positions/env/`if:`, sweep selection, RBAC verbs and `bash -n`; the README and settings reference document the inspector and its environment. | 1–27 | 1, 2, 3, 4 |
| The existing tests still pass. | 28 | 1, 2, 3, 4 |

## Phase 1: Inspector documentation and settings allow-list
<!-- phase: 1 -->
<!-- targets: README.md, docs/settings.md, tests/test_settings_doc.py, tests/test_pod_inspector_deploy.py -->
<!-- frozen: .github/workflows/deploy.yaml, kubernetes/deploy.yaml, kubernetes/litellm-ui.yaml, scripts/sweep-litellm-ui-lb.sh, tests/test_pod_inspector_app.py, tests/test_litellm_ui.py, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_readme_personal_instances.py -->

**Goal:** A reviewer can read `README.md` and `docs/settings.md` and learn what the pod inspector is, how to reach it in each profile, and which environment variables it reads; `tests/test_settings_doc.py` accepts `pod-inspector` as a valid `Used by` user.

**Changes:**
- `README.md`: insert a new `## Pod inspector` section immediately after the existing `## S3 outage demo` section. The section body must contain: a one-sentence description that the inspector is a read-only web page for browsing pods and pod logs, the sentence that in `dev` with `LITELLM_MASTER_KEY` set the deploy workflow exposes it through an internet-facing NLB and prints the URL, the sentence that login uses any user name and `LITELLM_MASTER_KEY` as the password, the fenced shell block `kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80`, the local-run command `python3 pod-inspector/app.py` and URL `http://127.0.0.1:8080/`, and the link `[pod-inspector/README.md](pod-inspector/README.md)`.
- `docs/settings.md`:
  - In the row whose `Name` is `LITELLM_MASTER_KEY`, change the `Used by` cell from `deploy, litellm, gco-dev` to `deploy, litellm, gco-dev, pod-inspector`.
  - In the row whose `Name` is `DEPLOY_PROFILE`, change the `Used by` cell from `deploy, litellm, gco-dev` to `deploy, litellm, gco-dev, pod-inspector`.
  - In the row whose `Name` is `PORT` (in the `Service environment` table), append `, pod-inspector` to the existing `Used by` cell.
  - In the `Service environment` table add four rows, in the existing five-column `Name | Required | Default | Used by | What it does` format, in this order:
    - `INSPECTOR_TOKEN` | `no` | `(none)` | `pod-inspector` | `Login password for the pod inspector; the deploy workflow sets it from LITELLM_MASTER_KEY.`
    - `K8S_API_URL` | `no` | `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT` | `pod-inspector` | `Kubernetes API base URL for the pod inspector.`
    - `K8S_TOKEN_FILE` | `no` | `/var/run/secrets/kubernetes.io/serviceaccount/token` | `pod-inspector` | `Service-account token file for the Kubernetes API.`
    - `K8S_CA_FILE` | `no` | `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt` | `pod-inspector` | `Service-account CA file for the Kubernetes API.`
- `tests/test_settings_doc.py`: add `"pod-inspector"` to the `ALLOWED_USERS` set (the set currently holds `"infrastructure", "deploy", "video-streaming", "s3-storage", "db", "litellm", "gco-dev", "sdlc"`); no other change to this file.
- `tests/test_pod_inspector_deploy.py` (new): module with the helpers and the three tests below. It imports `pathlib`, `re`, `pytest` only (no PyYAML in this phase). Define `ROOT = pathlib.Path(__file__).resolve().parents[1]`, `def _row(text: str, name: str) -> str:` returning the first line matching `r"^\|\s*`?" + re.escape(name) + r"`?\s*\|"` and raising `AssertionError` otherwise.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_readme_has_pod_inspector_section`: reads `ROOT / "README.md"`, asserts `"## Pod inspector"` is present, and that the text contains each of `"kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80"`, `"LITELLM_MASTER_KEY"`, `"http://127.0.0.1:8080/"`, `"python3 pod-inspector/app.py"`, `"pod-inspector/README.md"`, and `"internet-facing"`. Proves spec 25.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_settings_doc_documents_pod_inspector`: reads `ROOT / "docs" / "settings.md"`, asserts `"pod-inspector"` appears in `_row(doc, "LITELLM_MASTER_KEY")`, `_row(doc, "DEPLOY_PROFILE")` and `_row(doc, "PORT")`, and that `_row` finds a line for each of `"INSPECTOR_TOKEN"`, `"K8S_API_URL"`, `"K8S_TOKEN_FILE"`, `"K8S_CA_FILE"`. Proves spec 26.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_settings_doc_allows_pod_inspector_user`: reads `ROOT / "tests" / "test_settings_doc.py"`, asserts `'"pod-inspector"'` is present. Proves spec 27.
- [ ] `tests/test_settings_doc.py` passes with the new `ALLOWED_USERS` entry and the four new `Service environment` rows.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Kubernetes manifests
<!-- phase: 2 -->
<!-- targets: kubernetes/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, tests/test_pod_inspector_deploy.py -->
<!-- frozen: README.md, docs/settings.md, tests/test_settings_doc.py, .github/workflows/deploy.yaml, scripts/sweep-litellm-ui-lb.sh, tests/test_pod_inspector_app.py, tests/test_litellm_ui.py, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_readme_personal_instances.py -->

**Goal:** The two manifests describe exactly the read-only inspector the spec names, and a reviewer can check RBAC verbs, security context, resources and Service shapes without reading code.

**Changes:**
- `kubernetes/pod-inspector.yaml` (new): multi-document YAML with, in this order:
  - `Namespace` `pod-inspector`.
  - `ServiceAccount` `pod-inspector` in namespace `pod-inspector`.
  - `ClusterRole` `pod-inspector` with exactly two rules: `{apiGroups: [""], resources: ["namespaces", "pods"], verbs: ["get", "list"]}` and `{apiGroups: [""], resources: ["pods/log"], verbs: ["get"]}`.
  - `ClusterRoleBinding` `pod-inspector`: `roleRef.apiGroup: rbac.authorization.k8s.io`, `roleRef.kind: ClusterRole`, `roleRef.name: pod-inspector`; `subjects: [{kind: ServiceAccount, name: pod-inspector, namespace: pod-inspector}]`.
  - `Deployment` `pod-inspector` in namespace `pod-inspector`:
    - `replicas: 1`, `selector.matchLabels.app: pod-inspector`, `template.metadata.labels.app: pod-inspector`, `template.metadata.annotations["pod-inspector/app-checksum"]: "__APP_CHECKSUM__"`.
    - `template.spec.serviceAccountName: pod-inspector`; `template.spec.securityContext: {runAsNonRoot: true, runAsUser: 65534}`.
    - One container named `pod-inspector`: `image: python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e`, `command: ["python", "-B", "/app/app.py"]`, `ports: [{containerPort: 8080}]`, `env: [{name: INSPECTOR_TOKEN, valueFrom: {secretKeyRef: {name: pod-inspector, key: token}}}]`, `volumeMounts: [{name: app, mountPath: /app, readOnly: true}]`, readiness and liveness probes `httpGet {path: /healthz, port: 8080}`, `securityContext: {readOnlyRootFilesystem: true, allowPrivilegeEscalation: false, capabilities: {drop: ["ALL"]}}`, `resources: {requests: {cpu: 25m, memory: 48Mi}, limits: {memory: 128Mi}}`.
    - `volumes: [{name: app, configMap: {name: pod-inspector-app}}]`.
  - `Service` `pod-inspector` in namespace `pod-inspector`: `type: ClusterIP`, `selector: {app: pod-inspector}`, `ports: [{port: 80, targetPort: 8080}]`.
- `kubernetes/pod-inspector-public.yaml` (new): a single `Service` `pod-inspector-public` in namespace `pod-inspector`, `type: LoadBalancer`, `selector: {app: pod-inspector}`, `ports: [{port: 80, targetPort: 8080}]`, `metadata.annotations` with `service.beta.kubernetes.io/aws-load-balancer-type: nlb` and `service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing`.
- `tests/test_pod_inspector_deploy.py`: add `import yaml` at the top (assumed available, see Open questions) and the helper `def _manifest(name: str) -> list[dict]:` returning `[d for d in yaml.safe_load_all((ROOT / "kubernetes" / name).read_text()) if d]`, plus `def _find(docs, kind, name=None) -> dict:`. Append the six tests below.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_manifest_has_expected_resources`: `_manifest("pod-inspector.yaml")` yields docs whose `(kind, metadata.name)` pairs include `("Namespace", "pod-inspector")`, `("ServiceAccount", "pod-inspector")`, `("ClusterRole", "pod-inspector")`, `("ClusterRoleBinding", "pod-inspector")`, `("Deployment", "pod-inspector")`, `("Service", "pod-inspector")`. Proves the Interfaces section of `kubernetes/pod-inspector.yaml`.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_clusterrole_grants_only_get_and_list`: for `ClusterRole/pod-inspector`, flatten each rule to `(tuple(apiGroups), tuple(resources), tuple(sorted(verbs)))` and assert the resulting set equals `{(("",), ("namespaces", "pods"), ("get", "list")), (("",), ("pods/log", ("get",)))}`-equivalent set exactly, i.e. only `get`/`list` on `namespaces`/`pods` and only `get` on `pods/log`. Proves spec 12.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_deployment_spec`: asserts for `Deployment/pod-inspector`: `replicas == 1`; `selector.matchLabels == {"app": "pod-inspector"}`; `template.metadata.labels == {"app": "pod-inspector"}`; `template.metadata.annotations["pod-inspector/app-checksum"] == "__APP_CHECKSUM__"`; `template.spec.serviceAccountName == "pod-inspector"`; the single container has the exact image, `command == ["python", "-B", "/app/app.py"]`, a container port `8080`, an `env` entry `INSPECTOR_TOKEN` whose `valueFrom.secretKeyRef == {"name": "pod-inspector", "key": "token"}`, a `volumeMounts` entry `{name: "app", mountPath: "/app", readOnly: true}`, readiness and liveness `httpGet == {"path": "/healthz", "port": 8080}`, `volumes == [{name: "app", configMap: {name: "pod-inspector-app"}}]`. Proves spec 13.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_deployment_security_and_resources`: asserts pod `securityContext` contains `runAsNonRoot is True` and `runAsUser == 65534`; container `securityContext` contains `readOnlyRootFilesystem is True`, `allowPrivilegeEscalation is False`, `capabilities.drop == ["ALL"]`; `resources.requests == {"cpu": "25m", "memory": "48Mi"}`; `resources.limits == {"memory": "128Mi"}`; pod annotation `pod-inspector/app-checksum` is `"__APP_CHECKSUM__"`. Proves spec 14.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_clusterip_service`: asserts `Service/pod-inspector` has `type == "ClusterIP"`, `selector == {"app": "pod-inspector"}`, one port with `port == 80` and `targetPort == 8080`. Proves spec 15.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_public_service_manifest`: parses `kubernetes/pod-inspector-public.yaml`, asserts a single `Service` `pod-inspector-public` in namespace `pod-inspector`, `type == "LoadBalancer"`, `selector == {"app": "pod-inspector"}`, `ports[0]["port"] == 80`, `ports[0]["targetPort"] == 8080`, annotations `service.beta.kubernetes.io/aws-load-balancer-type == "nlb"` and `service.beta.kubernetes.io/aws-load-balancer-scheme == "internet-facing"`. Proves spec 16.
- [ ] `bash -n` is not required by this phase, but `python -m pytest tests/test_pod_inspector_deploy.py -v` must collect the phase 1 tests as well and keep them green (docs unchanged in this phase).

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Lifecycle scripts and `SERVICE_NAME`-aware sweep
<!-- phase: 3 -->
<!-- targets: scripts/pod-inspector-up.sh, scripts/pod-inspector-down.sh, scripts/sweep-litellm-ui-lb.sh, tests/test_pod_inspector_deploy.py -->
<!-- frozen: README.md, docs/settings.md, tests/test_settings_doc.py, kubernetes/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, .github/workflows/deploy.yaml, tests/test_pod_inspector_app.py, tests/test_litellm_ui.py, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_readme_personal_instances.py -->

**Goal:** Running `scripts/pod-inspector-up.sh` under each profile/token combination produces the exact `kubectl` calls and stdout the spec names (with the rendered checksum) without ever leaking the token, and running `scripts/pod-inspector-down.sh` produces the three delete calls in order; the sweep script deletes only the NLB tagged `${SERVICE_NAME:-llm/litellm-ui}`.

**Changes:**
- `scripts/pod-inspector-up.sh` (new, `#!/usr/bin/env bash`, `set -euo pipefail`), doing exactly:
  1. `DEPLOY_PROFILE="${DEPLOY_PROFILE:-}"`, `POD_INSPECTOR_TOKEN="${POD_INSPECTOR_TOKEN:-}"`. A `case "$DEPLOY_PROFILE" in ""|dev|production) ;; *) echo "Invalid DEPLOY_PROFILE: '$DEPLOY_PROFILE'" >&2; exit 2;; esac` runs before any `kubectl` call.
  2. `kubectl apply -f - <<'EOF'` with `apiVersion: v1`, `kind: Namespace`, `metadata.name: pod-inspector` to create the namespace.
  3. Apply ConfigMap `pod-inspector-app` (keys `app.py`, `index.html`, values from `pod-inspector/app.py` and `pod-inspector/index.html` via `sed 's/^/    /'` into `data: {app.py: |, index.html: |}`) and Secret `pod-inspector` (`type: Opaque`, `data.token: <base64 of $POD_INSPECTOR_TOKEN>` computed with `token_b64=$(printf '%s' "$POD_INSPECTOR_TOKEN" | base64 | tr -d '\n')`) as **one** `kubectl apply -f -` fed by a `{ printf ...; sed ...; printf -- '---\n'; printf '...token: %s\n' "$token_b64"; }` block, so no kubectl argument contains the token.
  4. `app_checksum=$(cat pod-inspector/app.py pod-inspector/index.html | sha256sum | awk '{print $1}')` and `sed "s/__APP_CHECKSUM__/$app_checksum/g" kubernetes/pod-inspector.yaml | kubectl apply -f -`.
  5. `kubectl rollout status deployment/pod-inspector -n pod-inspector --timeout=180s`.
  6. Set `public=true` iff `[ -z "$DEPLOY_PROFILE" ] || [ "$DEPLOY_PROFILE" = "dev" ]` and `[ -n "$POD_INSPECTOR_TOKEN" ]`. If `public`, run `kubectl apply -f kubernetes/pod-inspector-public.yaml`, poll `for _ in $(seq 1 30)` with `host=$(kubectl get service pod-inspector-public -n pod-inspector -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)`, `if [ -n "$host" ]; then break; fi`, `sleep 10`; error to stderr and `exit 1` if `host` stays empty; print `Pod inspector: http://$host/ (log in with any user name and LITELLM_MASTER_KEY)`; if `GITHUB_STEP_SUMMARY` is non-empty append the same line with `>>`; print `::warning title=Pod inspector is public::The pod inspector is open to the internet over plain HTTP behind the LiteLLM master key.`; `exit 0`.
  7. Otherwise run `kubectl delete service pod-inspector-public -n pod-inspector --ignore-not-found`, then `echo "Pod inspector: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80"`, then `if [ "$DEPLOY_PROFILE" = "production" ]; then echo "Reason: DEPLOY_PROFILE is production."; else echo "Reason: no token is set."; fi`.
  - Use `if` statements, never `cond && action`, for every conditional step so `set -e` is never tripped by a false test.
- `scripts/pod-inspector-down.sh` (new, `#!/usr/bin/env bash`, `set -euo pipefail`): exactly three calls, in this order: `kubectl delete namespace pod-inspector --ignore-not-found --wait=true --timeout=300s`, `kubectl delete clusterrole pod-inspector --ignore-not-found`, `kubectl delete clusterrolebinding pod-inspector --ignore-not-found`.
- `scripts/sweep-litellm-ui-lb.sh`: inside the existing tag-matching logic (the place that currently compares each NLB's `kubernetes.io/service-name` tag to the literal `llm/litellm-ui`), replace every literal comparison/write of `llm/litellm-ui` with `${SERVICE_NAME:-llm/litellm-ui}`. Do not otherwise change `AWS_REGION` handling or the `aws elbv2 describe-load-balancers` / `describe-tags` / `delete-load-balancer` flow.
- `tests/test_pod_inspector_deploy.py`: add `import json`, `import os`, `import subprocess`, `import sys`, helpers `_write_executable(path, text)` (`write_text` + `chmod(0o755)`), `_run_up(tmp_path, env_overrides, hostname="inspector.example")` that creates `tmp_path/bin/kubectl`, `tmp_path/bin/sleep` and `tmp_path/record`, sets `PATH` to `bin` plus the inherited `PATH`, clears `DEPLOY_PROFILE`/`POD_INSPECTOR_TOKEN`/`GITHUB_STEP_SUMMARY` unless present in `env_overrides`, runs `subprocess.run(["bash", "scripts/pod-inspector-up.sh"], cwd=ROOT, env=env, capture_output=True, text=True)`, and returns `(proc, record_dir)`; `_calls(record_dir)` returns `list[dict]` of `{"args": list[str], "stdin": str}` sorted by `int(path.stem)`; `_setup_fake_aws(tmp_path, tags_by_arn)` writes a Python `aws` shim to `tmp_path/aws-bin/aws` reading state from `tmp_path/aws-state.json` (shape `{"arns": list[str], "tags": {arn: [{"Key": "kubernetes.io/service-name", "Value": value}]}}`) and writing deleted ARNs one per line to `tmp_path/aws-deletes.txt`, and returns `(env, deletes_file)`. The fake `kubectl` writes `"$@"` to `$RECORD/<n>.args` with `n=$(find "$RECORD" -maxdepth 1 -name '*.args' -type f | wc -l)`, writes stdin to `$RECORD/<n>.stdin` when any argument equals `-`, and for `"$*"` beginning `get service pod-inspector-public` echoes the configured hostname (so the poll breaks before `sleep`). The fake `sleep` exits 0.
  Append the twelve tests below.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_invalid_profile_exits_2_without_kubectl`: `_run_up(tmp_path, {"DEPLOY_PROFILE": "staging", "POD_INSPECTOR_TOKEN": "x"})` returns exit status 2 and `_calls(record) == []`. Proves spec 1.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_empty_profile_with_token_applies_public_service`: `_run_up(tmp_path, {"POD_INSPECTOR_TOKEN": "tok"})` exits 0 and some recorded call has `args[:2] == ["apply", "-f"]` and `"pod-inspector-public" in args[2]`. Proves spec 2.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_dev_with_token_applies_in_order`: for `{"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"}`, walk `_calls` in order and build a list by: `args[:2] == ["rollout", "status"]` → `"rollout"`; `"pod-inspector-public" in " ".join(args)` → `"public"`; `"kind: Deployment" in stdin` → `"manifest"`; `"kind: ConfigMap" in stdin` → `"configmap-secret"`; `"kind: Namespace" in stdin` → `"namespace"`. Assert the list equals `["namespace", "configmap-secret", "manifest", "rollout", "public"]`. Proves spec 3.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_dev_with_token_prints_url_and_warning`: `proc.stdout` contains the exact line `Pod inspector: http://inspector.example/ (log in with any user name and LITELLM_MASTER_KEY)` and some line starts with `::warning title=Pod inspector is public::`. Proves specs 4 and 6.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_dev_with_token_appends_url_to_step_summary`: pass `GITHUB_STEP_SUMMARY=str(tmp_path / "summary.md")` (pre-created empty), assert the file contains the same `Pod inspector: http://inspector.example/ ...` line. Proves spec 5.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_production_with_token_prints_port_forward_with_reason`: with `{"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "tok"}`, some recorded call has `args[:2] == ["delete", "service"]`, `"pod-inspector-public" in args`, and `"--ignore-not-found" in args`; `proc.stdout` contains `Pod inspector: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80` and `production`. Proves spec 7.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_dev_without_token_prints_port_forward_with_reason`: with `{"DEPLOY_PROFILE": "dev"}`, the delete-service call is present, the port-forward line is present, and `proc.stdout` contains `no token is set`. Proves spec 8.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_production_and_no_token_do_not_apply_public_service_or_read_hostname`: parametrized over `[{"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "tok"}, {"DEPLOY_PROFILE": "dev"}]`; for each, no recorded call has `args[:2] == ["apply", "-f"]` with `args[2]` containing `pod-inspector-public`, and no recorded call has `args[:3] == ["get", "service", "pod-inspector-public"]`. Proves spec 9.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_never_leaks_token_in_args_stdout_stderr_or_summary`: parametrized over `[{"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "SENTINEL-TOKEN-123"}, {"DEPLOY_PROFILE": "production", "POD_INSPECTOR_TOKEN": "SENTINEL-TOKEN-123"}, {"POD_INSPECTOR_TOKEN": "SENTINEL-TOKEN-123"}]` with `GITHUB_STEP_SUMMARY` set; assert `"SENTINEL-TOKEN-123"` is not in `proc.stdout`, not in `proc.stderr`, not in the summary file, and not in `" ".join(c["args"])` for any recorded call. Proves spec 10.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_renders_app_checksum_into_manifest`: with `{"DEPLOY_PROFILE": "dev", "POD_INSPECTOR_TOKEN": "tok"}`, locate the recorded call whose `stdin` contains `"kind: Deployment"`, assert `"__APP_CHECKSUM__" not in stdin`, and `re.search(r"pod-inspector/app-checksum:\s*([0-9a-f]{64})\b", stdin)` matches. Proves spec 11.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_down_deletes_namespace_and_cluster_scoped_rbac_in_order`: run `scripts/pod-inspector-down.sh` with the same fake-`kubectl` directory, assert exit 0 and the recorded `args` are exactly, in order, `["delete", "namespace", "pod-inspector", "--ignore-not-found", "--wait=true", "--timeout=300s"]`, `["delete", "clusterrole", "pod-inspector", "--ignore-not-found"]`, `["delete", "clusterrolebinding", "pod-inspector", "--ignore-not-found"]`. Proves spec 17.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_sweep_deletes_only_service_name_nlb`: `_setup_fake_aws(tmp_path, {"arn:pi": "pod-inspector/pod-inspector-public", "arn:ui": "llm/litellm-ui"})`, set `AWS_REGION="eu-west-1"` and `SERVICE_NAME="pod-inspector/pod-inspector-public"`, run `bash scripts/sweep-litellm-ui-lb.sh`, assert exit 0 and `deletes_file.read_text().split() == ["arn:pi"]`. Proves spec 21.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_sweep_defaults_to_litellm_ui`: same fake AWS, `AWS_REGION` set, `SERVICE_NAME` unset; assert `deletes_file.read_text().split() == ["arn:ui"]`. Proves spec 22.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_sweep_requires_aws_region`: same fake AWS, `AWS_REGION` unset; assert exit status 2. Proves spec 23.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_scripts_pass_bash_syntax_check`: parametrized over `["scripts/pod-inspector-up.sh", "scripts/pod-inspector-down.sh"]`, run `subprocess.run(["bash", "-n", script], cwd=ROOT, capture_output=True, text=True)`, assert exit 0. Proves spec 24.
- [ ] The existing `tests/test_litellm_ui.py` sweep tests still pass against the modified `scripts/sweep-litellm-ui-lb.sh` (default `SERVICE_NAME` still selects `llm/litellm-ui`).

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py tests/test_litellm_ui.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Workflow wiring
<!-- phase: 4 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_pod_inspector_deploy.py -->
<!-- frozen: README.md, docs/settings.md, tests/test_settings_doc.py, kubernetes/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, scripts/pod-inspector-up.sh, scripts/pod-inspector-down.sh, scripts/sweep-litellm-ui-lb.sh, tests/test_pod_inspector_app.py, tests/test_litellm_ui.py, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_readme_personal_instances.py -->

**Goal:** A reviewer can grep `.github/workflows/deploy.yaml` and see the deploy step immediately after `Install AWS Load Balancer Controller`, the delete step immediately after `Delete LiteLLM (releases its volume and load balancer)`, and the always-running sweep immediately after `Sweep orphaned LiteLLM UI load balancer`, with the exact `env`, `if:` and `run:` the spec names.

**Changes:**
- `.github/workflows/deploy.yaml`:
  - In the `deploy` job, immediately after the step named `Install AWS Load Balancer Controller`, insert (6-space `- name:` indentation used by the file):
    ```yaml
    - name: Deploy pod inspector
      env:
        POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}
        DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}
      run: bash ./scripts/pod-inspector-up.sh
    ```
  - In the `destroy` job, immediately after the step named `Delete LiteLLM (releases its volume and load balancer)`, insert:
    ```yaml
    - name: Delete pod inspector (releases its load balancer)
      run: bash ./scripts/pod-inspector-down.sh || echo "No pod inspector to delete."
    ```
  - In the `destroy` job, immediately after the step named `Sweep orphaned LiteLLM UI load balancer`, insert:
    ```yaml
    - name: Sweep orphaned pod inspector load balancer
      if: always()
      env:
        SERVICE_NAME: pod-inspector/pod-inspector-public
      run: bash scripts/sweep-litellm-ui-lb.sh
    ```
  - Do not add `if: always()` to the new deploy step; do not change the existing classic-ELB sweep or LiteLLM sweep steps; do not move `Delete node groups (EKS refuses to delete a cluster that has them)`.
- `tests/test_pod_inspector_deploy.py`: add helper `def _job_block(text: str, job: str) -> str:` returning the YAML text from the line exactly `  <job>:` through the line before the next line that starts with exactly two spaces, ends with `:`, and does not start with four spaces; `def _step_names(block: str) -> list[str]:` returning `re.findall(r"^      - name: (.+)$", block, re.MULTILINE)`; and `def _step_block(block: str, name: str) -> str:` returning the substring from the matching `      - name: <name>` line up to but excluding the next `      - name: ` line. Append the three tests below.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_deploy_step_is_immediately_after_aws_lb_controller`: in `_job_block(workflow_text, "deploy")`, `names.index("Deploy pod inspector") == names.index("Install AWS Load Balancer Controller") + 1`; the step block contains `POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`, `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`, and `run: bash ./scripts/pod-inspector-up.sh`. Proves spec 18.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_destroy_delete_step_is_immediately_after_litellm_delete`: in `_job_block(workflow_text, "destroy")`, `names.index("Delete pod inspector (releases its load balancer)") == names.index("Delete LiteLLM (releases its volume and load balancer)") + 1`; the step block contains `run: bash ./scripts/pod-inspector-down.sh || echo "No pod inspector to delete."`. Proves spec 19.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_sweep_step_is_immediately_after_litellm_sweep_and_always_runs`: in `_job_block(workflow_text, "destroy")`, `names.index("Sweep orphaned pod inspector load balancer") == names.index("Sweep orphaned LiteLLM UI load balancer") + 1`; the step block contains `if: always()`, `SERVICE_NAME: pod-inspector/pod-inspector-public`, and `run: bash scripts/sweep-litellm-ui-lb.sh`. Proves spec 20.
- [ ] `tests/test_deploy_workflow.py` (existing) still passes: the new deploy step has no `if: always()`, so `test_deployment_steps_are_not_always_run` stays green.
- [ ] `tests/test_litellm_ui.py::test_destroy_sweep_step_is_immediately_after_classic_elb_and_runs_script` (existing) still passes because the new pod-inspector sweep is inserted after the LiteLLM sweep, not between the classic-ELB sweep and the LiteLLM sweep.
- [ ] `tests/test_eks_cleanup.py::test_destroy_delete_nodegroups_step_is_immediately_before_set_up_terraform` and `test_destroy_existing_three_steps_remain_in_order` (existing) still pass: the new steps are inserted before `Delete node groups`, never between it and `Set up Terraform`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py tests/test_deploy_workflow.py tests/test_litellm_ui.py tests/test_eks_cleanup.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- **PyYAML availability.** Phase 2 imports `yaml` at module top level in `tests/test_pod_inspector_deploy.py`. The repository has no `pyproject.toml`/`requirements.txt`, and the verify job installs only pytest, but the existing `tests/test_litellm_ui.py::test_rendered_ui_manifest_is_valid_yaml` already parses YAML, so the module is on the interpreter used by CI. If it is not, `python -m pytest tests/test_pod_inspector_deploy.py -v` fails at import in Phase 2 and Phase 3/4; a later revision can add a `requirements.txt` with `PyYAML` and list it as a target. **Caught by Phase 2's Verify.**
- **Settings-markdown section names in the new doc test.** Phase 1's `_row(text, name)` helper uses a lenient regex on the row's first cell so it does not need the section heading names; if the actual row format differs, `test_settings_doc_documents_pod_inspector` fails. **Caught by Phase 1's Verify.**
- **`_workflow_names_from_text` scanning new env names.** If `tests/test_settings_doc.py` extracts env keys from workflow `env:` blocks, then `POD_INSPECTOR_TOKEN` (Phase 4 deploy step) and `SERVICE_NAME` (Phase 4 sweep step) would need to be documented, but the approved spec only adds `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE`, `K8S_CA_FILE`. If that test fails at final verification, add `POD_INSPECTOR_TOKEN` and `SERVICE_NAME` to `docs/settings.md`'s `Service environment` table. **Caught by the Phase 4 Verify (it runs `tests/test_settings_doc.py`? no — Phase 4's Verify does not; it is caught by the final whole-suite run).** Add it to Phase 4's frozen list as unchanged only if the approved spec truly omits them; otherwise the final run surfaces it and the plan is revised.
- **`test_destroy_existing_three_steps_remain_in_order`.** If this existing test asserts a literal ordered list of destroy steps that now includes a new one, the Phase 4 Verify fails. Fix by appending the new steps in the exact slots above; do not touch the existing test. **Caught by Phase 4's Verify.**
- **Sweep-script literal replacement.** If the current `scripts/sweep-litellm-ui-lb.sh` compares the tag through `jq`, `grep -F`, or a shell `case`, the plan's instruction to replace the literal must be applied to every occurrence of `llm/litellm-ui` in the matching logic; the existing `tests/test_litellm_ui.py::test_sweep_deletes_each_matching_nlb` (default) stays green only if that literal replacement is correct. **Caught by Phase 3's Verify, which runs `tests/test_litellm_ui.py`.**
- **Token in stdin.** The up script's combined ConfigMap+Secret `kubectl apply -f -` puts the base64-encoded token on stdin, not on the command line. Spec 10 explicitly enumerates args, stdout, stderr and the step summary, so stdin is not checked; if a future test tightens this, switch to a `--from-env-file=/dev/stdin` pipeline.
- **Fake `kubectl` ordering race.** The plan avoids the `create | apply` pipe by having the up script write ConfigMap and Secret in one `kubectl apply -f -` block, so the fake records exactly one call and there is no concurrent-counter race. If a later edit reintroduces a pipe, the Phase 3 ordering test can be flaky. **Caught by Phase 3's Verify.**
- **`_run_up` inherits `os.environ`.** The helper clears `DEPLOY_PROFILE`, `POD_INSPECTOR_TOKEN` and `GITHUB_STEP_SUMMARY` before applying the overrides, so a CI environment with those set cannot change the outcome. If a later phase adds a new env var read by the up script, it must be cleared too.
- **`base64` and `sed` availability.** The up script uses `base64`, `sed`, `sha256sum`, `awk` and `seq`. All are standard on GitHub-hosted `bash` and on the test runner; the fake test environment replaces only `kubectl` and `sleep` on `PATH`, so the others come from the host. **Caught by every Phase 3 test that runs the up script.**
- **`GITHUB_STEP_SUMMARY` may not be writable in CI.** The script appends only when the variable is non-empty; the Phase 3 test passes a `tmp_path` file it creates and leaves `teardown` to pytest's `tmp_path` cleanup, so no open handle or background process survives the test.

## Open questions
- The spec leaves the exact ConfigMap data keys to assumption (`app.py` and `index.html`). This plan binds them in Phase 2 (the `volumeMounts`/`volumes` in `kubernetes/pod-inspector.yaml` are not enough on their own — the ConfigMap keys only matter when the up script renders them in Phase 3). Assumption followed: keys `app.py` and `index.html`.
- The spec leaves the exact SHA-256 concatenation order and formatting open. This plan assumes `cat pod-inspector/app.py pod-inspector/index.html | sha256sum | awk '{print $1}'` (raw concatenation, lowercase hex, 64 characters) and only tests that the marker is replaced by a 64-character lowercase hex digest with no `__APP_CHECKSUM__` remaining.
- The spec leaves the container name open. This plan uses `pod-inspector`.
- The spec leaves both Service selectors open. This plan uses `app: pod-inspector`.
- The spec leaves the hostname-polling command open. This plan follows `scripts/litellm-up.sh` style: `kubectl get service pod-inspector-public -n pod-inspector -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'`, every 10 s, 30 attempts.
- The spec leaves the public-warning body open. This plan uses `The pod inspector is open to the internet over plain HTTP behind the LiteLLM master key.` and asserts only the `::warning title=Pod inspector is public::` prefix in tests.
- `PORT` is added to the pod inspector's `Used by` list per the spec, but the Deployment does not set a `PORT` env; the app's default `8080` is used. This matches the spec's stated assumption.
- Whether `tests/test_settings_doc.py` also scans workflow `env:` keys for undocumented names is not visible from the facts. If it does, the final whole-suite run fails on `POD_INSPECTOR_TOKEN` and `SERVICE_NAME`; the fix (additional `docs/settings.md` rows) is listed under Risks.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/025-pod-inspector-piece-2-deploy-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/025-pod-inspector-piece-2-deploy-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

