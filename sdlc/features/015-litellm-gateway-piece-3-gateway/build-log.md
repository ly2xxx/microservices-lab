# Build log: 015-litellm-gateway-piece-3-gateway

## Phase 1: LiteLLM manifest and manifest tests

- Files: `kubernetes/litellm.yaml`, `tests/test_litellm_gateway.py`. PR #107.
- Verify: `python -m pytest tests/test_litellm_gateway.py -v` → 10 passed. The manifest parses as YAML (Namespace, ConfigMap, Deployment, Service, NetworkPolicy).
- Deviations: a header comment and an image comment; the pod also sets `seccompProfile: RuntimeDefault` and the container drops `ALL` capabilities (hardening the spike's read-only, non-root run allows); extra checks that the NetworkPolicy has no Egress rule (LiteLLM must reach ollama.com) and that nothing is public (`test_manifest_has_no_public_service`).

## Phase 2: LiteLLM apply script and script tests

- Files: `scripts/litellm-up.sh`, `tests/test_litellm_gateway.py`. PR #108.
- Verify: `python -m pytest tests/test_litellm_gateway.py -v` → 19 passed.
- Deviations: the smoke-test image is pinned (`curlimages/curl:8.11.1`, not the untagged `latest`); the fake kubectl reads stdin before taking its call number under `flock` (the `create | apply` pair runs at once); the two failure tests are one parametrized test.

## Phase 3: Deploy workflow step and workflow tests

- Files: `.github/workflows/deploy.yaml`, `tests/test_litellm_gateway.py`. PR #109.
- Verify: `python -m pytest tests/test_litellm_gateway.py -v` → passed; whole pytest suite 271 passed; full feature verification against `epic/litellm-gateway` PASSED. The workflow parses as YAML.
- Deviations: the skip message is a `::notice::` annotation; a comment above the step; the order test is scoped to the deploy job and checks the step is immediately after `Deploy to EKS`; the run block is executed with `bash -e` against a fake script; also checks no `secrets.` in the run text.
- Not testable here: the gateway on EKS — whether the VPC CNI NetworkPolicy lets the kubelet's health probes through, the pod's real memory under load, and calls from a gco dev namespace (piece 4).

## After the pipeline's security scan

- gitleaks flagged the made-up test values `master-unique-123` / `ollama-unique-456` (`tests/test_litellm_gateway.py:179-180`, the no-secrets-printed test) as generic API keys. False positives: their fingerprints are in `.gitleaksignore`, added on the epic branch (outside this plan's targets) and merged into this feature.
