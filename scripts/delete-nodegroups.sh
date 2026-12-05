#!/usr/bin/env bash
#
# Before `terraform destroy`: deletes every node group on the cluster (whether Terraform state
# knows it or not) and waits until each is gone, because EKS refuses to delete a cluster that
# still has node groups. Does nothing when the cluster doesn't exist.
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

# Only "not found" means there is no cluster; any other error (permissions, network) stops the step.
if ! cluster_error="$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" 2>&1 >/dev/null)"; then
  if [[ "$cluster_error" == *ResourceNotFoundException* ]]; then
    echo "Cluster $EKS_CLUSTER_NAME does not exist; no node groups to delete"
    exit 0
  fi
  echo "::error::Could not describe cluster $EKS_CLUSTER_NAME: $cluster_error"
  exit 1
fi

nodegroups_raw="$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text)"
nodegroups=()
if [[ -n "$nodegroups_raw" ]]; then
  # Text output can put each page of results on its own line: read all of it.
  read -r -d '' -a nodegroups <<< "$nodegroups_raw" || true
fi

for name in "${nodegroups[@]:-}"; do
  [[ -n "$name" && "$name" != "None" ]] || continue
  # A group already DELETING rejects the request; waiting still finishes the job.
  if ! aws eks delete-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" >/dev/null; then
    # Already being deleted is fine (wait below); anything else is a real failure.
    now="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text 2>/dev/null || true)"
    if [[ "$now" != "DELETING" ]]; then
      echo "::error::Could not delete node group $name (status ${now:-unknown})"
      exit 1
    fi
    echo "Node group $name is already being deleted; waiting for it"
  fi
  aws eks wait nodegroup-deleted --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"
  echo "deleted $name"
done
exit 0
