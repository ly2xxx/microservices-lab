#!/usr/bin/env bash
#
# Prints the namespace of a GitHub user's gco dev instance: gco-<user>, lowercase,
# characters outside a-z0-9- turned into -, at most 63 characters, no trailing -.
#
set -euo pipefail

if [ "$#" -lt 1 ] || [ -z "${1:-}" ]; then
  echo "usage: $0 <github user>" >&2
  exit 2
fi

normalized="$(printf '%s' "$1" | LC_ALL=C tr '[:upper:]' '[:lower:]' | LC_ALL=C sed 's/[^a-z0-9-]/-/g')"
namespace="gco-${normalized}"
namespace="${namespace:0:63}"
while [[ "${namespace}" == *- ]]; do
  namespace="${namespace%-}"
done
printf '%s\n' "${namespace}"
