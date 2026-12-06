#!/usr/bin/env bash
#
# Deletes Network Load Balancers tagged kubernetes.io/service-name=llm/litellm-ui: the LiteLLM admin UI's
# load balancer, if deleting the llm namespace did not remove it (it bills by the hour). One line per
# deleted NLB; nothing found is success.
#
set -euo pipefail

if [ -z "${AWS_REGION:-}" ]; then
  echo "set AWS_REGION" >&2
  exit 2
fi

load_balancers="$(aws elbv2 describe-load-balancers --region "${AWS_REGION}" --output json)"
arns="$(printf '%s\n' "${load_balancers}" | jq -r '(.LoadBalancers // [])[] | select(.Type == "network") | .LoadBalancerArn')"

while IFS= read -r arn; do
  [ -n "${arn}" ] || continue
  tags="$(aws elbv2 describe-tags --region "${AWS_REGION}" --resource-arns "${arn}" --output json)"
  if printf '%s\n' "${tags}" | jq -e --arg arn "${arn}" '.TagDescriptions[] | select(.ResourceArn == $arn) | .Tags[] | select(.Key == "kubernetes.io/service-name" and .Value == "llm/litellm-ui")' >/dev/null; then
    aws elbv2 delete-load-balancer --region "${AWS_REGION}" --load-balancer-arn "${arn}" >/dev/null
    printf 'Deleted NLB %s\n' "${arn}"
  fi
done <<< "${arns}"
