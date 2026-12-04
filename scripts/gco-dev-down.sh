#!/usr/bin/env bash
#
# Destroys one developer's gco dev instance: deleting the namespace removes the
# Deployment, the Secret and the Service (and with it the load balancer).
#
# Required env: NAMESPACE
#
set -euo pipefail

if [ -z "${NAMESPACE:-}" ]; then
  echo "set NAMESPACE" >&2
  exit 2
fi

kubectl delete namespace "${NAMESPACE}" --ignore-not-found --wait=true --timeout=300s
