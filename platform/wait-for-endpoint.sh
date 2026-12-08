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

# The controller reports the host as soon as the ELB exists, but its DNS record
# and listeners can lag by a minute or more. Treat the endpoint as ready only
# when the host resolves and answers HTTP below 500.
endpoint_answers() {
  local host="$1" code

  command -v getent >/dev/null 2>&1 || return 0
  getent hosts "${host}" >/dev/null 2>&1 || return 1

  command -v curl >/dev/null 2>&1 || return 0
  code="$(curl -s -o /dev/null --max-time 10 -w '%{http_code}' "http://${host}/" 2>/dev/null || true)"
  [ -n "${code}" ] && [ "${code}" != "000" ] && [ "${code}" -lt 500 ]
}

while :; do
  if ! host="$(kubectl get svc "${SERVICE}" --namespace "${NAMESPACE}" -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null)"; then
    echo "kubectl failed while looking up service ${SERVICE} in namespace ${NAMESPACE}" >&2
    exit 1
  fi

  if [ -n "${host}" ] && endpoint_answers "${host}"; then
    printf 'http://%s\n' "${host}"
    exit 0
  fi

  remaining=$((deadline - SECONDS))
  if [ "${remaining}" -le 0 ]; then
    echo "Timed out waiting for a usable LoadBalancer endpoint for service ${SERVICE} in namespace ${NAMESPACE}" >&2
    exit 1
  fi

  if [ "${INTERVAL_SECONDS}" -lt "${remaining}" ]; then
    sleep "${INTERVAL_SECONDS}"
  else
    sleep "${remaining}"
  fi
done
