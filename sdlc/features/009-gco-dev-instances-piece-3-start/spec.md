<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-3@c0852f7 -->
## Summary

Adds a manually dispatched GitHub Actions workflow, `.github/workflows/gco-dev.yaml`, that starts or updates a developer’s own gco dev instance and reports a usable URL, or destroys that instance with a one-line summary. It also adds `scripts/gco-dev-smoke.sh` and `tests/test_gco_dev_workflow.py`; developers no longer need to know the cluster workflow, and secret values are never printed.

## Behaviour

1. Given `.github/workflows/gco-dev.yaml`, when its `workflow_dispatch` inputs are read, then `action` is a choice with options `up` and `down` default `up`, `gco_ref` is a string default `main`, and `ttl_hours` is a string default `"8"`.
2. Given `.github/workflows/gco-dev.yaml`, when its concurrency is read, then the group is `gco-dev-${{ github.actor }}` and cancellation is not enabled.
3. Given `.github/workflows/gco-dev.yaml`, when its top-level permissions and jobs are read, then it has `permissions: contents: read`, exactly one job named `instance`, and that job has a 30-minute timeout.
4. Given `.github/workflows/gco-dev.yaml`, when its environment is read, then `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}` and `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}` are defined as in `deploy.yaml`.
5. Given either action, when the job steps are inspected, then checkout, namespace resolution, AWS credential configuration, preflight `ECR_REPOSITORIES=gco bash scripts/verify-cluster.sh`, and kubeconfig update appear in that order.
6. Given either action, when the namespace is resolved, then the job runs `scripts/gco-dev-namespace.sh "${{ github.actor }}"` and writes its output to `GITHUB_ENV` as `NAMESPACE`.
7. Given either action, when AWS setup runs, then credentials are configured with `aws-actions/configure-aws-credentials@v4` from `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`, and kubeconfig is updated with `aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"`.
8. Given either action, when preflight runs, then `ECR_REPOSITORIES=gco bash scripts/verify-cluster.sh` runs before any gco build step.
9. Given the cluster or `gco` ECR repository is missing, when preflight runs, then the existing `scripts/verify-cluster.sh` failure prevents gco checkout, ECR login, and image build/push.
10. Given `action` is `up` and `ttl_hours` is empty, non-numeric, fractional, less than `1`, or greater than `72`, when the job runs, then it fails before checkout of `ly2xxx/gco`, ECR login, and image build/push.
11. Given `action` is `up` and `secrets.GCO_DEV_ADMIN_TOKEN` is missing or empty, when the job runs, then it fails before checkout of `ly2xxx/gco`, ECR login, and image build/push.
12. Given `action` is `up` with a valid TTL and admin token, when the gco source checkout runs, then `ly2xxx/gco` is checked out at `${{ inputs.gco_ref }}` into `gco-src`.
13. Given `action` is `up` with a valid TTL and admin token, when the image is built and pushed, then ECR login uses `aws-actions/amazon-ecr-login@v2` with step id `login-ecr` and its `registry` output, and the image is pushed as `${registry}/gco:${NAMESPACE}-<12-character gco commit>`.
14. Given `action` is `up`, when `scripts/gco-dev-up.sh` is invoked, then its environment contains `NAMESPACE`, `OWNER` equal to `NAMESPACE` without the leading `gco-`, `EXPIRES_AT` equal to current Unix seconds plus `ttl_hours` hours, `GCO_IMAGE` equal to the built image, `ADMIN_TOKEN` from `secrets.GCO_DEV_ADMIN_TOKEN`, `OLLAMA_API_KEY` from `secrets.GCO_OLLAMA_API_KEY`, and `OLLAMA_MODEL` from `vars.GCO_OLLAMA_MODEL`.
15. Given `action` is `up` and the optional Ollama secret or variable is unset, when `scripts/gco-dev-up.sh` is invoked, then the workflow still runs the up step because `OLLAMA_API_KEY` and `OLLAMA_MODEL` are optional to that script.
16. Given `action` is `up`, when endpoint waiting runs, then `scripts/wait-for-endpoint.sh` is invoked with `SERVICE=gco`, `NAMESPACE=$NAMESPACE`, and `TIMEOUT_SECONDS=600`, and its printed `http://<host>` URL is used for the smoke test and summary.
17. Given `action` is `up` and an endpoint URL is available, when the smoke step runs, then `scripts/gco-dev-smoke.sh <base url>` runs after the endpoint wait step and the job fails if it exits non-zero.
18. Given `action` is `up` and the job succeeds, when the summary is written, then it contains the URL, namespace, gco ref, gco commit, expiry in UTC, the exact hint `admin pages: add ?admin= and the GCO_DEV_ADMIN_TOKEN secret`, and instructions to destroy the instance by dispatching this workflow with `action: down`.
19. Given `action` is `down`, when the job runs, then it invokes `scripts/gco-dev-down.sh` with `NAMESPACE` and does not run the up-only gco checkout, ECR login, build/push, `gco-dev-up.sh`, endpoint wait, or smoke steps.
20. Given `action` is `down` and the namespace is already absent, when `scripts/gco-dev-down.sh` runs with `NAMESPACE`, then the job succeeds because the existing script uses `kubectl delete namespace --ignore-not-found`.
21. Given `action` is `down`, when the summary is written, then the summary is one line and contains no secret value.
22. Given `scripts/gco-dev-smoke.sh <base url>`, when `/_stcore/health` returns `ok` and `/` returns HTTP 200 within 120 seconds, then the script exits `0`.
23. Given `scripts/gco-dev-smoke.sh <base url>`, when either `/_stcore/health` is not `ok`, `/` is not HTTP 200, or 120 seconds elapse without both succeeding, then the script exits non-zero and reports the last observed status.
24. Given `scripts/gco-dev-smoke.sh` is called with an empty or missing base URL, when it runs, then it exits non-zero.
25. Given `.github/workflows/gco-dev.yaml`, when inspected as text, then every `secrets.*` expression is under an `env:` entry and no `secrets.*` expression appears inside `run:` text or in the job summary.
26. Given `.github/workflows/gco-dev.yaml`, when inspected as text, then there is no `continue-on-error` key.
27. Given the new smoke script, when `bash -n scripts/gco-dev-smoke.sh` runs, then it exits `0`.
28. Given `tests/test_gco_dev_workflow.py`, when pytest runs it without network access, secrets, or manual steps, then it covers the workflow inputs/defaults, concurrency, preflight-before-build order, wait-before-smoke order, up-only guards, secret placement, absence of `continue-on-error`, the smoke script against a fake `curl` on `PATH`, and `bash -n` for the new script.
29. Given the existing test suites, when they run, then all existing tests still pass.

