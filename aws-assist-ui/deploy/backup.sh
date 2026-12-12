#!/usr/bin/env bash
#
# Backs up the AWS assist tutor's history (docs/aws-assist-tutor.md) before a destroy: the database aws_assist in the
# LiteLLM Postgres (StatefulSet litellm-db, namespace llm), as a pg_dump custom-format file in S3:
#
#   s3://$S3_BUCKET/aws-assist-backups/aws_assist-<UTC %Y%m%dT%H%M%SZ>.dump, copied to .../latest.dump
#
# and keeps the newest 10 timestamped dumps. No Postgres or no database: prints "nothing to back up", exit 0; a
# probe that fails exits 1.
# The restore script beside this one puts latest.dump back on the next deploy. On success stdout is the two object keys.
#
# Env: S3_BUCKET, S3_AWS_REGION (both required). Run from the repository root with kubectl and aws configured.
#
set -euo pipefail

if [ -z "${S3_BUCKET:-}" ] || [ -z "${S3_AWS_REGION:-}" ]; then
  echo "S3_BUCKET and S3_AWS_REGION are required" >&2
  exit 2
fi
prefix="aws-assist-backups"
keep=10

# Genuinely absent is success; a probe that fails (API or Postgres unreachable) fails the step, so the destroy warns.
if ! found="$(kubectl get statefulset litellm-db -n llm --ignore-not-found -o name)"; then
  echo "could not check for the LiteLLM Postgres" >&2
  exit 1
fi
if [ -z "$found" ]; then
  echo "nothing to back up"
  exit 0
fi
if ! exists="$(kubectl exec -n llm statefulset/litellm-db -c postgres -- \
  psql -U litellm -d postgres -tA -c "SELECT 1 FROM pg_database WHERE datname = 'aws_assist'")"; then
  echo "could not query the LiteLLM Postgres" >&2
  exit 1
fi
if [ "$(printf '%s' "$exists" | tr -d '[:space:]')" != "1" ]; then
  echo "nothing to back up"
  exit 0
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
key="${prefix}/aws_assist-${timestamp}.dump"
kubectl exec -i -n llm statefulset/litellm-db -c postgres -- pg_dump -U litellm -d aws_assist --format=custom --no-owner \
  </dev/null | aws s3 cp - "s3://${S3_BUCKET}/${key}" --region "$S3_AWS_REGION" --quiet >&2
aws s3 cp "s3://${S3_BUCKET}/${key}" "s3://${S3_BUCKET}/${prefix}/latest.dump" --region "$S3_AWS_REGION" --quiet >&2

# Keep the newest $keep timestamped dumps; their names sort by time. `aws s3 ls <prefix>/` prints bare names in field 4.
# Best effort: the backup is already written, so a failed listing only skips the clean-up.
if ! listing="$(aws s3 ls "s3://${S3_BUCKET}/${prefix}/" --region "$S3_AWS_REGION")"; then
  echo "warning: could not list old backups; none removed" >&2
  listing=""
fi
dumps="$(printf '%s\n' "$listing" | awk '{print $4}' | grep -E '^aws_assist-[0-9]{8}T[0-9]{6}Z\.dump$' | sort || true)"
count="$(printf '%s' "$dumps" | grep -c . || true)"
if [ "$count" -gt "$keep" ]; then
  for name in $(printf '%s\n' "$dumps" | head -n "$((count - keep))"); do
    aws s3 rm "s3://${S3_BUCKET}/${prefix}/${name}" --region "$S3_AWS_REGION" --quiet >&2
  done
fi

echo "$key"
echo "${prefix}/latest.dump"
