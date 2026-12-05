<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-3@3d452b8 -->
## Summary
This change adds a private in-cluster LiteLLM gateway for gco dev instances in namespace `llm`, with `scorecard-vision` and `summary` aliases, a ClusterIP Service on port 4000, and ingress limited to `gco-dev` namespaces and `llm`. It adds `kubernetes/litellm.yaml`, `scripts/litellm-up.sh`, an optional deploy-job step after `Deploy to EKS`, and `tests/test_litellm_gateway.py`; the deploy step notices and skips when `LITELLM_MASTER_KEY` is empty.

## Behaviour
1. Given `kubernetes/litellm.yaml`, when the YAML documents are parsed, then it contains a Namespace named `llm`.
2. Given `kubernetes/litellm.yaml`, when ConfigMap `litellm-config` in `llm` is inspected, then its data key `config.yaml` contains model aliases `scorecard-vision` and `summary`, `litellm_params.model` values `ollama_chat/${LITELLM_SCORECARD_MODEL}` and `ollama_chat/${LITELLM_SUMMARY_MODEL}`, `api_base: https://ollama.com`, `api_key: os.environ/OLLAMA_API_KEY`, and `general_settings.master_key: os.environ/LITELLM_MASTER_KEY`.
3. Given `kubernetes/litellm.yaml`, when the `litellm` Deployment is inspected, then it has one replica, image `ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f`, args `--config /app/config.yaml --port 4000`, and `envFrom` Secret `litellm-secrets`.
4. Given `kubernetes/litellm.yaml`, when the `litellm` Deployment volumes are inspected, then ConfigMap `litellm-config` key `config.yaml` is mounted read-only at `/app/config.yaml` and an `emptyDir` is mounted at `/tmp`.
5. Given `kubernetes/litellm.yaml`, when the `litellm` Deployment security contexts are inspected, then the pod has `runAsNonRoot: true`, and the container has `readOnlyRootFilesystem: true` and `allowPrivilegeEscalation: false`.
6. Given `kubernetes/litellm.yaml`, when the `litellm` container resources are inspected, then requests are `cpu: 100m` and `memory: 1Gi`, and the limit is `memory: 1536Mi`.
7. Given `kubernetes/litellm.yaml`, when the `litellm` container probes are inspected, then readiness uses `httpGet /health/readiness` on port 4000 and liveness uses `httpGet /health/liveliness` on port 4000.
8. Given `kubernetes/litellm.yaml`, when the `litellm` Service is inspected, then it is type `ClusterIP`, its selector matches the `litellm` Deployment pod labels, and it exposes port 4000 with targetPort 4000.
9. Given `kubernetes/litellm.yaml`, when the NetworkPolicy selecting the `litellm` pods is inspected, then it allows ingress on TCP port 4000 only from a namespaceSelector matching `app.kubernetes.io/part-of: gco-dev` and from a namespaceSelector matching `kubernetes.io/metadata.name: llm`.
10. Given `scripts/litellm-up.sh`, when it runs with either `LITELLM_MASTER_KEY` or `LITELLM_OLLAMA_API_KEY` unset, then it exits non-zero before any `kubectl` call.
11. Given `scripts/litellm-up.sh`, when `LITELLM_SCORECARD_MODEL` and `LITELLM_SUMMARY_MODEL` are unset or empty, then it renders both aliases with `gemma4:31b-cloud`; when either is set, it renders that value instead of the placeholder.
12. Given `scripts/litellm-up.sh`, when it runs with the required env, then it applies the rendered `kubernetes/litellm.yaml` (including Namespace `llm`), then applies Secret `litellm-secrets` in `llm` with key `LITELLM_MASTER_KEY` from env `LITELLM_MASTER_KEY` and key `OLLAMA_API_KEY` from env `LITELLM_OLLAMA_API_KEY`.
13. Given `scripts/litellm-up.sh`, when it runs with secret values set, then neither stdout nor stderr contains either secret value.
14. Given `scripts/litellm-up.sh`, when the manifest and Secret apply successfully, then it waits for the `litellm` Deployment rollout in `llm` and fails if the rollout fails.
15. Given `scripts/litellm-up.sh`, when the rollout succeeds, then it runs a short-lived pod in `llm` that requests `http://litellm.llm.svc.cluster.local:4000/health/liveliness` and fails the script if that check fails.
16. Given `.github/workflows/deploy.yaml`, when the deploy job steps are inspected, then step `Deploy LiteLLM gateway` appears after `Deploy to EKS`, passes `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY` in `env:`, and invokes `scripts/litellm-up.sh`.
17. Given `.github/workflows/deploy.yaml`, when the `Deploy LiteLLM gateway` step runs with an empty `LITELLM_MASTER_KEY`, then it prints a notice and exits successfully without invoking `scripts/litellm-up.sh`.
18. Given the new test module `tests/test_litellm_gateway.py`, when pytest collects and runs it, then all collected tests pass without network access, secrets, or manual steps.
19. Given the existing test suite, when it runs after this change, then it still passes.

## Interfaces

