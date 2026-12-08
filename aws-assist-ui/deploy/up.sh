#!/usr/bin/env bash
#
# Deploys the AWS assist UI (aws-assist-ui/README.md), a read-only diagram of the cluster's AWS resources, into
# namespace aws-assist. The code ships in the ConfigMap aws-assist-ui-app: aws-assist-ui/app.py, graph.py,
# index.html and the pod inspector's AWS client pod-inspector/aws.py. The pod rolls when their sha256 changes.
#
# Env: AWS_ASSIST_UI_TOKEN (the deploy passes LITELLM_MASTER_KEY; empty means no login and no load balancer),
#      DEPLOY_PROFILE (dev when unset or empty, or production), REGIONS (comma-separated; eu-west-1 when unset).
#
#   dev + token        -> internet-facing NLB (aws-assist-ui/deploy/public.yaml), URL printed
#   production / none  -> no load balancer: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80
#
# Run from the repository root. Never prints the token, and never passes it as a command-line argument.
#
set -euo pipefail

namespace="aws-assist"
token="${AWS_ASSIST_UI_TOKEN:-}"
profile="${DEPLOY_PROFILE:-}"
regions="${REGIONS:-eu-west-1}"
files=(aws-assist-ui/app.py aws-assist-ui/graph.py aws-assist-ui/index.html pod-inspector/aws.py)

case "$profile" in
  ""|dev|production) ;;
  *) echo "Invalid DEPLOY_PROFILE: '$profile' (DEPLOY_PROFILE must be dev or production)" >&2; exit 2 ;;
esac
if [[ ! "$regions" =~ ^[a-z]{2}(-[a-z]+)+-[0-9]+(,[a-z]{2}(-[a-z]+)+-[0-9]+)*$ ]]; then
  echo "Invalid REGIONS: '$regions' (comma-separated regions, e.g. eu-west-1,ap-east-1)" >&2
  exit 2
fi
for file in "${files[@]}"; do
  if [ ! -f "$file" ]; then
    echo "Missing $file (run from the repository root)" >&2
    exit 2
  fi
done

kubectl get namespace "$namespace" >/dev/null 2>&1 || kubectl create namespace "$namespace" >/dev/null

# The login token (Secret) and the code (ConfigMap, keyed by file name), through stdin.
indent() { awk '{ print "    " $0 }' "$1"; }  # also ends a last line that has no newline
token_b64="$(printf '%s' "$token" | base64 | tr -d '\n')"
kubectl apply -f - >/dev/null <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: aws-assist-ui
  namespace: ${namespace}
type: Opaque
data:
  token: "${token_b64}"
EOF
{
  printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: aws-assist-ui-app\n  namespace: %s\ndata:\n' "$namespace"
  for file in "${files[@]}"; do
    chomp=""  # "|-" keeps a file that has no final newline exactly as it is
    if [ -s "$file" ] && [ -n "$(tail -c 1 "$file")" ]; then chomp="-"; fi
    printf '  %s: |%s\n' "$(basename "$file")" "$chomp"
    indent "$file"
  done
} | kubectl apply -f - >/dev/null

checksum="$(sha256sum "${files[@]}" | sha256sum | awk '{print $1}')"
sed -e "s|__REGIONS__|${regions}|g" -e "s|__CHECKSUM__|${checksum}|g" aws-assist-ui/deploy/aws-assist-ui.yaml | kubectl apply -f - >/dev/null
kubectl rollout status deployment/aws-assist-ui -n "$namespace" --timeout=180s

if [[ "$profile" != "production" && -n "$token" ]]; then
  kubectl apply -f aws-assist-ui/deploy/public.yaml >/dev/null
  host=""
  # Every 5 s, for at most 300 s. Tests replace sleep with a no-op.
  for attempt in $(seq 1 60); do
    host="$(kubectl get service aws-assist-ui-public -n "$namespace" -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)"
    if [ -n "$host" ] || [ "$attempt" -eq 60 ]; then
      break  # no sleep after the last read
    fi
    sleep 5
  done
  if [ -z "$host" ]; then
    echo "timed out waiting for AWS assist UI load balancer hostname" >&2
    exit 1
  fi
  line="AWS assist UI: http://${host}/ (log in with any user name and LITELLM_MASTER_KEY)"
  echo "$line"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "$line" >> "$GITHUB_STEP_SUMMARY"
  fi
  echo "::warning title=AWS assist UI is public::The AWS assist UI is open to the internet over plain HTTP behind the LiteLLM master key. Set DEPLOY_PROFILE=production to remove its load balancer."
  exit 0
fi

kubectl delete service aws-assist-ui-public -n "$namespace" --ignore-not-found >/dev/null
echo "AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80"
