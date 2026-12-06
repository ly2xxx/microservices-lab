<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#piece-1@9a44232 -->
## Summary
A gateway-route `gco dev` run with `llm: litellm` now validates the repository secrets and `gco` source early, deploys or updates the LiteLLM gateway through `scripts/litellm-up.sh`, and verifies the instance can reach the gateway before the run continues. The gateway manifest and apply script gain a startup probe and config-checksum rollout trigger, healthcheck pods become unique per run, and the personal-instance documentation and tests are updated.

## Behaviour
1. Given action `up` and `inputs.llm != 'direct'`, when either `LITELLM_MASTER_KEY` or `LITELLM_OLLAMA_API_KEY` is empty, then `Validate up inputs` exits non-zero and prints exactly `::error::Add the LITELLM_MASTER_KEY and LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct.`
2. Given action `up` and `inputs.llm == 'direct'`, when both LiteLLM repository secrets are empty, then `Validate up inputs` does not fail for missing LiteLLM secrets.
3. Given action `up` and `inputs.llm != 'direct'`, when `gco-src/llm_route.py` is absent after `Checkout gco source`, then `Check gco supports LiteLLM` exits non-zero and prints exactly `::error::gco ref <ref> has no llm_route.py, so it cannot use LiteLLM; build a newer ref or use llm: direct.` with the selected `gco` ref substituted for `<ref>`.
4. Given action `up`, `inputs.llm != 'direct'`, and `gco-src/llm_route.py` exists, when `Check gco supports LiteLLM` runs, then it succeeds and does not print the unsupported-source error.
5. Given the gateway route, when the workflow YAML is read, then `Check gco supports LiteLLM` is immediately after `Checkout gco source`, `Deploy LiteLLM gateway` is immediately after `Check gco supports LiteLLM`, and both occur before `Start or update gco dev instance with LiteLLM`.
6. Given the `Deploy LiteLLM gateway` step, when the workflow YAML is read, then it has `if: inputs.action == 'up' && inputs.llm != 'direct'`, environment entries for `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY` from the corresponding repository secrets, and `run: bash ./scripts/litellm-up.sh`.
7. Given required keys are set and a fake `kubectl` records calls, when `scripts/litellm-up.sh` runs, then it creates/applies the `llm` namespace, applies Secret `litellm-secrets`, applies the rendered `kubernetes/litellm.yaml`, and runs `kubectl rollout status deployment/litellm -n llm --timeout=300s`, in that order.
8. Given `scripts/litellm-up.sh` applies Secret `litellm-secrets`, when its recorded Secret input is read, then the Secret is in namespace `llm` with keys `LITELLM_MASTER_KEY` and `OLLAMA_API_KEY`.
9. Given `scripts/litellm-up.sh` runs with non-empty secret values, when stdout and stderr are captured, then neither `LITELLM_MASTER_KEY` nor `LITELLM_OLLAMA_API_KEY` value appears.
10. Given any one of `LITELLM_SCORECARD_MODEL`, `LITELLM_SUMMARY_MODEL`, `LITELLM_MASTER_KEY`, or `LITELLM_OLLAMA_API_KEY` changes, when `scripts/litellm-up.sh` renders `kubernetes/litellm.yaml`, then `LITELLM_CONFIG_CHECKSUM` is the first 16 hex characters of `sha256sum` over the two model names and both keys and the rendered pod template annotation `checksum/config` changes.
11. Given `kubernetes/litellm.yaml`, when the `Deployment/litellm` pod template is parsed, then it has annotation `checksum/config: "${LITELLM_CONFIG_CHECKSUM}"`.
12. Given `kubernetes/litellm.yaml`, when the `litellm` container is parsed, then it has a `startupProbe` with `httpGet.path: /health/liveliness`, `httpGet.port: 4000`, `periodSeconds: 5`, and `failureThreshold: 60`.
13. Given `scripts/litellm-up.sh` reaches its smoke test, when its recorded `kubectl run` call is read, then the smoke-test pod name is `litellm-healthcheck-<unique suffix>` generated for that run, and the script does not run `kubectl delete pod litellm-healthcheck` for a fixed name.
14. Given the `Check instance reaches LiteLLM` step, when the workflow YAML is read, then it is immediately after `Smoke test instance` and runs `kubectl exec -n "$NAMESPACE" deploy/gco -- python -c` opening `http://litellm.llm.svc.cluster.local:4000/health/liveliness` with a 10 s timeout.
15. Given the gateway route and a reachable LiteLLM URL, when `Check instance reaches LiteLLM` runs, then it exits 0.
16. Given the gateway route and an unreachable LiteLLM URL, when `Check instance reaches LiteLLM` runs, then it exits 1 and prints exactly `::error::The instance cannot reach the LiteLLM gateway.`
17. Given the README, when `## Personal gco instances` is read, then it documents the `llm` input, that the gateway route deploys the gateway, and the repository secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`.
18. Given `tests/test_litellm_gateway.py`, when the tests run, then they cover the namespace/Secret/manifest/rollout order, unique healthcheck pod, checksum changes with a key or model, and the startup probe.
19. Given `tests/test_gco_dev_llm.py`, when the tests run, then the preflight tests are replaced by tests for the missing-secret failure, `Check gco supports LiteLLM`, `Deploy LiteLLM gateway`, and `Check instance reaches LiteLLM` using fake `kubectl` and files.
20. Given `tests/test_gco_dev_workflow.py::test_secrets_expressions_are_only_in_env_blocks`, when it runs, then `LITELLM_OLLAMA_API_KEY` is in the allowed set of secrets.
21. Given the full test suite, when it runs without network access, secrets or a cluster, then all existing tests pass.

## Interfaces
**`scripts/litellm-up.sh`**
- Required environment variables, unchanged: `LITELLM_MASTER_KEY` (string) and `LITELLM_OLLAMA_API_KEY` (string). If either is missing or empty, print `set <name>` to stderr and exit 2 before any `kubectl` call.
- Optional environment variables, unchanged: `LITELLM_SCORECARD_MODEL` (string, default `gemma4:31b-cloud`) and `LITELLM_SUMMARY_MODEL` (string, default `gemma4:31b-cloud`).
- New exported variable for rendering: `LITELLM_CONFIG_CHECKSUM` (string), the first 16 hex characters of `sha256sum` over the two model names and both keys. It is included in the `envsubst` variable list together with `${LITELLM_SCORECARD_MODEL}` and `${LITELLM_SUMMARY_MODEL}`.
- Apply order becomes: `kubectl create namespace llm --dry-run=client -o yaml | kubectl apply -f -`; then the Secret `litellm-secrets` with keys `LITELLM_MASTER_KEY` and `OLLAMA_API_KEY`; then `envsubst ... < kubernetes/litellm.yaml | kubectl apply -f -`; then `kubectl rollout status deployment/litellm -n llm --timeout=300s`.
- Smoke-test pod becomes `litellm-healthcheck-<unique suffix>` (for example `litellm-healthcheck-$(date +%s)-$RANDOM`) in namespace `llm`, image `curlimages/curl:8.11.1`, command `curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness`. The fixed-name `kubectl delete pod litellm-healthcheck` call is removed.

**`kubernetes/litellm.yaml`**
- Add to the `Deployment/litellm` pod template metadata: annotation `checksum/config: "${LITELLM_CONFIG_CHECKSUM}"`.
- Add to the `litellm` container: `startupProbe` with `httpGet.path: /health/liveliness`, `httpGet.port: 4000`, `periodSeconds: 5`, `failureThreshold: 60`.

**`.github/workflows/gco-dev.yaml`**
- `Validate up inputs` adds environment entries `LLM_ROUTE: ${{ inputs.llm }}`, `LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}`, and `LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}`. On the gateway route, an empty value for either secret prints `::error::Add the LITELLM_MASTER_KEY and LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct.` and exits non-zero.
- Remove `Preflight LiteLLM gateway`.
- Add `Check gco supports LiteLLM` with `if: inputs.action == 'up' && inputs.llm != 'direct'`, immediately after `Checkout gco source`. It fails unless `gco-src/llm_route.py` exists, with `::error::gco ref <ref> has no llm_route.py, so it cannot use LiteLLM; build a newer ref or use llm: direct.`
- Add `Deploy LiteLLM gateway` with `if: inputs.action == 'up' && inputs.llm != 'direct'`, immediately after `Check gco supports LiteLLM`. It passes `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY` from repository secrets and runs `bash ./scripts/litellm-up.sh`.
- Add `Check instance reaches LiteLLM` with `if: inputs.action == 'up' && inputs.llm != 'direct'`, immediately after `Smoke test instance`. It uses `kubectl exec -n "$NAMESPACE" deploy/gco -- python -c` to open `http://litellm.llm.svc.cluster.local:4000/health/liveliness` with a 10 s timeout; on failure it prints `::error::The instance cannot reach the LiteLLM gateway.` and exits 1.
- `Write job summary` remains last.

