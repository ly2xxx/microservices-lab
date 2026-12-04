#!/usr/bin/env bash
#
# Fails unless the EKS cluster and both ECR repositories exist. Called by the
# `setup` job (for push / action=deploy runs) and again as a safeguard at the
# start of `deploy`, so a deploy never runs against a missing stack.
#
# Required env: AWS_REGION, EKS_CLUSTER_NAME
#
set -euo pipefail

: "${AWS_REGION:?set AWS_REGION}"
: "${EKS_CLUSTER_NAME:?set EKS_CLUSTER_NAME}"
ECR_REPOSITORIES="${ECR_REPOSITORIES:-video-streaming s3-storage}"

if ! aws eks describe-cluster --name "${EKS_CLUSTER_NAME}" --region "${AWS_REGION}" >/dev/null 2>&1; then
  echo "::error::EKS cluster '${EKS_CLUSTER_NAME}' not found. Run this workflow manually with action=setup first."
  exit 1
fi

for repo in ${ECR_REPOSITORIES}; do
  if ! aws ecr describe-repositories --repository-names "${repo}" --region "${AWS_REGION}" >/dev/null 2>&1; then
    echo "::error::ECR repository '${repo}' not found. Run this workflow manually with action=setup first."
    exit 1
  fi
done

echo "Cluster '${EKS_CLUSTER_NAME}' and ECR repositories found."
