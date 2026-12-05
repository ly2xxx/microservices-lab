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

cluster_status="$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query 'cluster.status' --output text 2>/dev/null || true)"

echo "## EKS cluster $EKS_CLUSTER_NAME"
echo ""
if [[ -z "$cluster_status" ]]; then
  echo "Cluster does not exist."
  exit 0
fi

echo "- Cluster status: $cluster_status"
echo ""
echo "### Node groups"
echo ""

nodegroups_raw="$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text 2>/dev/null || true)"
nodegroups=()
if [[ -n "$nodegroups_raw" ]]; then
  read -r -a nodegroups <<< "$nodegroups_raw"
fi

active_found=0
for name in "${nodegroups[@]:-}"; do
  [[ -n "$name" ]] || continue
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
if (( ${#nodegroups[@]} == 0 )); then
  echo "- none"
fi

if [[ "$cluster_status" == "ACTIVE" && "$active_found" == "0" ]]; then
  echo ""
  echo '> **Idle cost warning:** the cluster is ACTIVE but has no ACTIVE node group. It bills about $0.10/hour. Run the destroy workflow (or `terraform destroy`) to stop the charges.'
fi
exit 0
