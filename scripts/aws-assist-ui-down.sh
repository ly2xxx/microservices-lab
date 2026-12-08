#!/usr/bin/env bash
#
# Removes the AWS assist UI: its namespace, waiting until the AWS Load Balancer Controller has deleted the public
# NLB (if there is one), so the destroy job does not remove the nodes first.
#
set -euo pipefail

kubectl delete namespace aws-assist --ignore-not-found --wait=true --timeout=300s
