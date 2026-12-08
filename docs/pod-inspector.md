# Pod inspector

A new module, `pod-inspector/`, for investigating EKS pod issues. It starts as a proof of concept: a small web
page that lists the cluster's namespaces and pods, shows each pod's status the way `kubectl get pods` does, and
shows a container's logs (current or previous). It is built in 2 pieces, in order, in `ly2xxx/microservices-lab`;
every piece merges into `epic/pod-inspector`. Piece 1 is the app, runnable locally against `kubectl proxy`.
Piece 2 deploys it with the `deploy.yaml` deploy job and removes it in the destroy job, adding no new GitHub
secret or variable.

## Rules for every piece

- **Self-contained module.** Everything the app needs is in `pod-inspector/`: `app.py` (server and Kubernetes
  client), `index.html` (the whole page: HTML, CSS and JavaScript inline, no CDN), `README.md`. Python standard
  library only, Python 3.9 or later: no `requirements.txt`, no third-party import, no build step, no Dockerfile.
- **Read-only.** The app only reads from the Kubernetes API (`GET`). It never creates, changes, deletes, execs
  into or port-forwards to anything. Its ClusterRole grants `get`/`list` only.
- **No new GitHub secret or variable.** The login password is the existing `LITELLM_MASTER_KEY` secret, passed
  to the scripts as `POD_INSPECTOR_TOKEN`. Exposure follows the existing `DEPLOY_PROFILE` (`dev` when unset or
  empty, or `production`).
- **Never print a secret**: not the token, not a log line containing it.
- **Tests**: pytest under `tests/`, no network except `127.0.0.1`, no cluster. The app is tested by starting it
  and a fake Kubernetes API on `127.0.0.1` ephemeral ports. Scripts run with a fake `kubectl` on `PATH` that
  records each call's arguments and drains stdin (`cat >/dev/null` when `-f -` is passed). Workflows and docs are
  read as text. Existing tests change only where a piece says so.
- **Never in scope**: exec, shell, port-forward, deleting or restarting pods, editing anything, events, metrics,
  log streaming over websockets, TLS or a domain name, an image build or ECR repository, Terraform changes,
  `gco-dev.yaml`, gco code.

## Facts the plan must not guess

Read from the code on 2026-12-07. Use these exactly.

- Kubernetes API paths the app calls: `/api/v1/namespaces`, `/api/v1/namespaces/{ns}/pods`,
  `/api/v1/namespaces/{ns}/pods/{pod}/log?container={c}&tailLines={n}&timestamps=true` plus `&previous=true`
  when asked. In a pod, the API is `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT`, the bearer
  token is `/var/run/secrets/kubernetes.io/serviceaccount/token` and the CA is
  `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`. `kubectl proxy` serves the API at
  `http://127.0.0.1:8001` with no token.
- Pod JSON fields used: `metadata.name`, `metadata.creationTimestamp`, `spec.nodeName`, `spec.containers[].name`,
  `status.phase`, `status.reason`, `status.containerStatuses[]` with `name`, `ready`, `restartCount`,
  `state.waiting.reason`, `state.terminated.reason`, `lastState.terminated.reason`.
- `.github/workflows/deploy.yaml`: deploy job steps, in order, include `Update kubeconfig for EKS`,
  `Deploy cluster autoscaler`, `Deploy to EKS`, `Install AWS Load Balancer Controller`,
  `Deploy LiteLLM gateway`, `Seed database fixture (idempotent)`. Destroy job steps, in order, include
  `Update kubeconfig for EKS (tolerate a missing cluster)`, `Delete gco dev instances (releases their load
  balancers)`, `Delete application resources (releases the LoadBalancer)`, `Delete LiteLLM (releases its volume
  and load balancer)`, `Sweep orphaned Kubernetes Classic ELBs`, `Sweep orphaned LiteLLM UI load balancer`
  (`if: always()`, `run: bash scripts/sweep-litellm-ui-lb.sh`), `Delete node groups (EKS refuses to delete a
  cluster that has them)`. Steps are found in tests by the regex `^      - name: (.+)$`.
