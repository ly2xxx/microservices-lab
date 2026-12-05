#!/usr/bin/env bash
#
# Fails fast when the EKS node instance type can't be launched here: it must be offered in
# every availability zone of the default subnets and, when FREE_TIER_ONLY is not "false",
# be free-tier eligible (an account on the AWS Free plan can launch nothing else).
#
# Required env: AWS_REGION, NODE_INSTANCE_TYPE. Optional: FREE_TIER_ONLY (default true).
#
set -euo pipefail

if [[ -z "${AWS_REGION:-}" ]]; then
  echo "set AWS_REGION" >&2
  exit 2
fi

if [[ -z "${NODE_INSTANCE_TYPE:-}" ]]; then
  echo "set NODE_INSTANCE_TYPE" >&2
  exit 2
fi

default_azs_raw="$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].AvailabilityZone' --output text)"
read -r -a default_azs <<< "$default_azs_raw"
if (( ${#default_azs[@]} == 0 )); then
  echo "::error::No default subnets found in $AWS_REGION, so instance type $NODE_INSTANCE_TYPE can't be checked (the cluster needs them)"
  exit 1
fi

offered_azs_raw="$(aws ec2 describe-instance-type-offerings --location-type availability-zone --filters "Name=instance-type,Values=$NODE_INSTANCE_TYPE" --query 'InstanceTypeOfferings[].Location' --output text)"
read -r -a offered_azs <<< "$offered_azs_raw"

missing_azs=()
for az in "${default_azs[@]}"; do
  found=false
  for offered in "${offered_azs[@]}"; do
    if [[ "$offered" == "$az" ]]; then
      found=true
      break
    fi
  done
  if [[ "$found" == false ]]; then
    missing_azs+=("$az")
  fi
done

if (( ${#missing_azs[@]} > 0 )); then
  joined_missing="$(printf '%s, ' "${missing_azs[@]}")"
  joined_missing="${joined_missing%, }"
  echo "::error::Instance type $NODE_INSTANCE_TYPE is not offered in availability zone(s): $joined_missing"
  exit 1
fi

if [[ "${FREE_TIER_ONLY:-true}" != "false" ]]; then
  # --output text prints the boolean as True/False (JSON output would print true/false).
  eligibility="$(aws ec2 describe-instance-types --instance-types "$NODE_INSTANCE_TYPE" --query 'InstanceTypes[0].FreeTierEligible' --output text)"
  if [[ "${eligibility,,}" != "true" ]]; then
    echo "::error::Instance type $NODE_INSTANCE_TYPE is not free-tier eligible (FreeTierEligible: $eligibility)"
    exit 1
  fi
  echo "Instance type $NODE_INSTANCE_TYPE is offered in every default-subnet availability zone and is free-tier eligible"
else
  echo "Instance type $NODE_INSTANCE_TYPE is offered in every default-subnet availability zone"
fi
