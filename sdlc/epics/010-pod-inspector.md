# Pod inspector: status

Design: [`docs/pod-inspector.md`](../../docs/pod-inspector.md) · Base branch: `epic/pod-inspector` (one pull request into `main` at the end) · State: complete (awaiting the final pull request)

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The pod log browser app | microservices-lab | 024-pod-inspector-piece-1-pod-log | #179 | #184 | merged |
| 2: Deploy and destroy with the cluster | microservices-lab | 025-pod-inspector-piece-2-deploy-and | #186 | #191 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: a new microservices-lab module to investigate EKS pod issues, starting with a simple GUI
  for browsing pod logs (a proof of concept), deployed and removed by the EKS deploy/destroy workflow, ideally
  with no new Actions secret or variable, self-contained, compact and well structured. The user merges only
  the final epic pull request.
- Made here: the module is `pod-inspector/`, Python standard library only (no image build, ECR repository or
  Terraform change): the code ships in a ConfigMap and runs on a pinned `python:3.13-alpine`; read-only RBAC
  (`get`/`list` namespaces and pods, `get` pods/log); login is HTTP Basic with the existing
  `LITELLM_MASTER_KEY` (no new secret); exposure follows the existing `DEPLOY_PROFILE`: dev and a key → an
  internet-facing NLB with a warning, production or no key → no load balancer (`kubectl port-forward`); no new
  CIDR variable; the destroy job deletes it and sweeps its NLB by reusing `scripts/sweep-litellm-ui-lb.sh` with
  `SERVICE_NAME`.

## Next

Both pieces are merged into `epic/pod-inspector`. One pull request takes the epic into `main` (removing the
`base:` line from `.github/workflows/sdlc.yml`), for the owner to review and merge.

## Deviations and follow-ups

- Piece 1: routes are functions registered with `@route(path)` in `make_handler`; `tail` must be ASCII digits; the
  page adds a Reload pods button and counts. After the Ollama review (#185): every HTTP method reaches `_handle`
  (TRACE and others got 501 without the headers), upstream 402 keeps its status, `tail=00001` is accepted, and a
  bad CA file gives 502 instead of an exception. Checked by hand in Chromium against a fake API (desktop and
  phone). Not testable here: the real API's TLS and RBAC (piece 2).

- Piece 2: `Deploy pod inspector` runs directly after `Deploy LiteLLM gateway`, not directly after the controller
  install: `tests/test_aws_load_balancer_controller.py` and `tests/test_litellm_gateway.py` pin the LiteLLM step there
  (the design's Facts had missed them; the document now says so). The pipeline's runner has no PyYAML, so the
  parsed-manifest tests skip there and a text test pins the same details. After the Ollama review (#192): the
  ConfigMap rendering ends a last line that has no newline (`awk`), and the text test also covers `runAsUser`, the
  Secret reference, probes, resources and the public Service's ports. Not testable here: a real cluster (RBAC, the
  image on a node, the NLB and its deletion) — no Docker daemon or cluster in the sandbox.
