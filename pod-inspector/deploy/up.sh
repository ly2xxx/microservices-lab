#!/usr/bin/env bash
#
# Deploys the pod inspector (pod-inspector/README.md), a read-only page for pods and their logs, into namespace
# pod-inspector. The code ships in the ConfigMap pod-inspector-app; the pod rolls when its sha256 changes.
#
# Env: POD_INSPECTOR_TOKEN (the deploy passes LITELLM_MASTER_KEY; empty means no login and no load balancer),
#      DEPLOY_PROFILE (dev when unset or empty, or production),
#      AUDIT_REGIONS (regions of the AWS cost audit, comma-separated; eu-west-1 when unset). The audit's AWS
#      access is the read-only Pod Identity role in terraform/iam.tf: no AWS keys go into the cluster.
#
#   dev + token        -> internet-facing NLB (pod-inspector/deploy/public.yaml), URL printed, warning
#   production / none  -> no load balancer: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80
#
# Run from the repository root. Never prints the token, and never passes it as a command-line argument.
#
set -euo pipefail

DEPLOY_PROFILE="${DEPLOY_PROFILE:-}"
POD_INSPECTOR_TOKEN="${POD_INSPECTOR_TOKEN:-}"
AUDIT_REGIONS="${AUDIT_REGIONS-eu-west-1}"

case "$DEPLOY_PROFILE" in
  ""|dev|production) ;;
  *) echo "Invalid DEPLOY_PROFILE: '$DEPLOY_PROFILE' (DEPLOY_PROFILE must be dev or production)" >&2; exit 2 ;;
esac
if [[ ! "$AUDIT_REGIONS" =~ ^[a-z0-9-]+(,[a-z0-9-]+)*$ ]]; then
  echo "Invalid AUDIT_REGIONS: '$AUDIT_REGIONS' (comma-separated regions, e.g. eu-west-1,ap-east-1)" >&2
  exit 2
fi

kubectl apply -f - <<'EOF'
apiVersion: v1
kind: Namespace
metadata:
  name: pod-inspector
EOF

# The code (ConfigMap: every pod-inspector/*.py and index.html, keyed by file name) and the login token
# (Secret) in one apply, through stdin.
indent() { awk '{ print "    " $0 }' "$1"; }  # also ends a last line that has no newline
APP_FILES=(pod-inspector/*.py pod-inspector/index.html)
token_b64="$(printf '%s' "$POD_INSPECTOR_TOKEN" | base64 | tr -d '\n')"
{
  printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: pod-inspector-app\n  namespace: pod-inspector\ndata:\n'
  for file in "${APP_FILES[@]}"; do
    chomp=""  # "|-" keeps a file that has no final newline exactly as it is
    if [ -s "$file" ] && [ -n "$(tail -c 1 "$file")" ]; then chomp="-"; fi
    printf '  %s: |%s\n' "$(basename "$file")" "$chomp"
    indent "$file"
  done
  printf -- '---\napiVersion: v1\nkind: Secret\nmetadata:\n  name: pod-inspector\n  namespace: pod-inspector\n'
  printf 'type: Opaque\ndata:\n  token: "%s"\n' "$token_b64"
} | kubectl apply -f -

app_checksum="$(cat "${APP_FILES[@]}" | sha256sum | awk '{print $1}')"
sed -e "s/__APP_CHECKSUM__/${app_checksum}/g" -e "s/__AUDIT_REGIONS__/${AUDIT_REGIONS}/g" pod-inspector/deploy/pod-inspector.yaml \
  | kubectl apply -f -
kubectl rollout status deployment/pod-inspector -n pod-inspector --timeout=180s

public=false
if [ -z "$DEPLOY_PROFILE" ] || [ "$DEPLOY_PROFILE" = "dev" ]; then
  if [ -n "$POD_INSPECTOR_TOKEN" ]; then
    public=true
  fi
fi

if [ "$public" = true ]; then
  kubectl apply -f pod-inspector/deploy/public.yaml
  host=""
  # Every 10 s, for at most 300 s. Tests replace sleep with a no-op.
  for _ in $(seq 1 30); do
    host="$(kubectl get service pod-inspector-public -n pod-inspector -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)"
    if [ -n "$host" ]; then
      break
    fi
    sleep 10
  done
  if [ -z "$host" ]; then
    echo "Timed out after 300s waiting for the pod-inspector-public hostname" >&2
    exit 1
  fi
  line="Pod inspector: http://${host}/ (log in with any user name and LITELLM_MASTER_KEY)"
  echo "$line"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "$line" >> "$GITHUB_STEP_SUMMARY"
  fi
  echo "::warning title=Pod inspector is public::The pod inspector is open to the internet over plain HTTP behind the LiteLLM master key. Set DEPLOY_PROFILE=production to remove its load balancer."
  exit 0
fi

kubectl delete service pod-inspector-public -n pod-inspector --ignore-not-found
echo "Pod inspector: kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80"
if [ "$DEPLOY_PROFILE" = "production" ]; then
  echo "Reason: DEPLOY_PROFILE is production."
else
  echo "Reason: no token is set (LITELLM_MASTER_KEY is empty)."
fi
