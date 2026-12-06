#!/usr/bin/env bash
#
# Deletes unattached (available) EBS volumes tagged microservices-lab/cluster=$EKS_CLUSTER_NAME,
# which the gp3 StorageClass puts on every volume it creates. Catches volumes a failed or
# interrupted destroy left behind; one line per deleted volume, nothing found is success.
#
set -euo pipefail

if [ -z "${EKS_CLUSTER_NAME:-}" ]; then
  echo "set EKS_CLUSTER_NAME" >&2
  exit 2
fi

volumes="$(aws ec2 describe-volumes \
  --filters \
    "Name=tag:microservices-lab/cluster,Values=${EKS_CLUSTER_NAME}" \
    "Name=status,Values=available" \
  --output json)"

volume_ids="$(printf '%s\n' "${volumes}" | jq -r --arg cluster "${EKS_CLUSTER_NAME}" '
  .Volumes[]
  | select(.State == "available")
  | select(any(.Tags[]?; .Key == "microservices-lab/cluster" and .Value == $cluster))
  | .VolumeId
')"

if [ -z "${volume_ids}" ]; then
  exit 0
fi

while IFS= read -r volume_id; do
  [ -n "${volume_id}" ] || continue
  aws ec2 delete-volume --volume-id "${volume_id}" >/dev/null
  printf 'Deleted EBS volume %s\n' "${volume_id}"
done <<< "${volume_ids}"
