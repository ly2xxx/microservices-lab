<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-4@7946d0f -->
# Intent: The AWS assist tools server deploys

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The tools server from piece 3 exists only as source that must be run by hand; nothing builds it into an image, puts it in the cluster, or keeps its image registry entry tidy. So the tutor and an admin's IDE cannot reach it the way they reach the AWS assist UI and pod-inspector, and every user has to run it locally with their own tokens. It also means a change to the server never reaches the cluster through the pipeline, and the image would pile up in ECR without a lifecycle policy.

## Outcome
The `aws-assist-tools` server runs in the `aws-assist` namespace, built by CI from `aws-assist-tools/`, deployed and torn down by the existing workflow alongside the AWS assist UI, with its ECR repository and lifecycle policy managed in Terraform. The tutor and an admin's IDE can reach it at a stable address, documented in `docs/settings.md` and the module README, with no new GitHub secret or variable: it authenticates with the existing `aws-assist-ui` and `pod-inspector` Secrets. The work belongs in `aws-assist-tools/`, with touches to `.github/workflows/deploy.yaml`, `terraform/` and `docs/settings.md`.

## Done when
- The tools server has an image (its `Dockerfile` built from the repository root on the pinned `python:3.13.18-slim` base as `USER 65534`, with the root `.dockerignore` letting `aws-assist-tools/` through) and `aws-assist-tools/deploy/` holds `build-image.sh`, the Deployment and Service `aws-assist-tools` (port 80 -> 8080 in namespace `aws-assist`, env from the two existing Secrets), `up.sh` and `down.sh`.
- Terraform's `ecr_repositories` includes `aws-assist-tools`, with a lifecycle policy keeping the newest 10 images.
- `deploy.yaml` builds and pushes the tools image after the UI image and deploys it beside the UI, and its destroy job deletes the tools server directly after the UI's load balancer release.
- `docs/settings.md` has rows for `AWS_ASSIST_URL`, `POD_INSPECTOR_URL` and `AWS_ASSIST_TOOLS_IMAGE`, and `aws-assist-tools/README.md` gives the address, both ways to reach it from an IDE (port-forward and the NLB) and the `claude mcp add --transport http` command.
- Tests cover the Dockerfile, `build-image.sh` with a fake `docker`, the manifest and `up.sh` with a fake `kubectl`, the ECR list and lifecycle, the new workflow steps and their order, and the settings rows.
- The existing tests still pass.

## Not in scope
- The five tools themselves, or any change to their behaviour, request shapes or tests beyond what deploying them requires.
- Pointing the tutor or the UI at the tools server: this piece makes it reachable, it does not rewrite the app to call it.
- Any new GitHub secret or variable, and any new Python package: the tools server keeps reusing `mcp==1.30.0` from `aws-assist-mcp/requirements.txt`.
- TLS, an ingress, autoscaling, or any tool that changes the cluster; every backend call stays a read.

## Open questions
- The design says the README documents "the NLB" but not the Service type. Assumed the `aws-assist-tools` Service is a LoadBalancer so that NLB address really exists; if it should be ClusterIP only, the README would document just the port-forward.
- The design says "env from the two existing Secrets" without naming the env keys. Assumed `ASSIST_UI_TOKEN` comes from Secret `aws-assist-ui` key `token` and `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`, matching what `server.py` already reads.
- The design says the destroy job "deletes it directly after" the UI step without naming the mechanism. Assumed the new destroy step runs `aws-assist-tools/deploy/down.sh`, mirroring how the UI's teardown is scripted, and that its step name is added rather than any existing step name changed.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-companion.md#rules-for-every-piece`
- `docs/aws-assist-companion.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-companion.md#done`
- `docs/aws-assist-companion.md#piece-4`

