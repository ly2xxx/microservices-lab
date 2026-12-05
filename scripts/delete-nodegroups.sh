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

if ! aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  echo "Cluster $EKS_CLUSTER_NAME does not exist; no node groups to delete"
  exit 0
fi

nodegroups_raw="$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text)"
nodegroups=()
if [[ -n "$nodegroups_raw" ]]; then
  read -r -a nodegroups <<< "$nodegroups_raw"
fi

for name in "${nodegroups[@]:-}"; do
  [[ -n "$name" ]] || continue
  # A group already DELETING rejects the request; waiting still finishes the job.
  aws eks delete-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" >/dev/null \
    || echo "Delete request for $name failed; waiting for it to be gone anyway"
  aws eks wait nodegroup-deleted --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"
  echo "deleted $name"
done
exit 0
