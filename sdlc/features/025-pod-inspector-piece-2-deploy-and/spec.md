<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#done,docs/pod-inspector.md#piece-2@e86584b -->
## Summary
The deploy workflow gains a `Deploy pod inspector` step that runs `scripts/pod-inspector-up.sh` to install the read-only pod inspector after the AWS Load Balancer Controller, exposing it through an internet-facing NLB only for `dev` with `LITELLM_MASTER_KEY` and otherwise printing a port-forward command. The destroy workflow gains a delete step and an orphaned-NLB sweep, the existing sweep script honours `SERVICE_NAME`, and the README and settings reference document the inspector and its environment.

## Behaviour
1. Given `scripts/pod-inspector-up.sh` is run with `DEPLOY_PROFILE` set to any value other than empty, `dev`, or `production`, when the script starts, then it exits with status 2 and records no `kubectl` invocation.
2. Given `scripts/pod-inspector-up.sh` is run with `DEPLOY_PROFILE` unset or empty and a non-empty `POD_INSPECTOR_TOKEN`, when the script runs, then it follows the `dev` path and applies the public Service.
3. Given `DEPLOY_PROFILE=dev` and a non-empty `POD_INSPECTOR_TOKEN`, when `scripts/pod-inspector-up.sh` runs with a `kubectl` that records its arguments, then the recorded calls occur in this order: apply the `pod-inspector` Namespace; apply ConfigMap `pod-inspector-app` and Secret `pod-inspector`; apply the rendered inspector manifest; run `kubectl rollout status deployment/pod-inspector -n pod-inspector --timeout=180s`; apply the `pod-inspector-public` Service.
4. Given `DEPLOY_PROFILE=dev`, a non-empty `POD_INSPECTOR_TOKEN`, and a fake `kubectl` that returns hostname `inspector.example` for the public Service, when the up script completes, then stdout contains `Pod inspector: http://inspector.example/ (log in with any user name and LITELLM_MASTER_KEY)`.
5. Given `DEPLOY_PROFILE=dev`, a non-empty `POD_INSPECTOR_TOKEN`, and `GITHUB_STEP_SUMMARY` set to a writable file path, when the up script completes, then that file contains the same `Pod inspector: http://<host>/ ...` line.
6. Given `DEPLOY_PROFILE=dev` and a non-empty `POD_INSPECTOR_TOKEN`, when the up script completes, then stdout contains a line beginning `::warning title=Pod inspector is public::` whose body states that the inspector is open to the internet over plain HTTP behind the LiteLLM master key.
7. Given `DEPLOY_PROFILE=production` and a non-empty `POD_INSPECTOR_TOKEN`, when the up script runs, then it makes a `kubectl delete` call for the `pod-inspector-public` Service in namespace `pod-inspector` with `--ignore-not-found`, and stdout contains `Pod inspector: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80` plus the reason `production`.
8. Given `DEPLOY_PROFILE=dev` and `POD_INSPECTOR_TOKEN` unset or empty, when the up script runs, then it makes a `kubectl delete` call for the `pod-inspector-public` Service in namespace `pod-inspector` with `--ignore-not-found`, and stdout contains the port-forward line plus a reason stating that no token is set.
9. Given either the production path or the no-token path, when the up script runs, then it does not apply `kubernetes/pod-inspector-public.yaml` and does not read a load-balancer hostname.
10. Given `POD_INSPECTOR_TOKEN` set to a sentinel value, when `scripts/pod-inspector-up.sh` runs under any allowed `DEPLOY_PROFILE` and token combination, then no recorded `kubectl` argument, stdout line, stderr line, or `GITHUB_STEP_SUMMARY` content contains that sentinel.
11. Given the marker `__APP_CHECKSUM__` is present in `kubernetes/pod-inspector.yaml`, when the up script writes the rendered manifest to `kubectl apply -f -`, then the recorded stdin contains a 64-character lowercase hexadecimal SHA-256 digest and no `__APP_CHECKSUM__`.
12. Given `kubernetes/pod-inspector.yaml` is parsed as YAML, when the `ClusterRole` `pod-inspector` rules are read, then the only rules are `get` and `list` on `namespaces` and `pods`, and `get` on `pods/log`.
13. Given `kubernetes/pod-inspector.yaml` is parsed, then the `Deployment` `pod-inspector` has 1 replica, selector and pod label `app: pod-inspector`, `serviceAccountName: pod-inspector`, image `python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e`, command `python -B /app/app.py`, ConfigMap `pod-inspector-app` mounted read-only at `/app`, env `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`, container port 8080, and readiness and liveness probes on `/healthz`.
14. Given `kubernetes/pod-inspector.yaml` is parsed, then the `Deployment` `pod-inspector` has `runAsNonRoot: true`, `runAsUser: 65534`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, capabilities dropped `ALL`, requests `cpu: 25m` and `memory: 48Mi`, limit `memory: 128Mi`, and pod annotation `pod-inspector/app-checksum: __APP_CHECKSUM__`.
15. Given `kubernetes/pod-inspector.yaml` is parsed, then the `Service` `pod-inspector` is `ClusterIP`, selects `app: pod-inspector`, and maps port 80 to 8080.
16. Given `kubernetes/pod-inspector-public.yaml` is parsed, then the `Service` `pod-inspector-public` in namespace `pod-inspector` is `LoadBalancer`, selects `app: pod-inspector`, maps port 80 to 8080, and carries annotations `service.beta.kubernetes.io/aws-load-balancer-type: nlb` and `service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing`.
17. Given `scripts/pod-inspector-down.sh` runs with a `kubectl` that records its arguments, when it completes, then its recorded calls are exactly, in order: `kubectl delete namespace pod-inspector --ignore-not-found --wait=true --timeout=300s`; `kubectl delete clusterrole pod-inspector --ignore-not-found`; `kubectl delete clusterrolebinding pod-inspector --ignore-not-found`.
18. Given `.github/workflows/deploy.yaml`, when the deploy job steps are extracted, then the step named `Deploy pod inspector` is immediately after `Install AWS Load Balancer Controller` and contains `POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`, `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`, and `run: bash ./scripts/pod-inspector-up.sh`.
19. Given `.github/workflows/deploy.yaml`, when the destroy job steps are extracted, then the step named `Delete pod inspector (releases its load balancer)` is immediately after `Delete LiteLLM (releases its volume and load balancer)` and contains `run: bash ./scripts/pod-inspector-down.sh || echo "No pod inspector to delete."`.
20. Given `.github/workflows/deploy.yaml`, when the destroy job steps are extracted, then the step named `Sweep orphaned pod inspector load balancer` is immediately after `Sweep orphaned LiteLLM UI load balancer`, contains `if: always()`, env `SERVICE_NAME: pod-inspector/pod-inspector-public`, and `run: bash scripts/sweep-litellm-ui-lb.sh`.
21. Given `AWS_REGION` is set and `SERVICE_NAME` is `pod-inspector/pod-inspector-public`, when `scripts/sweep-litellm-ui-lb.sh` runs against a fake AWS listing one NLB tagged `pod-inspector/pod-inspector-public` and one tagged `llm/litellm-ui`, then it deletes only the NLB tagged `pod-inspector/pod-inspector-public`.
22. Given `AWS_REGION` is set and `SERVICE_NAME` is unset or empty, when `scripts/sweep-litellm-ui-lb.sh` runs against the same fake AWS, then it deletes only the NLB tagged `llm/litellm-ui`.
23. Given `AWS_REGION` is unset, when `scripts/sweep-litellm-ui-lb.sh` runs, then it exits with status 2.
24. Given `scripts/pod-inspector-up.sh` and `scripts/pod-inspector-down.sh`, when `bash -n` is run on each, then each exits with status 0.
25. Given `README.md`, when read, then it contains a `## Pod inspector` section covering what the inspector is, the public URL, login with `LITELLM_MASTER_KEY`, the port-forward command, how to run it locally, and a link to `pod-inspector/README.md`.
26. Given `docs/settings.md`, when read, then the `LITELLM_MASTER_KEY` and `DEPLOY_PROFILE` rows list `pod-inspector` in `Used by`, the `PORT` row lists `pod-inspector`, and the `Service environment` table has rows for `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE`, and `K8S_CA_FILE`.
27. Given `tests/test_settings_doc.py`, when read, then `ALLOWED_USERS` contains `pod-inspector`.
28. Given the repository test suite, when run with no network, cluster, or secrets, then `tests/test_pod_inspector_deploy.py` and all pre-existing tests pass.

