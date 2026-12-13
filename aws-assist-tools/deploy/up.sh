#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${AWS_ASSIST_TOOLS_IMAGE:-}" ]]; then
  echo "AWS_ASSIST_TOOLS_IMAGE is required" >&2
  exit 1
fi

manifest="aws-assist-tools/deploy/aws-assist-tools.yaml"
tmp="$(mktemp)"
trap 'rm -f "${tmp}"' EXIT
sed "s|__IMAGE__|${AWS_ASSIST_TOOLS_IMAGE}|g" "${manifest}" > "${tmp}"
kubectl apply -f "${tmp}" >&2
kubectl get service aws-assist-tools -n aws-assist -o jsonpath='{.status.loadBalancer.ingress[0].hostname}{"\n"}'
