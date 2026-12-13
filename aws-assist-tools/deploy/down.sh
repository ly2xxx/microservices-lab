#!/usr/bin/env bash
set -euo pipefail
kubectl delete -f aws-assist-tools/deploy/aws-assist-tools.yaml --ignore-not-found
