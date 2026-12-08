#!/usr/bin/env bash
#
# Tears down the application deployed by deploy.sh. Renders the same manifests
# and kubectl deletes them, then removes the s3-storage Secret.
#
set -euo pipefail

: "${ECR_REGISTRY:?set ECR_REGISTRY}"
: "${VERSION:?set VERSION}"
: "${S3_AWS_REGION:?set S3_AWS_REGION}"
: "${S3_BUCKET:?set S3_BUCKET}"
: "${S3_KEY_PREFIX:?set S3_KEY_PREFIX}"

envsubst '${ECR_REGISTRY} ${VERSION} ${S3_AWS_REGION} ${S3_BUCKET} ${S3_KEY_PREFIX}' \
  < flixtube/deploy/flixtube.yaml | kubectl delete -f - || true

kubectl delete secret s3-storage-secrets --ignore-not-found
