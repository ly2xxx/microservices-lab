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

# Only "not found" means there is no cluster; any other error (permissions, network) stops the step.
if ! cluster_error="$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" 2>&1 >/dev/null)"; then
  if [[ "$cluster_error" == *ResourceNotFoundException* ]]; then
    echo "Cluster $EKS_CLUSTER_NAME does not exist; nothing to reconcile"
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
  if is_state_nodegroup "$name"; then
    continue
  fi
  status="$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$name" --region "$AWS_REGION" --query 'nodegroup.status' --output text)"
  case "$status" in
    CREATE_FAILED | DEGRADED | DELETE_FAILED)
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
      echo "deleted $name ($status)"
      ;;
    *)
      echo "::error::Node group $name ($status) exists on $EKS_CLUSTER_NAME but not in Terraform state. Import it with: terraform import aws_eks_node_group.default $EKS_CLUSTER_NAME:$name"
      exit 1
      ;;
  esac
done
exit 0