## Interfaces

### `kubernetes/pod-inspector.yaml` (new)
- `Namespace` `pod-inspector`.
- `ServiceAccount` `pod-inspector` in namespace `pod-inspector`.
- `ClusterRole` `pod-inspector` with exactly:
  - `apiGroups: [""]`, `resources: ["namespaces", "pods"]`, `verbs: ["get", "list"]`
  - `apiGroups: [""]`, `resources: ["pods/log"]`, `verbs: ["get"]`
- `ClusterRoleBinding` `pod-inspector`, `roleRef` `ClusterRole/pod-inspector`, subject `ServiceAccount/pod-inspector` in namespace `pod-inspector`.
- `Deployment` `pod-inspector` in namespace `pod-inspector`:
  - `replicas: 1`, `selector.matchLabels.app: pod-inspector`, template label `app: pod-inspector`, `serviceAccountName: pod-inspector`.
  - Pod annotation `pod-inspector/app-checksum: __APP_CHECKSUM__`.
  - Container (name assumed `pod-inspector`; see Open questions): image `python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e`, command `["python", "-B", "/app/app.py"]`, `containerPort: 8080`.
  - Env `INSPECTOR_TOKEN` via `secretKeyRef` `name: pod-inspector`, `key: token`.
  - Volume `app` from ConfigMap `pod-inspector-app`, mounted read-only at `/app`.
  - Readiness and liveness probes `httpGet` `/healthz` on port 8080.
  - Security settings: `runAsNonRoot: true`, `runAsUser: 65534`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`.
  - Resources: requests `cpu: 25m`, `memory: 48Mi`; limits `memory: 128Mi`.
- `Service` `pod-inspector` in namespace `pod-inspector`, type `ClusterIP`, selector `app: pod-inspector`, port 80, `targetPort: 8080`.

### `kubernetes/pod-inspector-public.yaml` (new)
- `Service` `pod-inspector-public` in namespace `pod-inspector`, type `LoadBalancer`, selector `app: pod-inspector` (assumed; see Open questions), port 80, `targetPort: 8080`.
- Annotations `service.beta.kubernetes.io/aws-load-balancer-type: nlb` and `service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing`.

### `scripts/pod-inspector-up.sh` (new)
- Environment: `POD_INSPECTOR_TOKEN` (string, may be empty), `DEPLOY_PROFILE` (string, may be empty).
- Reads `pod-inspector/app.py`, `pod-inspector/index.html`, `kubernetes/pod-inspector.yaml`, `kubernetes/pod-inspector-public.yaml`, and `GITHUB_STEP_SUMMARY` when set.
- Writes stdout/stderr and appends the public URL to `GITHUB_STEP_SUMMARY` when set.
- Exit status: `2` for an invalid `DEPLOY_PROFILE` before any `kubectl` call; `0` on success; non-zero on a `kubectl` failure.
- Creates/applies ConfigMap `pod-inspector-app` with keys `app.py` and `index.html` (assumed; see Open questions) and Secret `pod-inspector` with key `token`.
- Renders `__APP_CHECKSUM__` in `kubernetes/pod-inspector.yaml` with the SHA-256 digest of `pod-inspector/app.py` and `pod-inspector/index.html`.
- Public path only when `DEPLOY_PROFILE` is empty/`dev` and `POD_INSPECTOR_TOKEN` is non-empty; otherwise deletes `pod-inspector-public` with `--ignore-not-found` and prints the port-forward command.

### `scripts/pod-inspector-down.sh` (new)
- No environment parameters.
- Calls `kubectl delete namespace pod-inspector --ignore-not-found --wait=true --timeout=300s`, then `kubectl delete clusterrole pod-inspector --ignore-not-found`, then `kubectl delete clusterrolebinding pod-inspector --ignore-not-found`.

### `scripts/sweep-litellm-ui-lb.sh` (change)
- Environment: `AWS_REGION` (required; exit 2 when unset), `SERVICE_NAME` (optional; default `llm/litellm-ui`).
- Replaces the hard-coded tag value `llm/litellm-ui` with `${SERVICE_NAME:-llm/litellm-ui}`.

### `.github/workflows/deploy.yaml` (change)
- Deploy job step, directly after `Install AWS Load Balancer Controller`:
  - `name: Deploy pod inspector`
  - `env: POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`, `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`
  - `run: bash ./scripts/pod-inspector-up.sh`
- Destroy job step, directly after `Delete LiteLLM (releases its volume and load balancer)`:
  - `name: Delete pod inspector (releases its load balancer)`
  - `run: bash ./scripts/pod-inspector-down.sh || echo "No pod inspector to delete."`
- Destroy job step, directly after `Sweep orphaned LiteLLM UI load balancer`:
  - `name: Sweep orphaned pod inspector load balancer`
  - `if: always()`
  - `env: SERVICE_NAME: pod-inspector/pod-inspector-public`
  - `run: bash scripts/sweep-litellm-ui-lb.sh`

### `README.md` (change)
- Add `## Pod inspector` covering what it is, the public URL, login with `LITELLM_MASTER_KEY`, the port-forward command, local run, and a link to `pod-inspector/README.md`.

