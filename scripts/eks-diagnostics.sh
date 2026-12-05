#!/usr/bin/env bash
#
# Markdown for a failed or cancelled setup/destroy job's summary: the cluster's status, each
# node group's status and health issues (where a launch failure such as "not eligible for Free
# Tier" shows up), and a cost warning for an ACTIVE cluster with no ACTIVE node group.
# Never fails once its environment is set: a lookup that fails is simply left out.
#
# Required env: AWS_REGION, EKS_CLUSTER_NAME.
#
set -euo pipefail

for name in AWS_REGION EKS_CLUSTER_NAME; do
  if [[ -z "${!name:-}" ]]; then
    echo "set ${name}" >&2
    exit 2
  fi
done

echo "## EKS cluster $EKS_CLUSTER_NAME"
echo ""
if ! cluster_status="$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query 'cluster.status' --output text 2>&1)"; then
  if [[ "$cluster_status" == *ResourceNotFoundException* ]]; then
    echo "Cluster does not exist."
  else
    echo "Could not describe the cluster: ${cluster_status:0:300}"
  fi
  exit 0
fi

echo "- Cluster status: $cluster_status"
echo ""
echo "### Node groups"
echo ""

list_failed=0
nodegroups_raw="$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text 2>/dev/null)" || list_failed=1
nodegroups=()
if [[ -n "$nodegroups_raw" ]]; then
  # Text output can put each page of results on its own line: read all of it.
  read -r -d '' -a nodegroups <<< "$nodegroups_raw" || true
fi

active_found=0
for name in "${nodegroups[@]:-}"; do
  [[ -n "$name" && "$name" != "None" ]] || continue
  status="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text 2>/dev/null || true)"
  [[ -n "$status" ]] || status="UNKNOWN"
  echo "- $name: $status"
  [[ "$status" == "ACTIVE" ]] && active_found=1
  issues_raw="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.health.issues[].[code,message]' --output text 2>/dev/null || true)"
  while IFS=$'\t' read -r code message; do
    [[ -z "${code:-}" ]] && continue
    echo "  - $code: $message"
  done <<< "$issues_raw"
done
if (( list_failed )); then
  echo "- could not list node groups"
elif (( ${#nodegroups[@]} == 0 )); then
  echo "- none"
fi

# No warning when the list lookup failed: an unknown state isn't "no ACTIVE node group".
if [[ "$cluster_status" == "ACTIVE" && "$active_found" == "0" && "$list_failed" == "0" ]]; then
  echo ""
  echo '> **Idle cost warning:** the cluster is ACTIVE but has no ACTIVE node group. It bills about $0.10/hour. Run the destroy workflow (or `terraform destroy`) to stop the charges.'
fi
exit 0