- Tests that pin those orders: `tests/test_litellm_ui.py::test_destroy_sweep_step_is_immediately_after_classic_elb_and_runs_script`
  (the LiteLLM sweep step directly after the Classic ELB sweep), `tests/test_eks_cleanup.py` (`Delete node
  groups` directly before `Set up Terraform`; `Diagnostics` last), `tests/test_deploy_workflow.py` (deployment
  steps never `if: always()`).
- `scripts/sweep-litellm-ui-lb.sh` needs `AWS_REGION` (exit 2 without), lists NLBs with `aws elbv2
  describe-load-balancers`, and deletes each whose tag `kubernetes.io/service-name` equals `llm/litellm-ui`.
  Its tests are in `tests/test_litellm_ui.py` (`_fake_aws`, `_sweep`, `_ui_tags`).
- The AWS Load Balancer Controller (installed by `Install AWS Load Balancer Controller`) turns a `LoadBalancer`
  Service into an NLB, internal unless annotated `service.beta.kubernetes.io/aws-load-balancer-scheme:
  internet-facing`; `kubernetes/litellm-ui.yaml` also sets `service.beta.kubernetes.io/aws-load-balancer-type:
  nlb`. The hostname appears at `.status.loadBalancer.ingress[0].hostname`; `scripts/litellm-up.sh`
  (`wait_for_ui_hostname`) polls it every 10 s for 300 s.
- Pinned image style: `kubernetes/litellm-db.yaml` uses `postgres:17-alpine@sha256:…`. The base image here is
  `python:3.13-alpine@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e`.
- `docs/settings.md` has five tables with columns `Name | Required | Default | Used by | What it does`;
  `tests/test_settings_doc.py` allows these `Used by` values: `ALLOWED_USERS = {"infrastructure", "deploy",
  "video-streaming", "s3-storage", "db", "litellm", "gco-dev", "sdlc"}`. `LITELLM_MASTER_KEY`'s row reads
  `deploy, litellm, gco-dev`; `DEPLOY_PROFILE`'s reads `deploy, litellm, gco-dev`.

## Done

- Piece 1 (#184, review fixes #185): `pod-inspector/app.py` (`Settings`, `load_settings`, `KubeError`, `KubeClient`
  with `get_json`/`get_text`, `summarize_pod`, `make_handler(client, settings, page)` with routes registered by
  `@route(path)`, `main()`), `pod-inspector/index.html`, `pod-inspector/README.md`; tests in
  `tests/test_pod_inspector_app.py` (75). The app is started with `python3 pod-inspector/app.py` (or `python -B
  /app/app.py` in the pod) and reads `index.html` from beside `app.py`. Every method but GET is 405; upstream
  400–404 keep their status. `GET /healthz` answers `ok` without a login (the probe path).
