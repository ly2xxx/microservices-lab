#!/usr/bin/env bash
#
# Deploys the AWS assist UI (aws-assist-ui/README.md), a read-only diagram of the cluster's AWS resources, into
# namespace aws-assist, from the image AWS_ASSIST_UI_IMAGE (built and pushed by aws-assist-ui/deploy/build-image.sh;
# the deploy workflow passes it). No ConfigMap: an old aws-assist-ui-app ConfigMap is deleted.
#
# Creates the history database aws_assist when the LiteLLM Postgres exists (Secret key database_url) and, with
# S3_BUCKET and S3_AWS_REGION set, restores the last backup into it (aws-assist-ui/deploy/restore.sh).
#
# Env: AWS_ASSIST_UI_IMAGE (required), AWS_ASSIST_UI_TOKEN (the deploy passes LITELLM_MASTER_KEY; empty means no
#      login and no load balancer), AWS_ASSIST_UI_CERT_ARN (an ACM certificate; empty means no load balancer),
#      DEPLOY_PROFILE (dev when unset or empty, or production), REGIONS (comma-separated; eu-west-1 when unset).
#
#   dev + token + certificate -> internet-facing NLB over HTTPS (aws-assist-ui/deploy/public.yaml), URL printed
#   anything else             -> no load balancer: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80
#
# Run from the repository root. Never prints the token, and never passes it as a command-line argument.
#
set -euo pipefail

namespace="aws-assist"
token="${AWS_ASSIST_UI_TOKEN:-}"
profile="${DEPLOY_PROFILE:-}"
regions="${REGIONS:-eu-west-1}"
image="${AWS_ASSIST_UI_IMAGE:-}"
cert_arn="${AWS_ASSIST_UI_CERT_ARN:-}"

case "$profile" in
  ""|dev|production) ;;
  *) echo "Invalid DEPLOY_PROFILE: '$profile' (DEPLOY_PROFILE must be dev or production)" >&2; exit 2 ;;
esac
if [[ ! "$regions" =~ ^[a-z]{2}(-[a-z]+)+-[0-9]+(,[a-z]{2}(-[a-z]+)+-[0-9]+)*$ ]]; then
  echo "Invalid REGIONS: '$regions' (comma-separated regions, e.g. eu-west-1,ap-east-1)" >&2
  exit 2
fi
# Never echo the value: it is only checked.
if [[ -n "$cert_arn" && ! "$cert_arn" =~ ^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$ ]]; then
  echo "AWS assist UI: invalid AWS_ASSIST_UI_CERT_ARN (an ACM certificate ARN)" >&2
  exit 2
fi
if [ -z "$image" ]; then
  echo "AWS_ASSIST_UI_IMAGE is required" >&2
  exit 2
fi
if [[ ! "$image" =~ ^[A-Za-z0-9._/:@-]+$ ]]; then
  echo "Invalid AWS_ASSIST_UI_IMAGE: '$image'" >&2
  exit 2
fi

kubectl get namespace "$namespace" >/dev/null 2>&1 || kubectl create namespace "$namespace" >/dev/null

# The tutor's history database, when the LiteLLM Postgres is there (aws-assist-ui/deploy/db.sh; a new password each
# deploy). Without it DATABASE_URL is empty and the history routes answer 503; the diagram still works.
database_url=""
if kubectl get statefulset litellm-db -n llm >/dev/null 2>&1; then
  database_url="$(bash aws-assist-ui/deploy/db.sh create)"
  # The history a destroy backed up, into the still-empty database (before the app creates empty tables).
  if [ -n "${S3_BUCKET:-}" ]; then
    bash aws-assist-ui/deploy/restore.sh
  fi
fi

# The login token and the database URL, through stdin (base64, so no character in them can break the YAML).
token_b64="$(printf '%s' "$token" | base64 | tr -d '\n')"
database_url_b64="$(printf '%s' "$database_url" | base64 | tr -d '\n')"
# The pod reads the Secret only at start; this hash in its template restarts it when a value changes (db.sh sets a
# new password every deploy, and re-running the same commit would otherwise apply an identical Deployment).
secret_sha256="$(printf '%s\n%s' "$token_b64" "$database_url_b64" | sha256sum | cut -c1-64)"
kubectl apply -f - >/dev/null <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: aws-assist-ui
  namespace: ${namespace}
type: Opaque
data:
  token: "${token_b64}"
  database_url: "${database_url_b64}"
EOF
# The code used to ship in a ConfigMap; it is in the image now.
kubectl delete configmap aws-assist-ui-app -n "$namespace" --ignore-not-found >/dev/null

# The session cookie is Secure only when the public HTTPS load balancer is applied below (dev + token + certificate);
# production, no token or no certificate means port-forward over plain HTTP, where a Secure cookie would be dropped.
secure_cookie=0
if [[ "$profile" != "production" && -n "$token" && -n "$cert_arn" ]]; then
  secure_cookie=1
fi
sed -e "s|__IMAGE__|${image}|g" -e "s|__SECURE_COOKIE__|${secure_cookie}|g" -e "s|__REGIONS__|${regions}|g" -e "s|__SECRET_SHA256__|${secret_sha256}|g" \
  aws-assist-ui/deploy/aws-assist-ui.yaml | kubectl apply -f - >/dev/null
kubectl rollout status deployment/aws-assist-ui -n "$namespace" --timeout=180s

if [[ "$profile" != "production" && -n "$token" && -n "$cert_arn" ]]; then
  sed -e "s|__CERT_ARN__|${cert_arn}|g" aws-assist-ui/deploy/public.yaml | kubectl apply -f - >/dev/null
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
  line="AWS assist UI: https://${host}/"
  echo "$line"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "$line" >> "$GITHUB_STEP_SUMMARY"
  fi
  exit 0
fi

kubectl delete service aws-assist-ui-public -n "$namespace" --ignore-not-found >/dev/null
if [[ "$profile" != "production" && -n "$token" ]]; then
  echo "::warning title=AWS assist UI is not public::AWS assist UI has no public URL without HTTPS; use port-forward instead"
fi
echo "AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80"
