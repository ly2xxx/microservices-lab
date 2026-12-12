#!/usr/bin/env bash
#
# Builds the AWS assist UI image (aws-assist-ui/Dockerfile) from the repository root and pushes it to ECR.
# Docker's output goes to stderr, so stdout is only the image reference (the deploy workflow reads it).
#
# Required env: ECR_REGISTRY, VERSION. Run from the repository root, already logged in to the registry.
#
set -euo pipefail

if [ -z "${ECR_REGISTRY:-}" ] || [ -z "${VERSION:-}" ]; then
  echo "ECR_REGISTRY and VERSION must be set" >&2
  exit 2
fi

image="${ECR_REGISTRY}/aws-assist-ui:${VERSION}"
docker build -f aws-assist-ui/Dockerfile -t "$image" . >&2
docker push "$image" >&2
printf '%s\n' "$image"