**`README.md`**
- Under `## Personal gco instances`, document the `llm` input, that a gateway-route run deploys the gateway, and the repository secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`.

**Tests**
- `tests/test_litellm_gateway.py`: update existing coverage for apply order, unique healthcheck pod, checksum changes with a key or model, and startup probe.
- `tests/test_gco_dev_llm.py`: replace the preflight tests (`test_litellm_preflight_checks_deployment_and_has_failure_message`, `test_litellm_preflight_fails_only_without_the_deployment`, `test_direct_skips_litellm_preflight`, and `test_litellm_preflight_runs_after_kubeconfig_before_litellm_start`) with tests for `Check gco supports LiteLLM`, `Deploy LiteLLM gateway`, and `Check instance reaches LiteLLM`.
- `tests/test_gco_dev_workflow.py`: add `LITELLM_OLLAMA_API_KEY` to the allowed set in `test_secrets_expressions_are_only_in_env_blocks`.

## Out of scope
- TLS or a domain name for the UI, SSO, LiteLLM virtual keys created by code, RDS, changes in `ly2xxx/gco`, Karpenter, or a second LiteLLM replica.
- The database, UI Service, and any LiteLLM console piece beyond this gateway-deployment piece.
- Changes to the `llm: direct` route.
- New public Services, Ingresses, or NetworkPolicy changes beyond the existing private gateway manifest.
- Changes to `.github/workflows/deploy.yaml` step ordering or new deploy steps; its existing `Deploy LiteLLM gateway` step continues to call the updated script.

## Open questions
None