## Interfaces

### `.github/workflows/gco-dev.yaml` (new)

- `workflow_dispatch` inputs:
  - `action`: choice, options `up` and `down`, default `up`.
  - `gco_ref`: string, default `main`.
  - `ttl_hours`: string, default `"8"`.
- `concurrency: gco-dev-${{ github.actor }}`; no cancellation.
- `permissions: contents: read`.
- Exactly one job: `instance`, with `timeout-minutes: 30`.
- Environment:
  - `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}`
  - `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`
- Uses `aws-actions/configure-aws-credentials@v4` with `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`.
- Uses `aws-actions/amazon-ecr-login@v2` with step id `login-ecr` and output `registry`.
- Runs `aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"`.
- Checks out `ly2xxx/gco` at `${{ inputs.gco_ref }}` into `gco-src`.

### `scripts/gco-dev-smoke.sh` (new)

- Invocation: `bash scripts/gco-dev-smoke.sh <base url>`.
- Parameter 1: base URL, string, required.
- Exit status: `0` only when `/_stcore/health` is `ok` and `/` is HTTP 200 within 120 seconds; non-zero otherwise.
- On failure, reports the last observed status.

### `tests/test_gco_dev_workflow.py` (new)

- Pytest module; no production callable API.
- Reads `.github/workflows/gco-dev.yaml` as text and runs `scripts/gco-dev-smoke.sh` with a fake `curl` on `PATH`.
- Runs `bash -n` for the new script.

### Existing interfaces consumed unchanged

- `scripts/gco-dev-namespace.sh <github user>`: prints the normalized namespace.
- `scripts/verify-cluster.sh`: requires `AWS_REGION`, `EKS_CLUSTER_NAME`, and `ECR_REPOSITORIES=gco`.
- `scripts/gco-dev-up.sh`: requires `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`; optional `OLLAMA_API_KEY`, `OLLAMA_MODEL`.
- `scripts/gco-dev-down.sh`: requires `NAMESPACE`.
- `scripts/wait-for-endpoint.sh`: requires `SERVICE`, optional `NAMESPACE`, optional `TIMEOUT_SECONDS`; prints `http://<host>`.

## Out of scope

- Changing existing flixtube deploy/setup behaviour, Terraform, Kubernetes manifests, or the gco application itself.
- Reworking or replacing piece 2 platform scripts beyond adding the smoke script and the workflow that calls them.
- Approval environments for dev instances, production data sync, GitHub-backed gco data, or secrets beyond `GCO_DEV_ADMIN_TOKEN`, `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`.
- Cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, persistence beyond the pod.

## Open questions

None.
