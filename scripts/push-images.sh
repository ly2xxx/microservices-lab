#!/usr/bin/env bash
#
# Pushes the built images to Amazon ECR. Docker must already be authenticated
# to the registry (the workflow does this with the amazon-ecr-login action).
# To run locally, first:
#   aws ecr get-login-password --region <region> | docker login --username AWS --password-stdin <registry>
#
# Required env: ECR_REGISTRY, VERSION
#
set -euo pipefail

: "${ECR_REGISTRY:?set ECR_REGISTRY}"
: "${VERSION:?set VERSION}"

echo "Pushing video-streaming"
docker push "${ECR_REGISTRY}/video-streaming:${VERSION}"
docker push "${ECR_REGISTRY}/video-streaming:latest"

echo "Pushing s3-storage"
docker push "${ECR_REGISTRY}/s3-storage:${VERSION}"
docker push "${ECR_REGISTRY}/s3-storage:latest"
