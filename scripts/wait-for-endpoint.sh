#!/usr/bin/env bash
set -euo pipefail

if [ -z "${SERVICE:-}" ]; then
  echo "SERVICE is required" >&2
  exit 2
fi

NAMESPACE="${NAMESPACE:-default}"
TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-600}"
INTERVAL_SECONDS="${INTERVAL_SECONDS:-15}"

deadline=$((SECONDS + TIMEOUT_SECONDS))

while :; do
  if ! host="$(kubectl get svc "${SERVICE}" --namespace "${NAMESPACE}" -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null)"; then
    echo "kubectl failed while looking up service ${SERVICE} in namespace ${NAMESPACE}" >&2
    exit 1
  fi

  if [ -n "${host}" ]; then
    printf 'http://%s\n' "${host}"
    exit 0
  fi

  remaining=$((deadline - SECONDS))
  if [ "${remaining}" -le 0 ]; then
    echo "Timed out waiting for LoadBalancer host for service ${SERVICE} in namespace ${NAMESPACE}" >&2
    exit 1
  fi

  if [ "${INTERVAL_SECONDS}" -lt "${remaining}" ]; then
    sleep "${INTERVAL_SECONDS}"
  else
    sleep "${remaining}"
  fi
done
