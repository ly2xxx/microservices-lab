#!/usr/bin/env bash
#
# Applies the LiteLLM namespace, the gp3 StorageClass, the Secrets, Postgres (waits for it), then
# LiteLLM (waits for rollout), then checks /health/readiness reports the database connected from
# a short-lived pod. Never prints secrets.
#
# Required env: LITELLM_MASTER_KEY, LITELLM_OLLAMA_API_KEY, EKS_CLUSTER_NAME
# Optional env: LITELLM_UI_ALLOWED_CIDRS (comma-separated IPv4 CIDRs; the admin UI load balancer is
# applied for them, or deleted when empty)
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

trim_cidr() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

# Validates LITELLM_UI_ALLOWED_CIDRS into UI_CIDRS before any kubectl call; exit 2 on a bad entry.
parse_ui_cidrs() {
  local raw="${LITELLM_UI_ALLOWED_CIDRS:-}" item ip octet
  local -a parts octets
  UI_CIDRS=()
  if [ -z "${raw//[[:space:]]/}" ]; then
    return 0
  fi
  IFS=',' read -r -a parts <<< "$raw"
  for item in "${parts[@]}"; do
    item="$(trim_cidr "$item")"
    if [ -z "$item" ] || ! [[ "$item" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$ ]]; then
      echo "LITELLM_UI_ALLOWED_CIDRS must be comma-separated IPv4 CIDRs: $item" >&2
      exit 2
    fi
    # Any /0 is the whole internet, whatever the address (0.0.0.0/0, 1.2.3.4/0, 00.0.0.0/0).
    if [ "${item#*/}" = "0" ]; then
      echo "LITELLM_UI_ALLOWED_CIDRS must not contain 0.0.0.0/0 or any other /0 range" >&2
      exit 2
    fi
    ip="${item%/*}"
    IFS='.' read -r -a octets <<< "$ip"
    for octet in "${octets[@]}"; do
      if [[ "$octet" =~ ^0[0-9] ]] || ((10#$octet > 255)); then
        echo "LITELLM_UI_ALLOWED_CIDRS has an invalid IPv4 address: $item" >&2
        exit 2
      fi
    done
    UI_CIDRS+=("$item")
  done
}

render_ui_manifest() {
  local ranges="" blocks="" cidr
  for cidr in "${UI_CIDRS[@]}"; do
    ranges+="    - \"${cidr}\""$'\n'
    blocks+="        - ipBlock:"$'\n'"            cidr: \"${cidr}\""$'\n'
  done
  awk -v ranges="$ranges" -v blocks="$blocks" '
    /__LITELLM_UI_SOURCE_RANGES__/ { printf "%s", ranges; next }
    /__LITELLM_UI_IP_BLOCKS__/ { printf "%s", blocks; next }
    { print }
  ' kubernetes/litellm-ui.yaml
}

# The runner is outside the allowed CIDRs, so this waits for the hostname, not for an answer.
wait_for_ui_hostname() {
  local attempt host
  for attempt in $(seq 0 30); do
    if ! host="$(kubectl get service litellm-ui -n llm -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null)"; then
      echo "kubectl failed while reading service litellm-ui" >&2
      exit 1
    fi
    if [ -n "$host" ]; then
      printf '%s\n' "$host"
      return 0
    fi
    if [ "$attempt" -eq 30 ]; then
      break
    fi
    sleep 10
  done
  echo "Timed out after 300s waiting for litellm-ui hostname" >&2
  exit 1
}

apply_or_delete_ui() {
  local host line
  if [ "${#UI_CIDRS[@]}" -eq 0 ]; then
    kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found
    return 0
  fi
  render_ui_manifest | kubectl apply -f -
  host="$(wait_for_ui_hostname)"
  line="LiteLLM console: http://${host}/ui"
  printf '%s\n' "$line"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf '%s\n' "$line" >> "$GITHUB_STEP_SUMMARY"
  fi
}

parse_ui_cidrs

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

apply_or_delete_ui
