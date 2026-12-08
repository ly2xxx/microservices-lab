#!/usr/bin/env bash
#
# Deletes the legacy AWS Load Balancer Controller IAM role `aws-load-balancer-controller`,
# left over from an earlier IRSA attempt. Its trust policy matches on `:aud`
# instead of `:sub`, so it never assumed correctly; the working controller now
# uses EKS Pod Identity (terraform/iam.tf). The role is not Terraform-managed, so
# without this sweep it survives `terraform destroy` — and it holds an attachment
# to `AWSLoadBalancerControllerIAMPolicy`, which Terraform now manages and tries
# to delete on destroy. The role must be gone first or that delete fails.
#
# Idempotent: a missing role is success. Only the role is deleted; the policy it
# attached is left in place (Terraform owns it).
#
set -euo pipefail

ROLE_NAME="aws-load-balancer-controller"

if ! aws iam get-role --role-name "${ROLE_NAME}" >/dev/null 2>&1; then
  echo "Legacy IAM role ${ROLE_NAME} not present; nothing to do."
  exit 0
fi

# Detach every managed policy so the role can be deleted; the policies survive.
for arn in $(aws iam list-attached-role-policies --role-name "${ROLE_NAME}" \
               --query 'AttachedPolicies[].PolicyArn' --output text); do
  [ -n "${arn}" ] && [ "${arn}" != "None" ] || continue
  aws iam detach-role-policy --role-name "${ROLE_NAME}" --policy-arn "${arn}"
done

# Drop any inline policies too (none expected, but delete-role refuses while any remain).
for name in $(aws iam list-role-policies --role-name "${ROLE_NAME}" \
                --query 'PolicyNames' --output text); do
  [ -n "${name}" ] && [ "${name}" != "None" ] || continue
  aws iam delete-role-policy --role-name "${ROLE_NAME}" --policy-name "${name}"
done

aws iam delete-role --role-name "${ROLE_NAME}"
printf 'Deleted legacy IAM role %s (broken IRSA trust; replaced by Pod Identity)\n' "${ROLE_NAME}"
