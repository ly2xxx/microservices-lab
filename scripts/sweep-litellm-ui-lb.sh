#!/usr/bin/env bash
#
# Deletes Network Load Balancers tagged kubernetes.io/service-name=<SERVICE_NAME> (default llm/litellm-ui, the
# LiteLLM admin UI's; the destroy job also passes pod-inspector/pod-inspector-public), if deleting the namespace
# did not remove them (they bill by the hour). One line per deleted NLB; nothing found is success.
#
set -euo pipefail

if [ -z "${AWS_REGION:-}" ]; then
  echo "set AWS_REGION" >&2
  exit 2
fi

service_name="${SERVICE_NAME:-llm/litellm-ui}"
load_balancers="$(aws elbv2 describe-load-balancers --region "${AWS_REGION}" --output json)"
arns="$(printf '%s\n' "${load_balancers}" | jq -r '(.LoadBalancers // [])[] | select(.Type == "network") | .LoadBalancerArn')"

while IFS= read -r arn; do
  [ -n "${arn}" ] || continue
  tags="$(aws elbv2 describe-tags --region "${AWS_REGION}" --resource-arns "${arn}" --output json)"
  if printf '%s\n' "${tags}" | jq -e --arg arn "${arn}" --arg name "${service_name}" '.TagDescriptions[] | select(.ResourceArn == $arn) | .Tags[] | select(.Key == "kubernetes.io/service-name" and .Value == $name)' >/dev/null; then
    aws elbv2 delete-load-balancer --region "${AWS_REGION}" --load-balancer-arn "${arn}" >/dev/null
    printf 'Deleted NLB %s\n' "${arn}"
  fi
done <<< "${arns}"
