#!/usr/bin/env bash
#
# Renders flixtube/deploy/flixtube.yaml with envsubst and applies it to the cluster
# that kubectl is currently pointed at (the workflow runs update-kubeconfig
# first). Also creates/updates the Secret holding the s3-storage AWS creds.
#
# Required env: ECR_REGISTRY, VERSION, AWS_REGION (cluster region),
#               S3_AWS_REGION, S3_BUCKET, S3_KEY_PREFIX,
#               AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
#
set -euo pipefail

: "${ECR_REGISTRY:?set ECR_REGISTRY}"
: "${VERSION:?set VERSION}"
: "${S3_AWS_REGION:?set S3_AWS_REGION}"
: "${S3_BUCKET:?set S3_BUCKET}"
: "${S3_KEY_PREFIX:?set S3_KEY_PREFIX}"
: "${AWS_ACCESS_KEY_ID:?set AWS_ACCESS_KEY_ID}"
: "${AWS_SECRET_ACCESS_KEY:?set AWS_SECRET_ACCESS_KEY}"

# 1) S3 credentials as a Kubernetes Secret (idempotent via --dry-run + apply).
kubectl create secret generic s3-storage-secrets \
  --from-literal=AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}" \
  --from-literal=AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}" \
  --dry-run=client -o yaml | kubectl apply -f -

# 2) Render the manifests. envsubst is restricted to the listed variables so
#    any stray '$' elsewhere in the YAML is left untouched.
envsubst '${ECR_REGISTRY} ${VERSION} ${S3_AWS_REGION} ${S3_BUCKET} ${S3_KEY_PREFIX}' \
  < flixtube/deploy/flixtube.yaml | kubectl apply -f -

# 3) Wait for rollouts. db is best-effort because mongo starts fast but the
#    collection is empty until seed-db.sh runs.
kubectl rollout status deployment/db --timeout=180s || true
kubectl rollout status deployment/s3-storage --timeout=180s
kubectl rollout status deployment/video-streaming --timeout=180s

echo "Deployment complete. Fetch the public endpoint with:"
echo "  kubectl get svc video-streaming"
