#!/usr/bin/env bash
#
# Starts or updates one developer's gco dev instance on the cluster kubectl points at:
# renders gco-dev/deploy/gco-dev.yaml, applies it, applies the gco-secrets Secret (its
# secrets.toml holds ADMIN_TOKEN and only the Ollama and LiteLLM settings that are set, never
# GitHub settings), then waits for the rollout. Running it again updates the image
# and the expiry. Secret values are never printed.
#
# Required env: NAMESPACE, OWNER, EXPIRES_AT, GCO_IMAGE, ADMIN_TOKEN
# Optional env: OLLAMA_API_KEY, OLLAMA_MODEL, LITELLM_API_KEY, LITELLM_BASE_URL, GCO_CHECKPOINT_DB_URL,
#               LEAGUE_UPLOAD_CODE (gco's scorecard approval, on only when both are set)
#
set -euo pipefail

required=(NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN)
for name in "${required[@]}"; do
  if [ -z "${!name:-}" ]; then
    echo "set ${name}" >&2
    exit 2
  fi
done

for name in NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN OLLAMA_API_KEY OLLAMA_MODEL LITELLM_API_KEY LITELLM_BASE_URL GCO_CHECKPOINT_DB_URL LEAGUE_UPLOAD_CODE; do
  if [ -v "${name}" ]; then
    value="${!name}"
    case "${value}" in
      *\"* | *\\* | *$'\n'* | *$'\r'*) echo "${name} must not contain a double quote, backslash or line break" >&2; exit 2 ;;
    esac
  fi
done

secrets_toml="ADMIN_TOKEN = \"${ADMIN_TOKEN}\""
if [ -n "${OLLAMA_API_KEY:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"OLLAMA_API_KEY = \"${OLLAMA_API_KEY}\""
fi
if [ -n "${OLLAMA_MODEL:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"OLLAMA_MODEL = \"${OLLAMA_MODEL}\""
fi
if [ -n "${LITELLM_API_KEY:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"LITELLM_API_KEY = \"${LITELLM_API_KEY}\""
fi
if [ -n "${LITELLM_BASE_URL:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"LITELLM_BASE_URL = \"${LITELLM_BASE_URL}\""
fi
if [ -n "${GCO_CHECKPOINT_DB_URL:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"GCO_CHECKPOINT_DB_URL = \"${GCO_CHECKPOINT_DB_URL}\""
fi
if [ -n "${LEAGUE_UPLOAD_CODE:-}" ]; then
  secrets_toml="${secrets_toml}"$'\n'"LEAGUE_UPLOAD_CODE = \"${LEAGUE_UPLOAD_CODE}\""
fi

envsubst '${NAMESPACE} ${OWNER} ${EXPIRES_AT} ${GCO_IMAGE}' < gco-dev/deploy/gco-dev.yaml | kubectl apply -f -

printf '%s\n' "${secrets_toml}" | kubectl create secret generic gco-secrets \
  --namespace "${NAMESPACE}" \
  --from-file=secrets.toml=/dev/stdin \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl rollout status deployment/gco -n "${NAMESPACE}" --timeout=300s
