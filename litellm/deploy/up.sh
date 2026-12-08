#!/usr/bin/env bash
#
# Applies the LiteLLM namespace, the gp3 StorageClass, the Secrets, Postgres (waits for it), then
# LiteLLM (waits for rollout), then checks /health/readiness reports the database connected from
# a short-lived pod. Never prints secrets.
#
# Required env: LITELLM_MASTER_KEY, LITELLM_OLLAMA_API_KEY, EKS_CLUSTER_NAME
# Optional env: DEPLOY_PROFILE (dev or production; dev when unset or empty) and LITELLM_UI_ALLOWED_CIDRS,
# which together decide who reaches the admin console (litellm-ui), before any kubectl call:
#
#   LITELLM_UI_ALLOWED_CIDRS          dev                               production
#   not set or blank                  open to 0.0.0.0/0, with warning   removed (fails closed)
#   off                               removed                           removed
#   CIDR list (203.0.113.7/32,...)    restricted to the list            restricted to the list
#   0.0.0.0/0 (alone or in a list)    open to 0.0.0.0/0, with warning   refused, exit 2
#
# Restrict the console with a comma-separated CIDR list, or remove it with off. When it is open the run
# prints this warning (and a warning line under the console URL in the job summary):
#   ::warning title=LiteLLM console is public::The LiteLLM console is open to the internet (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to remove it.
# Production fails closed: no CIDRs means no console, and 0.0.0.0/0 is refused. Any other /0, a malformed
# CIDR, an empty list item, a leading-zero octet, an octet over 255, or another DEPLOY_PROFILE exits 2.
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

UI_PUBLIC_WARNING="::warning title=LiteLLM console is public::The LiteLLM console is open to the internet (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to remove it."
UI_SUMMARY_WARNING="⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP."

# Resolves who may reach the console into UI_CIDRS, from DEPLOY_PROFILE (dev when unset) and
# LITELLM_UI_ALLOWED_CIDRS, before any kubectl call; exit 2 on a bad value. Empty UI_CIDRS removes the console.
parse_ui_cidrs() {
  local profile="${DEPLOY_PROFILE:-}" raw field cidr ip prefix octet has_open=0
  local -a fields octets valid=()
  UI_CIDRS=()
  profile="$(trim_cidr "$profile")"
  [ -n "$profile" ] || profile=dev
  if [ "$profile" != "dev" ] && [ "$profile" != "production" ]; then
    echo "DEPLOY_PROFILE must be dev or production" >&2
    exit 2
  fi
  UI_PROFILE="$profile"
  raw="$(trim_cidr "${LITELLM_UI_ALLOWED_CIDRS:-}")"
  if [ -z "${raw//[[:space:]]/}" ]; then
    # Not set: a dev console is open to everyone (announced); production fails closed.
    if [ "$profile" = "dev" ]; then
      UI_CIDRS=(0.0.0.0/0)
    fi
    return 0
  fi
  if [ "$raw" = "off" ]; then
    return 0
  fi
  # read -a drops one trailing empty field; the extra comma makes sure it is only ours ("a," stays "a" and "").
  IFS=',' read -r -a fields <<< "${raw},"
  for field in "${fields[@]}"; do
    cidr="$(trim_cidr "$field")"
    if [ -z "$cidr" ]; then
      echo "LITELLM_UI_ALLOWED_CIDRS contains an empty CIDR" >&2
      exit 2
    fi
    if ! [[ "$cidr" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$ ]]; then
      echo "LITELLM_UI_ALLOWED_CIDRS contains an invalid CIDR: $cidr" >&2
      exit 2
    fi
    ip="${cidr%/*}"
    prefix="${cidr#*/}"
    IFS='.' read -r -a octets <<< "$ip"
    for octet in "${octets[@]}"; do
      if { [ "${#octet}" -gt 1 ] && [ "${octet:0:1}" = "0" ]; } || ((10#$octet > 255)); then
        echo "LITELLM_UI_ALLOWED_CIDRS contains an invalid IPv4 octet: $cidr" >&2
        exit 2
      fi
    done
    if [ "$prefix" = "0" ] && [ "$cidr" != "0.0.0.0/0" ]; then
      echo "LITELLM_UI_ALLOWED_CIDRS must not contain a /0 range other than 0.0.0.0/0: $cidr" >&2
      exit 2
    fi
    [ "$cidr" = "0.0.0.0/0" ] && has_open=1
    valid+=("$cidr")
  done
  if [ "$has_open" = 1 ]; then
    if [ "$profile" = "production" ]; then
      echo "LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production" >&2
      exit 2
    fi
    UI_CIDRS=(0.0.0.0/0)
    return 0
  fi
  UI_CIDRS=("${valid[@]}")
}

ui_is_public() {
  [ "${#UI_CIDRS[@]}" -eq 1 ] && [ "${UI_CIDRS[0]}" = "0.0.0.0/0" ]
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
  ' litellm/deploy/litellm-ui.yaml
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
    if ui_is_public; then
      printf '%s\n' "$UI_SUMMARY_WARNING" >> "$GITHUB_STEP_SUMMARY"
    fi
  fi
}

parse_ui_cidrs
if ui_is_public; then
  printf '%s\n' "$UI_PUBLIC_WARNING"
fi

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
envsubst '${EKS_CLUSTER_NAME}' < platform/storage-class.yaml | kubectl apply -f -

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

kubectl apply -f litellm/deploy/litellm-db.yaml
kubectl rollout status statefulset/litellm-db -n llm --timeout=300s

envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL} ${LITELLM_CONFIG_CHECKSUM}' < litellm/deploy/litellm.yaml | kubectl apply -f -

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
