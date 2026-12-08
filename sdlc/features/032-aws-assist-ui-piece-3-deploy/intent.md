<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-3@06f957f -->
# Intent: Deploy and destroy the AWS assist UI with the cluster

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators can run the AWS assist UI locally, but it is not part of the cluster's deploy and destroy lifecycle. Deploying it by hand costs manual steps and can leave behind a billable public load balancer when the cluster is destroyed. The cluster owner needs the same one-command deploy and clean teardown that the pod inspector already has.

## Outcome
The AWS assist UI is deployed with the cluster and removed with it, using the pod inspector's deployment pattern. In the cluster it runs read-only through EKS Pod Identity, is protected by the shared token, and is reachable publicly only in dev with a token. Destroy removes the namespace and sweeps any orphaned AWS assist UI load balancer; the deployment is documented and covered by offline tests.

## Done when
- Terraform defines the `aws_assist_ui` IAM role, a policy with exactly the read-only actions `graph.py` calls, and the EKS Pod Identity association for namespace `aws-assist` and service account `aws-assist-ui`.
- Kubernetes manifests deploy `aws-assist-ui` in namespace `aws-assist` with its token Secret, `REGIONS`, the pod inspector's security settings, a ClusterIP Service, and an optional `aws-assist-ui-public` internet-facing NLB Service.
- `scripts/aws-assist-ui-up.sh` packages `aws-assist-ui/*.py`, `index.html` and `pod-inspector/aws.py` into the `aws-assist-ui-app` ConfigMap, checks `REGIONS`, never prints the token, and prints either `AWS assist UI: http://<host>/` or the port-forward command; `scripts/aws-assist-ui-down.sh` deletes the namespace.
- `.github/workflows/deploy.yaml` deploys the AWS assist UI immediately after the pod inspector with `AWS_ASSIST_UI_TOKEN` from `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE`, and both deploy regions; destroy deletes it immediately after the pod inspector and sweeps its orphaned load balancer immediately after the pod inspector sweep with `if: always()` and `SERVICE_NAME: aws-assist/aws-assist-ui-public`.
- `README.md` gains the AWS assist UI section, `docs/settings.md` lists `ASSIST_UI_TOKEN` and `REGIONS` and adds `aws-assist-ui` to the existing `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE` and `PORT` rows, and `ALLOWED_USERS` includes `aws-assist-ui`; `tests/test_aws_assist_ui_deploy.py` checks the Terraform blocks and exact actions, manifests, scripts, workflow positions and docs.
- The existing tests still pass.

## Not in scope
- Changing graph collection, diagram behavior, or the AWS calls already defined for the AWS assist UI.
- Kubernetes API access, Kubernetes RBAC, Cost Explorer, an LLM, AWS writes, or new AWS permissions beyond the Rules.
- A new GitHub secret or variable, or moving the shared AWS client out of `pod-inspector/` before `aws-assist-mcp`.
- Live AWS or end-to-end verification beyond the offline deploy tests.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-ui.md#rules-for-every-piece`
- `docs/aws-assist-ui.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-ui.md#done`
- `docs/aws-assist-ui.md#piece-3`

