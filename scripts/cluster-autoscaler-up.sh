#!/usr/bin/env bash
#
# Applies the Cluster Autoscaler manifest with EKS_CLUSTER_NAME substituted and
# waits for the Deployment rollout. Required env: EKS_CLUSTER_NAME.
#
set -euo pipefail

if [ -z "${EKS_CLUSTER_NAME:-}" ]; then
  echo "set EKS_CLUSTER_NAME" >&2
  exit 2
fi

envsubst '${EKS_CLUSTER_NAME}' < kubernetes/cluster-autoscaler.yaml | kubectl apply -f -

kubectl rollout status deployment/cluster-autoscaler -n kube-system --timeout=300s
