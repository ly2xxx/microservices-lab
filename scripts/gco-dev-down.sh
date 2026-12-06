#!/usr/bin/env bash
#
# Destroys one developer's gco dev instance: drops its checkpoint database in the shared Postgres
# (scripts/gco-dev-db.sh; a failure only warns), then deletes the namespace, which removes the
# Deployment, the Secret and the Service (and with it the load balancer).
#
# Required env: NAMESPACE
#
set -euo pipefail

if [ -z "${NAMESPACE:-}" ]; then
  echo "set NAMESPACE" >&2
  exit 2
fi

bash scripts/gco-dev-db.sh drop "${NAMESPACE}" || echo "warning: could not drop the checkpoint database of ${NAMESPACE}" >&2
kubectl delete namespace "${NAMESPACE}" --ignore-not-found --wait=true --timeout=300s
