#!/usr/bin/env bash
#
# Before `terraform plan`: deletes node groups that exist on the cluster but not in Terraform
# state when they are broken (CREATE_FAILED, DEGRADED, DELETE_FAILED), so a run that was
# cancelled mid-create can't block the next one. A healthy node group outside state stops the
# run with the `terraform import` command instead of being deleted.
#
# Required env: AWS_REGION, EKS_CLUSTER_NAME. Optional: STATE_NODEGROUPS (names in state).
#
set -euo pipefail

for name in AWS_REGION EKS_CLUSTER_NAME; do
  if [[ -z "${!name:-}" ]]; then
    echo "set ${name}" >&2
    exit 2
  fi
done

state_names=()
if [[ -n "${STATE_NODEGROUPS:-}" ]]; then
  read -r -a state_names <<< "${STATE_NODEGROUPS}"
fi

is_state_nodegroup() {
  local wanted="$1" item
  for item in "${state_names[@]:-}"; do
    [[ "$item" == "$wanted" ]] && return 0
  done
  return 1
}

if ! aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
  echo "Cluster $EKS_CLUSTER_NAME does not exist; nothing to reconcile"
  exit 0
fi

nodegroups_raw="$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" --query nodegroups --output text)"
nodegroups=()
if [[ -n "$nodegroups_raw" ]]; then
  read -r -a nodegroups <<< "$nodegroups_raw"
fi

for name in "${nodegroups[@]:-}"; do
  [[ -n "$name" ]] || continue
  if is_state_nodegroup "$name"; then
    continue
  fi
  status="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text)"
  case "$status" in
    CREATE_FAILED | DEGRADED | DELETE_FAILED)
      aws eks delete-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" >/dev/null \
        || echo "Delete request for $name failed; waiting for it to be gone anyway"
      aws eks wait nodegroup-deleted --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION"
      echo "deleted $name ($status)"
      ;;
    *)
      echo "::error::Node group $name ($status) exists on $EKS_CLUSTER_NAME but not in Terraform state. Import it with: terraform import aws_eks_node_group.default $EKS_CLUSTER_NAME:$name"
      exit 1
      ;;
  esac
done
exit 0
