<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-4@96d00b3 -->
## Summary
Adds an hourly sweep for gco dev namespaces and wires the same sweep into the cluster destroy path, so forgotten instances release their load balancers automatically and manually. It also documents personal instances and adds pytest coverage for the sweep, the new workflow, and the destroy-step ordering.

## Behaviour
1. Given namespaces labelled `app.kubernetes.io/part-of=gco-dev`, when the sweep runs, then it lists those namespaces via `kubectl` using that label selector and reads each namespace’s `gco-dev/expires-at` label.
2. Given a listed namespace whose `gco-dev/expires-at` is at or before `NOW`, when the sweep runs, then it deletes that namespace and prints one line containing the namespace name, `deleted`, and a reason indicating expiry.
3. Given a listed namespace whose `gco-dev/expires-at` is after `NOW`, when the sweep runs, then it does not delete that namespace and prints one line containing the namespace name, `kept`, and a reason indicating it has not expired.
4. Given a listed namespace with no `gco-dev/expires-at` label, when the sweep runs, then it deletes that namespace and prints one line containing the namespace name, `deleted`, and a reason indicating the expiry is missing.
5. Given a listed namespace whose `gco-dev/expires-at` label is present but non-numeric, when the sweep runs, then it deletes that namespace and prints one line containing the namespace name, `deleted`, and a reason indicating the expiry is non-numeric.
6. Given `ALL=1`, when the sweep runs, then it deletes every listed namespace regardless of its `gco-dev/expires-at` value and prints one line per namespace containing the namespace name, `deleted`, and a reason indicating `ALL=1`.
7. Given no namespaces labelled `app.kubernetes.io/part-of=gco-dev`, when the sweep runs, then it prints no `deleted` or `kept` lines and exits 0.
8. Given `NOW` is unset, when the sweep runs, then it uses the output of `date +%s` as the current time for expiry comparison.
9. Given the new `scripts/gco-dev-sweep.sh`, when `bash -n scripts/gco-dev-sweep.sh` runs, then it exits 0.
10. Given `.github/workflows/gco-dev-sweep.yaml`, when inspected as text, then it has a `schedule` trigger with cron `17 * * * *` and a `workflow_dispatch` trigger.
11. Given `.github/workflows/gco-dev-sweep.yaml`, when inspected as text, then it uses `concurrency: gco-dev-sweep`.
12. Given `.github/workflows/gco-dev-sweep.yaml`, when inspected as text, then it defines `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}` and `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`, checks out the repository, and configures AWS credentials with `aws-actions/configure-aws-credentials@v4` using `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`.
13. Given `.github/workflows/gco-dev-sweep.yaml`, when inspected as text, then a failing `aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION"` emits a GitHub notice and exits the workflow successfully, while the success path updates kubeconfig and runs `bash ./scripts/gco-dev-sweep.sh`.
14. Given the destroy job in `.github/workflows/deploy.yaml`, when its step names are inspected in order, then `Delete gco dev instances (releases their load balancers)` appears immediately after `Update kubeconfig for EKS (tolerate a missing cluster)` and immediately before `Delete application resources (releases the LoadBalancer)`, and its run text is exactly `ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."`.
15. Given `README.md`, when inspected as text, then it contains a `Personal gco instances` section covering up/down, `gco_ref`, `ttl_hours`, required `GCO_DEV_ADMIN_TOKEN`, optional `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`, that the cluster must be up, the hourly sweep, and roughly $0.03/hour per instance because each instance has its own load balancer.
16. Given `.github/workflows/gco-dev-sweep.yaml`, when inspected as text, then AWS secret expressions are not present inside any `run:` block or job summary.
17. Given `tests/test_gco_dev_sweep.py`, when pytest runs it without network, secrets, or manual steps, then it exercises the sweep with a fake `kubectl` for expired, future, missing and non-numeric expiry, `ALL=1`, and no namespaces; it checks the sweep workflow text; it checks the destroy step’s position; and it checks the required README section content.
18. Given `tests/test_deploy_workflow.py`, when inspected after the change, then its contents are unchanged.
19. Given the existing pytest suite, when run after the change, then all existing tests still pass.

## Interfaces
### `scripts/gco-dev-sweep.sh` (new)
- New executable Bash script.
- Invocation: `bash scripts/gco-dev-sweep.sh` or `bash ./scripts/gco-dev-sweep.sh`.
- Environment:
  - `NOW`: optional Unix-seconds integer; when unset or empty, it defaults to `date +%s`.
  - `ALL`: optional; exactly `1` means delete every listed namespace.
- Reads namespaces with `kubectl` using label selector `app.kubernetes.io/part-of=gco-dev` and reads the `gco-dev/expires-at` label.
- Stdout: one human-readable line per listed namespace, containing the namespace, `deleted` or `kept`, and the reason.
- Exit status: `0` when there are no listed namespaces, and `0` after a successful sweep run.

### `.github/workflows/gco-dev-sweep.yaml` (new)
- New workflow.
- Triggers: `schedule` with `- cron: '17 * * * *'` and `workflow_dispatch`.
- Concurrency: `gco-dev-sweep`.
- Workflow/job environment:
  - `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}`
  - `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`
- Steps in order: checkout repository; configure AWS credentials with `aws-actions/configure-aws-credentials@v4` using `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`; check `aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION"`; if missing, emit a GitHub notice and exit successfully; otherwise run `aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"` and then `bash ./scripts/gco-dev-sweep.sh`.

### `.github/workflows/deploy.yaml` (change)
- In the destroy job, add this step immediately after `Update kubeconfig for EKS (tolerate a missing cluster)` and immediately before `Delete application resources (releases the LoadBalancer)`:
  - Name: `Delete gco dev instances (releases their load balancers)`.
  - Run: `ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."`.
- No other deploy behaviour changes.

### `README.md` (change)
- Add a `## Personal gco instances` section covering:
  - Running the `gco dev instance` workflow with up/down, `gco_ref`, and `ttl_hours`.
  - Required `GCO_DEV_ADMIN_TOKEN`.
  - Optional `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`.
  - The cluster must be up.
  - The hourly sweep.
  - Rough cost: each instance has its own load balancer, about $0.03/hour.

### `tests/test_gco_dev_sweep.py` (new)
- New pytest file.
- Uses a fake `kubectl` on `PATH` for sweep execution tests and reads workflow, README, and deploy files as text.
- Must run without network access, AWS, Docker, secrets, or manual steps.
- No production Python API changes.

## Out of scope
- Changing how gco dev instances are created, updated, configured, or exposed.
- Terraform, ECR, namespace, manifest, platform, or other cluster infrastructure changes.
- Cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, or persistence beyond the pod.
- Any change to existing flixtube deploy behaviour beyond the named destroy-job step.
- Printing secrets in logs or job summaries.
- Modifying `tests/test_deploy_workflow.py`.

## Open questions
- The exact sweep line punctuation and reason wording are unspecified. Assumption: each line is human-readable and contains the namespace, `deleted` or `kept`, and text identifying the condition that selected it (missing, non-numeric, expired, future, or `ALL=1`).
- The exact notice wording when the EKS cluster is missing is unspecified. Assumption: emit a GitHub notice and let the workflow succeed.
- The exact README cost wording is unspecified. Assumption: state about $0.03/hour per instance because each instance has its own load balancer.
- The sweep workflow’s job and step names are unspecified. Assumption: tests check triggers, concurrency, commands, and ordering rather than inventing workflow step names.
