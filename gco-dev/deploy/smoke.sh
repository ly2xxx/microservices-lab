#!/usr/bin/env bash
#
# Smoke-tests a gco dev instance: passes once /_stcore/health answers "ok" and / answers
# HTTP 200, retrying for up to SMOKE_TIMEOUT_SECONDS (default 120). Otherwise it fails
# with the last health body and status it saw.
#
# Usage: gco-dev/deploy/smoke.sh <base url>
#
set -euo pipefail

if [ "$#" -lt 1 ] || [ -z "${1:-}" ]; then
  echo "usage: $0 <base url>" >&2
  exit 2
fi

base_url="${1%/}"
SMOKE_TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-120}"
SMOKE_INTERVAL_SECONDS="${SMOKE_INTERVAL_SECONDS:-5}"
deadline=$((SECONDS + SMOKE_TIMEOUT_SECONDS))

while :; do
  health="$(curl -fsS --max-time 10 "${base_url}/_stcore/health" 2>/dev/null || true)"
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "${base_url}/" 2>/dev/null || true)"
  code="${code:-000}"
  last="health='${health}' root_status='${code}'"
  if [ "${health}" = "ok" ] && [ "${code}" = "200" ]; then
    exit 0
  fi
  remaining=$((deadline - SECONDS))
  if [ "${remaining}" -le 0 ]; then
    echo "gco dev smoke test failed: ${last}" >&2
    exit 1
  fi
  sleep "$(( SMOKE_INTERVAL_SECONDS < remaining ? SMOKE_INTERVAL_SECONDS : remaining ))"
done
