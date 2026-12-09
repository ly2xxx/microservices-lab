#!/usr/bin/env bash
#
# Installs or upgrades the AWS Load Balancer Controller from the official Helm
# chart, pinned to the version the cluster runs (docs/litellm-console.md).
# Idempotent: `helm upgrade --install` is a no-op when the release is already at
# this version with the same values, so the deploy job can run it on every push.
#
# The controller's IAM role and Pod Identity association are Terraform-managed
# (terraform/iam.tf); this script only installs the in-cluster controller, which
# is removed with the cluster. Required env: AWS_REGION, EKS_CLUSTER_NAME.
#
set -euo pipefail

: "${AWS_REGION:?set AWS_REGION}"
: "${EKS_CLUSTER_NAME:?set EKS_CLUSTER_NAME}"

CHART_VERSION="3.7.1"
SERVICE_ACCOUNT="aws-load-balancer-controller"

VPC_ID="$(aws eks describe-cluster --region "${AWS_REGION}" --name "${EKS_CLUSTER_NAME}" \
  --query 'cluster.resourcesVpcConfig.vpcId' --output text)"
if [ -z "${VPC_ID}" ] || [ "${VPC_ID}" = "None" ]; then
  echo "::error::Could not resolve VPC id for cluster ${EKS_CLUSTER_NAME}" >&2
  exit 1
fi

helm repo add eks https://aws.github.io/eks-charts --force-update >/dev/null

helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  --namespace kube-system \
  --version "${CHART_VERSION}" \
  --set "clusterName=${EKS_CLUSTER_NAME}" \
  --set "region=${AWS_REGION}" \
  --set "vpcId=${VPC_ID}" \
  --set "logLevel=info" \
  --set "serviceAccount.create=true" \
  --set "serviceAccount.name=${SERVICE_ACCOUNT}" \
  --wait \
  --timeout 300s

kubectl rollout status deployment/aws-load-balancer-controller -n kube-system --timeout=300s
