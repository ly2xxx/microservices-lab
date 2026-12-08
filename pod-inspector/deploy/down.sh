#!/usr/bin/env bash
#
# Removes the pod inspector: its namespace (waiting until the AWS Load Balancer Controller has deleted the
# public NLB, if there is one) and its cluster-wide read-only role.
#
set -euo pipefail

kubectl delete namespace pod-inspector --ignore-not-found --wait=true --timeout=300s
kubectl delete clusterrole pod-inspector --ignore-not-found
kubectl delete clusterrolebinding pod-inspector --ignore-not-found