- Piece 2 (#191, review fixes #192): `kubernetes/pod-inspector.yaml` (Namespace, ServiceAccount, read-only
  ClusterRole and binding, Deployment, ClusterIP Service `pod-inspector`), `kubernetes/pod-inspector-public.yaml`
  (Service `pod-inspector-public`, internet-facing NLB), `scripts/pod-inspector-up.sh` (`POD_INSPECTOR_TOKEN`,
  `DEPLOY_PROFILE`), `scripts/pod-inspector-down.sh`, `scripts/sweep-litellm-ui-lb.sh` honouring `SERVICE_NAME`;
  `deploy.yaml` steps `Deploy pod inspector` (after `Deploy LiteLLM gateway`), `Delete pod inspector (releases its
  load balancer)` and `Sweep orphaned pod inspector load balancer`; README `## Pod inspector`; `docs/settings.md`
  rows. Tests: `tests/test_pod_inspector_deploy.py`; the manifest tests parse YAML only where PyYAML is installed
  (the pipeline's runner has none), and a text test always runs.

## Piece 1: The pod log browser app

A person runs `kubectl proxy`, then `K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py`, opens
`http://127.0.0.1:8080/`, picks a namespace, sees its pods with status and restarts, clicks one and reads its logs.

**`pod-inspector/app.py`** (one file, under about 250 lines, with these names):

- `Settings` (dataclass) and `load_settings(env)` reading: `PORT` (default `8080`), `INSPECTOR_TOKEN` (empty
  means no login), `K8S_API_URL` (default `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT`),
  `K8S_TOKEN_FILE` and `K8S_CA_FILE` (default the service-account paths; a missing file is skipped).
- `KubeClient(api_url, token_file, ca_file)` with `get_json(path)` and `get_text(path)`; it reads the token file
  on each call (tokens rotate) and raises `KubeError(status, message)` on an HTTP error or a connection failure
  (status 502 for the latter). Timeout 15 s.
- `summarize_pod(pod) -> dict` with exactly the keys `name`, `status`, `ready` (`"1/2"`), `restarts` (sum),
  `node` (`""` if unscheduled), `created` (the timestamp string), `containers` (names in spec order). `status`
  is like kubectl's: the first container `state.waiting.reason` or `state.terminated.reason`, else
  `status.reason`, else `status.phase`.
- `make_handler(client, settings, page)` returning a `BaseHTTPRequestHandler` subclass; `main()` serves it with
  `ThreadingHTTPServer` on `0.0.0.0:PORT`. Access log lines show method, path without query, and status only.

**Routes** (all `GET`; any other method → 405):

| Route | Answer |
| :-- | :-- |
| `/healthz` | `200 ok` (text), never needs a login |
| `/` | `index.html`, `text/html; charset=utf-8` |
| `/api/namespaces` | `{"namespaces": [names, sorted]}` |
| `/api/pods?namespace=` | `{"pods": [summarize_pod(...), sorted by name]}` |
| `/api/logs?namespace=&pod=&container=&tail=&previous=` | the log as `text/plain; charset=utf-8` |
| anything else | `404 {"error": "not found"}` |

- Login: when `INSPECTOR_TOKEN` is set, every route but `/healthz` needs HTTP Basic auth whose password equals
  it (`hmac.compare_digest`; any user name). Otherwise `401`, `{"error": "login required"}`, header
  `WWW-Authenticate: Basic realm="pod-inspector"`.
- Validation → `400 {"error": "<what is wrong>"}`: `namespace`, `pod`, `container` required where used and must
  match `^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$`; `tail` an integer 1 to 5000, default `500`; `previous` is
  `1`/`true` or absent.
- A `KubeError` becomes `{"error": message}` with the API's status for 400–404, else `502`.
- Every response sets `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

**`pod-inspector/index.html`**: a namespace `<select>` (remembers the last choice in `localStorage`, else
`default`); a pods table (name, status, ready, restarts, age from `created`, node) with non-`Running`/`Succeeded`
statuses highlighted; clicking a row opens its logs: container `<select>`, tail `<select>` (100, 500, 2000,
5000), a "previous container" checkbox, Refresh, "auto-refresh every 5 s" checkbox, and a filter box that shows
only matching lines. API errors show in a visible message, not an alert. Works at phone width.

**`pod-inspector/README.md`**: what it is, the local run above, the settings table, the routes, and that it is
read-only.

**Tests** in `tests/test_pod_inspector_app.py`: `summarize_pod` for running, CrashLoopBackOff, completed and
unscheduled pods; each route against a fake API (paths and query sent upstream, sorting, `previous=true`);
login on and off, wrong password, `/healthz` open; each validation error; an upstream 404 and an unreachable
API; `index.html` exists and references the three API routes.

## Piece 2: Deploy and destroy with the cluster

The deploy job installs the inspector after the AWS Load Balancer Controller and prints its URL; the destroy job
removes it and its load balancer.

**`kubernetes/pod-inspector.yaml`**: Namespace `pod-inspector`; ServiceAccount `pod-inspector`; ClusterRole and
ClusterRoleBinding `pod-inspector` granting `get`,`list` on `namespaces`, `pods` and `get` on `pods/log` only;
Deployment `pod-inspector` (1 replica, label `app: pod-inspector`) running the pinned python image with
`python -B /app/app.py`, the ConfigMap `pod-inspector-app` mounted read-only at `/app`, `INSPECTOR_TOKEN` from
Secret `pod-inspector` key `token`, port 8080, readiness and liveness on `/healthz`, `runAsNonRoot` user 65534,
`readOnlyRootFilesystem`, no privilege escalation, all capabilities dropped, requests `25m`/`48Mi`, limit
`128Mi`, and the pod annotation `pod-inspector/app-checksum: __APP_CHECKSUM__`; Service `pod-inspector`
(ClusterIP, port 80 → 8080).

**`kubernetes/pod-inspector-public.yaml`**: Service `pod-inspector-public` in `pod-inspector`, `LoadBalancer`,
annotated `aws-load-balancer-type: nlb` and `aws-load-balancer-scheme: internet-facing`, port 80 → 8080.

**`scripts/pod-inspector-up.sh`** (env: `POD_INSPECTOR_TOKEN`, `DEPLOY_PROFILE`): before any kubectl call, a
`DEPLOY_PROFILE` other than empty/`dev`/`production` → exit 2. Then: apply the Namespace; create/apply the
ConfigMap from `pod-inspector/app.py` and `pod-inspector/index.html` and the Secret (`--dry-run=client -o yaml |
kubectl apply -f -`); render `__APP_CHECKSUM__` with the sha256 of the two files and apply the manifest; `kubectl
rollout status deployment/pod-inspector -n pod-inspector --timeout=180s`. Public only when the profile is `dev`
and the token is set: apply the public Service, wait for its hostname (10 s × 30), print `Pod inspector:
http://<host>/ (log in with any user name and LITELLM_MASTER_KEY)`, append it to `$GITHUB_STEP_SUMMARY` when
set, and print `::warning title=Pod inspector is public::…` (open to the internet over plain HTTP, behind the
LiteLLM master key). Otherwise delete the public Service (`--ignore-not-found`) and print `Pod inspector: kubectl
port-forward -n pod-inspector svc/pod-inspector 8080:80` with the reason (`production` or no token).

**`scripts/pod-inspector-down.sh`**: `kubectl delete namespace pod-inspector --ignore-not-found --wait=true
--timeout=300s` and the ClusterRole and ClusterRoleBinding (`--ignore-not-found`).

**Workflow** (`deploy.yaml`): deploy step `Deploy pod inspector` directly after `Deploy LiteLLM gateway` (which
two existing tests keep directly after `Install AWS Load Balancer Controller`), env `POD_INSPECTOR_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}` and `DEPLOY_PROFILE: ${{
vars.DEPLOY_PROFILE }}`, `run: bash ./scripts/pod-inspector-up.sh`. Destroy: `Delete pod inspector (releases its
load balancer)` directly after the LiteLLM delete, `run: bash ./scripts/pod-inspector-down.sh || echo "No pod
inspector to delete."`; and `Sweep orphaned pod inspector load balancer` directly after `Sweep orphaned LiteLLM
UI load balancer`, `if: always()`, env `SERVICE_NAME: pod-inspector/pod-inspector-public`, `run: bash
scripts/sweep-litellm-ui-lb.sh`. The sweep script matches `${SERVICE_NAME:-llm/litellm-ui}`.

**Docs**: README `## Pod inspector` (what, URL, login, port-forward, local run, link to `pod-inspector/README.md`);
`docs/settings.md`: `pod-inspector` added to `Used by` for `LITELLM_MASTER_KEY` and `DEPLOY_PROFILE`, and rows in
`Service environment` for `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE`, `K8S_CA_FILE`, and `pod-inspector`
in `PORT`'s users; `tests/test_settings_doc.py` adds `pod-inspector` to `ALLOWED_USERS`.

**Tests** in `tests/test_pod_inspector_deploy.py`: bad profile exits 2 with no kubectl call; dev + token applies
in order and prints the URL and warning (fake kubectl returns a hostname); production and no-token delete the
public Service and print port-forward; the checksum replaces the marker; no call or output contains the token;
the down script's calls; the workflow steps' positions, env and `if:`; the sweep honours `SERVICE_NAME` and still
defaults to `llm/litellm-ui`; the manifest's RBAC verbs are only `get`/`list`; `bash -n` on both scripts.
