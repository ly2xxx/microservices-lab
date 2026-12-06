#!/usr/bin/env bash
#
# Deletes the LiteLLM namespace (its Deployment, Postgres, Services and volume claims) and waits
# until the EBS CSI driver has released every PersistentVolume those claims used, so the destroy
# job does not delete the nodes or the driver while a volume is still being removed.
#
set -euo pipefail

kubectl delete namespace llm --ignore-not-found --wait=true --timeout=600s

# Check every 10 s, for at most 300 s. Tests replace sleep with a no-op.
for attempt in $(seq 0 30); do
  if ! pvs="$(kubectl get pv -o jsonpath='{range .items[?(@.spec.claimRef.namespace=="llm")]}{.metadata.name}{"\n"}{end}')"; then
    echo "kubectl failed while listing PersistentVolumes" >&2
    exit 1
  fi

  if [ -z "${pvs//[[:space:]]/}" ]; then
    exit 0
  fi

  if [ "${attempt}" -eq 30 ]; then
    break
  fi
  sleep 10
done

echo "Timed out after 300s waiting for PersistentVolumes claimed by namespace llm" >&2
exit 1
