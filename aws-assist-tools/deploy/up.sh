#!/usr/bin/env bash
#
# Deploys the AWS assist tools server (aws-assist-tools/README.md) into namespace aws-assist, from the image
# AWS_ASSIST_TOOLS_IMAGE. Its pod-inspector token (INSPECTOR_TOKEN; the deploy passes LITELLM_MASTER_KEY, empty means
# no login) goes into this namespace's own Secret aws-assist-tools (a pod can only read Secrets in its namespace),
# through stdin, never printed. Waits for the rollout, so a pod that cannot start fails the deploy.
#
set -euo pipefail

if [[ -z "${AWS_ASSIST_TOOLS_IMAGE:-}" ]]; then
  echo "AWS_ASSIST_TOOLS_IMAGE is required" >&2
  exit 1
fi

manifest="aws-assist-tools/deploy/aws-assist-tools.yaml"
tmp="$(mktemp)"
trap 'rm -f "${tmp}"' EXIT

token="${INSPECTOR_TOKEN:-}"
token_b64="$(printf '%s' "${token}" | base64 | tr -d '\n')"
# A new token changes the pod template, so the pod restarts and reads it.
secret_sha256="$(printf '%s' "${token_b64}" | sha256sum | cut -c1-64)"

cat <<SECRET | kubectl apply -f - >&2
apiVersion: v1
kind: Secret
metadata:
  name: aws-assist-tools
  namespace: aws-assist
type: Opaque
data:
  inspector_token: "${token_b64}"
SECRET

sed -e "s|__IMAGE__|${AWS_ASSIST_TOOLS_IMAGE}|g" \
    -e "s|__SECRET_SHA256__|${secret_sha256}|g" \
    "${manifest}" > "${tmp}"
kubectl apply -f "${tmp}" >&2
kubectl rollout status deployment/aws-assist-tools -n aws-assist --timeout=180s >&2
printf '%s\n' 'AWS assist tools: http://aws-assist-tools.aws-assist.svc.cluster.local/mcp (in-cluster only)'
