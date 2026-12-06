#!/usr/bin/env bash
#
# Applies the LiteLLM namespace, Secret and manifest (in that order), waits for rollout,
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

# A changed model or key changes the pod template, so the pods roll and pick it up.
LITELLM_CONFIG_CHECKSUM="$(
  printf '%s\n%s\n%s\n%s\n' \
    "${LITELLM_SCORECARD_MODEL}" \
    "${LITELLM_SUMMARY_MODEL}" \
    "${LITELLM_MASTER_KEY}" \
    "${LITELLM_OLLAMA_API_KEY}" | sha256sum | cut -c1-16
)"
export LITELLM_CONFIG_CHECKSUM

# Namespace and Secret first, so the pods never start without their keys.
kubectl create namespace llm --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic litellm-secrets \
  --namespace llm \
  --from-literal=LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY}" \
  --from-literal=OLLAMA_API_KEY="${LITELLM_OLLAMA_API_KEY}" \
  --dry-run=client -o yaml | kubectl apply -f -

envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL} ${LITELLM_CONFIG_CHECKSUM}' < kubernetes/litellm.yaml | kubectl apply -f -

kubectl rollout status deployment/litellm -n llm --timeout=300s

# A name per run, so two runs at once (deploy and gco dev) never collide.
healthcheck_pod="litellm-healthcheck-$(date +%s)-${RANDOM}"
kubectl run "${healthcheck_pod}" \
  --namespace llm \
  --image=curlimages/curl:8.11.1 \
  --restart=Never \
  --rm \
  -i \
  --command -- curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness
