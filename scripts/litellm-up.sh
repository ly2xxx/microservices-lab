#!/usr/bin/env bash
#
# Applies the LiteLLM namespace, the gp3 StorageClass, the Secrets, Postgres (waits for it), then
# LiteLLM (waits for rollout), then checks /health/readiness reports the database connected from
# a short-lived pod. Never prints secrets.
#
# Required env: LITELLM_MASTER_KEY, LITELLM_OLLAMA_API_KEY, EKS_CLUSTER_NAME
# Optional env: LITELLM_SCORECARD_MODEL, LITELLM_SUMMARY_MODEL
# Model defaults: gemma4:31b-cloud
#
set -euo pipefail

for name in LITELLM_MASTER_KEY LITELLM_OLLAMA_API_KEY EKS_CLUSTER_NAME; do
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

# Volumes from this class carry microservices-lab/cluster=<cluster>, for the destroy job's sweep.
envsubst '${EKS_CLUSTER_NAME}' < kubernetes/storage-class.yaml | kubectl apply -f -

kubectl create secret generic litellm-secrets \
  --namespace llm \
  --from-literal=LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY}" \
  --from-literal=OLLAMA_API_KEY="${LITELLM_OLLAMA_API_KEY}" \
  --dry-run=client -o yaml | kubectl apply -f -

# The database password is made once and kept: a new one would lock LiteLLM out of the existing
# volume. If a concurrent run created the Secret first, its create fails and the get confirms it.
if ! kubectl get secret litellm-db --namespace llm >/dev/null 2>&1; then
  db_password="$(openssl rand -hex 24)"
  db_url="postgresql://litellm:${db_password}@litellm-db.llm.svc.cluster.local:5432/litellm"
  if ! kubectl create secret generic litellm-db \
      --namespace llm \
      --from-literal=POSTGRES_PASSWORD="${db_password}" \
      --from-literal=DATABASE_URL="${db_url}" >/dev/null; then
    kubectl get secret litellm-db --namespace llm >/dev/null
  fi
  unset db_password db_url
fi

kubectl apply -f kubernetes/litellm-db.yaml
kubectl rollout status statefulset/litellm-db -n llm --timeout=300s

envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL} ${LITELLM_CONFIG_CHECKSUM}' < kubernetes/litellm.yaml | kubectl apply -f -

kubectl rollout status deployment/litellm -n llm --timeout=300s

# A name per run, so two runs at once (deploy and gco dev) never collide. Readiness reports the
# database connection; the body is checked, never printed.
healthcheck_pod="litellm-healthcheck-$(date +%s)-${RANDOM}"
readiness_body="$(
  kubectl run "${healthcheck_pod}" \
    --namespace llm \
    --image=curlimages/curl:8.11.1 \
    --restart=Never \
    --rm \
    -i \
    --command -- \
    curl -fsS http://litellm.llm.svc.cluster.local:4000/health/readiness
)"
if [[ "${readiness_body}" != *'"db":"connected"'* ]]; then
  echo "LiteLLM readiness did not report db connected" >&2
  exit 1
fi
