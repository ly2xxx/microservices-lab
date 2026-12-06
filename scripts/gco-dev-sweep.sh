#!/usr/bin/env bash
#
# Deletes gco dev namespaces whose gco-dev/expires-at label is missing,
# non-numeric, or at or before NOW. ALL=1 deletes every listed namespace.
# Prints one line per listed namespace. Never prints Secret values.
#
set -euo pipefail

NOW="${NOW:-$(date +%s)}"
ALL="${ALL:-}"

namespaces="$(kubectl get namespaces -l app.kubernetes.io/part-of=gco-dev -o go-template='{{range .items}}{{.metadata.name}}{{"\t"}}{{index .metadata.labels "gco-dev/expires-at"}}{{"\n"}}{{end}}')"

if [ -z "${namespaces}" ]; then
  exit 0
fi

while IFS=$'\t' read -r namespace expires_at; do
  [ -n "${namespace}" ] || continue

  if [ "${ALL}" = "1" ]; then
    reason="ALL=1"
  elif [ -z "${expires_at}" ] || [ "${expires_at}" = "<no value>" ]; then
    reason="expiry is missing"
  elif ! [[ "${expires_at}" =~ ^[0-9]+$ ]]; then
    reason="expiry is non-numeric"
  elif [ "$((10#${expires_at}))" -le "$((10#${NOW}))" ]; then
    reason="expired at ${expires_at} (now ${NOW})"
  else
    printf '%s kept: expires at %s (now %s)\n' "${namespace}" "${expires_at}" "${NOW}"
    continue
  fi

  # Its checkpoint database first (stdin closed: nothing may read the namespace list); a failure only
  # warns, so one instance never stops the sweep.
  bash scripts/gco-dev-db.sh drop "${namespace}" </dev/null || echo "warning: could not drop the checkpoint database of ${namespace}" >&2
  kubectl delete namespace "${namespace}" --ignore-not-found --wait=true --timeout=300s >/dev/null
  printf '%s deleted: %s\n' "${namespace}" "${reason}"
done <<< "${namespaces}"