**New file: `kubernetes/litellm.yaml`**

- Namespace: `llm`.
- ConfigMap: `litellm-config` in namespace `llm`, data key `config.yaml`, containing:
  - `model_list` entry with `model_name: scorecard-vision`, `litellm_params.model: ollama_chat/${LITELLM_SCORECARD_MODEL}`, `api_base: https://ollama.com`, `api_key: os.environ/OLLAMA_API_KEY`.
  - `model_list` entry with `model_name: summary`, `litellm_params.model: ollama_chat/${LITELLM_SUMMARY_MODEL}`, `api_base: https://ollama.com`, `api_key: os.environ/OLLAMA_API_KEY`.
  - `general_settings.master_key: os.environ/LITELLM_MASTER_KEY`.
- Deployment: `litellm` in namespace `llm`.
  - `replicas: 1`
  - image: `ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f`
  - args: `--config /app/config.yaml --port 4000`
  - `envFrom`: Secret `litellm-secrets`
  - pod securityContext: `runAsNonRoot: true`
  - container securityContext: `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`
  - resources requests: `cpu: 100m`, `memory: 1Gi`; limit: `memory: 1536Mi`
  - readiness probe: `httpGet /health/readiness` port 4000
  - liveness probe: `httpGet /health/liveliness` port 4000
  - volume mount: ConfigMap `litellm-config` key `config.yaml` read-only at `/app/config.yaml`
  - volume mount: `emptyDir` at `/tmp`
- Service: `litellm` in namespace `llm`.
  - type: `ClusterIP`
  - selector: matches the `litellm` Deployment pod labels
  - port: `4000`; targetPort: `4000`
- NetworkPolicy: namespace `llm`, selecting the `litellm` pods, with ingress on TCP port 4000 from namespaceSelector `app.kubernetes.io/part-of: gco-dev` and namespaceSelector `kubernetes.io/metadata.name: llm`. NetworkPolicy object name is assumed to be `litellm` (see Open questions).

**New file: `scripts/litellm-up.sh`**

- Shell script; exits `0` on success and non-zero on validation, apply, rollout, or smoke-test failure.
- Required environment:
  - `LITELLM_MASTER_KEY` → Secret key `LITELLM_MASTER_KEY`
  - `LITELLM_OLLAMA_API_KEY` → Secret key `OLLAMA_API_KEY`
- Optional environment:
  - `LITELLM_SCORECARD_MODEL` → default `gemma4:31b-cloud`
  - `LITELLM_SUMMARY_MODEL` → default `gemma4:31b-cloud`
- Renders `kubernetes/litellm.yaml` with `envsubst` restricted to `${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL}`.
- Applies the rendered manifest, then applies Secret `litellm-secrets` in namespace `llm` using `kubectl create secret generic ... --dry-run=client -o yaml | kubectl apply -f -`.
- Waits for `deployment/litellm` rollout in `llm`, then runs the short-lived health-check pod in `llm`.
- Never prints `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, or their Secret values.

**Changed file: `.github/workflows/deploy.yaml`**

- Add deploy-job step named `Deploy LiteLLM gateway` after `Deploy to EKS`.
- Step `env:`:
  - `LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}`
  - `LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}`
- Step shell: if `LITELLM_MASTER_KEY` is empty, print a notice and exit `0` without invoking the script; otherwise run `bash ./scripts/litellm-up.sh`.

**New file: `tests/test_litellm_gateway.py`**

- Pytest module with no production Python API changes. It reads `kubernetes/litellm.yaml` and `.github/workflows/deploy.yaml` as text, runs `scripts/litellm-up.sh` with fake `kubectl`, and runs `bash -n` on the new script.

## Out of scope
- A LiteLLM database or virtual keys.
- A public LiteLLM endpoint, LoadBalancer, or Ingress.
- Karpenter or EKS Auto Mode.
- Changing gco’s default models or production secrets.
- Changing gco application route logic from piece 1 or the Terraform/Cluster Autoscaler work from piece 2.
- Adding model aliases beyond `scorecard-vision` and `summary`.

## Open questions
- The manifest uses `${LITELLM_SCORECARD_MODEL}` and `${LITELLM_SUMMARY_MODEL}`, while the script says models default to `gemma4:31b-cloud`; assumption: `scripts/litellm-up.sh` reads those two environment variables and uses `gemma4:31b-cloud` when they are unset or empty.
- The deploy step is said to pass “the two repo secrets” in `env:`; assumption: their names are `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`.
- The NetworkPolicy object name and pod-selector label are not named; assumption: NetworkPolicy is named `litellm`, and the Deployment, Service, and NetworkPolicy use pod label `app: litellm`.
- The “from `llm` itself” NetworkPolicy source is not named; assumption: it is the namespace selector `kubernetes.io/metadata.name: llm`.
- The smoke-test pod image and command are not named; assumption: a short-lived `curlimages/curl` pod in `llm` runs `curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness`.
- The rollout timeout is not named; assumption: `kubectl rollout status deployment/litellm -n llm --timeout=300s`.