### `docs/settings.md` (change)
- Add `pod-inspector` to `Used by` in the `LITELLM_MASTER_KEY` and `DEPLOY_PROFILE` rows.
- Add `pod-inspector` to `Used by` in the `PORT` row.
- Add `Service environment` rows for `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE`, `K8S_CA_FILE`, using the existing five-column format.

### `tests/test_settings_doc.py` (change)
- Add `pod-inspector` to `ALLOWED_USERS`.

### `tests/test_pod_inspector_deploy.py` (new)
- Pytest module covering criteria 1–27 for the scripts, manifests, workflow steps, sweep script, and docs, using a fake `kubectl`, fake AWS, and text reads. Exact test function names are not specified by the design (see Open questions).

## Out of scope
- Exec, shell, port-forward, deleting or restarting pods, editing anything, events, metrics, log streaming over websockets.
- TLS or a domain name.
- An image build, ECR repository, Dockerfile, `requirements.txt`, or third-party Python import.
- Terraform changes, `gco-dev.yaml`, and gco code.
- New inspector read views or changes to piece 1 app behaviour beyond what deployment and removal require.
- A new GitHub secret or variable.
- Changes to `kubernetes/deploy.yaml` or other services.
- Changes to existing tests other than adding `pod-inspector` to `ALLOWED_USERS` in `tests/test_settings_doc.py`.

