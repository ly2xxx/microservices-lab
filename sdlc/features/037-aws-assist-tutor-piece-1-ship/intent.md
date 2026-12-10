<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#piece-1@aedef79 -->
# Intent: Ship the AWS assist UI as an image

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers and operators of the AWS assist UI currently deploy its code as a Kubernetes ConfigMap on a stock Python image, so the app cannot carry approved application dependencies and its running version is not an image artifact. This blocks the AWS assist tutor from building on Pydantic and the Postgres driver and makes rollouts less reproducible. Shipping the UI as a versioned ECR image removes that blocker while preserving today's diagram behavior.

## Outcome
The AWS assist UI runs from a versioned ECR image built from the repository root, carrying exactly the approved runtime dependencies. The image is built and pushed by the existing deploy workflow, Terraform creates and retains the image repository, and deployment uses the image reference without changing the UI's current secret, region, load-balancer or port-forward behavior. The change belongs primarily in `aws-assist-ui/`, with supporting Terraform, workflow and test updates.

## Done when
- `aws-assist-ui/requirements.txt` pins exactly `pydantic==2.14.4` and `psycopg[binary]==3.3.9`, and the root `requirements-dev.txt` includes it.
- The AWS assist UI image is built from the repository root and pushed as `<registry>/aws-assist-ui:<version>` by a script that requires `ECR_REGISTRY` and `VERSION` and prints only the image reference.
- Terraform includes an `aws-assist-ui` ECR repository and a lifecycle policy that keeps the newest 10 images.
- The deploy job builds and pushes the AWS assist UI image after `Push images to ECR` and passes its reference to `Deploy AWS assist UI`.
- `aws-assist-ui/deploy/up.sh` exits with status 2 before any kubectl action when `AWS_ASSIST_UI_IMAGE` is missing, applies the manifest with that image, no longer manages the `aws-assist-ui-app` ConfigMap or checksum, and keeps the secret, `REGIONS`, NLB and port-forward behavior.
- The existing tests still pass.

## Not in scope
The tutor features themselves — answer models, learner tenancy, storage, LiteLLM calls and MCP integration — are not implemented by this piece; it only prepares the image to carry the approved dependencies. It adds no new GitHub secrets or variables and does not change the UI's web framework, routes, authentication model or diagram content. It also excludes embeddings or pgvector, ingesting AWS documentation, per-learner LiteLLM keys, TLS, and MCP tools that change the cluster.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#piece-1`

