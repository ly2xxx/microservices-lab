#!/usr/bin/env bash
#
# Builds the two custom microservice images and tags them for the ECR registry.
# MongoDB is a public image and is not built here.
#
# Required env: ECR_REGISTRY, VERSION
#
set -euo pipefail

: "${ECR_REGISTRY:?set ECR_REGISTRY}"
: "${VERSION:?set VERSION}"

echo "Building video-streaming:${VERSION}"
docker build -t "${ECR_REGISTRY}/video-streaming:${VERSION}" ./video-streaming

echo "Building s3-storage:${VERSION}"
docker build -t "${ECR_REGISTRY}/s3-storage:${VERSION}" ./s3-storage

# Convenience :latest tag alongside the immutable SHA tag.
docker tag "${ECR_REGISTRY}/video-streaming:${VERSION}" "${ECR_REGISTRY}/video-streaming:latest"
docker tag "${ECR_REGISTRY}/s3-storage:${VERSION}" "${ECR_REGISTRY}/s3-storage:latest"

echo "Built:"
docker images "${ECR_REGISTRY}/video-streaming"
docker images "${ECR_REGISTRY}/s3-storage"