## Open questions
- The design does not name the container inside `Deployment/pod-inspector`; the spec assumes `pod-inspector`.
- The design does not state the Service selectors; the spec assumes `app: pod-inspector` for both `Service/pod-inspector` and `Service/pod-inspector-public`.
- The design does not state the ConfigMap data keys; the spec assumes `app.py` and `index.html`, so the read-only `/app` mount provides both files.
- “sha256 of the two files” does not define concatenation order or formatting; the spec assumes a deterministic SHA-256 over `pod-inspector/app.py` and `pod-inspector/index.html`, and the test asserts a 64-character lowercase hex replacement rather than a specific digest.
- The exact hostname-polling command is not specified; the spec assumes `kubectl get service pod-inspector-public -n pod-inspector` checking `.status.loadBalancer.ingress[0].hostname` every 10 s for 30 attempts, following `scripts/litellm-up.sh`.
- The body after `::warning title=Pod inspector is public::` is not quoted; the spec assumes it states open to the internet, plain HTTP, and behind the LiteLLM master key.
- `docs/settings.md` lists `pod-inspector` under `PORT`, but the design does not say the Deployment sets a `PORT` env; the spec assumes the app’s default `8080` is used and the docs entry records that the app reads `PORT`.
- Exact test function names in `tests/test_pod_inspector_deploy.py` are not given; the plan chooses them.
