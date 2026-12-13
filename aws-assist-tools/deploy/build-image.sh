#!/usr/bin/env bash
set -euo pipefail

missing=0
if [[ -z "${ECR_REGISTRY:-}" ]]; then
  echo "ECR_REGISTRY is required" >&2
  missing=1
fi
if [[ -z "${VERSION:-}" ]]; then
  echo "VERSION is required" >&2
  missing=1
fi
if [[ "${missing}" -ne 0 ]]; then
  exit 2
fi

image="${ECR_REGISTRY}/aws-assist-tools:${VERSION}"
docker build -f aws-assist-tools/Dockerfile -t "${image}" . >&2
docker push "${image}" >&2
printf '%s\n' "${image}"
