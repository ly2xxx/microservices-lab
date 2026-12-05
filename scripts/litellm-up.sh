#!/usr/bin/env bash
#
# Applies the private LiteLLM gateway manifest and Secret, waits for rollout,
# then smoke-tests /health/liveliness from a short-lived pod. Never prints secrets.
#
# Required env: LITELLM_MASTER_KEY, LITELLM_OLLAMA_API_KEY
# Optional env: LITELLM_SCORECARD_MODEL, LITELLM_SUMMARY_MODEL
# Model defaults: gemma4:31b-cloud
#
set -euo pipefail

for name in LITELLM_MASTER_KEY LITELLM_OLLAMA_API_KEY; do
  if [ -z "${!name:-}" ]; then
    echo "set ${name}" >&2
    exit 2
  fi
done

: "${LITELLM_SCORECARD_MODEL:=gemma4:31b-cloud}"
: "${LITELLM_SUMMARY_MODEL:=gemma4:31b-cloud}"
export LITELLM_SCORECARD_MODEL LITELLM_SUMMARY_MODEL

envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL}' < kubernetes/litellm.yaml | kubectl apply -f -

kubectl create secret generic litellm-secrets \
  --namespace llm \
  --from-literal=LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY}" \
  --from-literal=OLLAMA_API_KEY="${LITELLM_OLLAMA_API_KEY}" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl rollout status deployment/litellm -n llm --timeout=300s

# A pod left by an aborted run would make 'kubectl run' fail with AlreadyExists.
kubectl delete pod litellm-healthcheck --namespace llm --ignore-not-found --wait=true
kubectl run litellm-healthcheck \
  --namespace llm \
  --image=curlimages/curl:8.11.1 \
  --restart=Never \
  --rm \
  -i \
  --command -- curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness
