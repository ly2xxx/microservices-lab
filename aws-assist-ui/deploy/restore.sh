#!/usr/bin/env bash
#
# Restores the AWS assist tutor's history (aws-assist-ui/deploy/backup.sh made it) into the database aws_assist, only
# while it is still empty (no learners table) and s3://$S3_BUCKET/aws-assist-backups/latest.dump exists. Run by
# aws-assist-ui/deploy/up.sh after db.sh create and before the Deployment, so the app does not create empty tables
# first. pg_dump writes the row-level security policies after the data, so the tables come back owned by aws_assist
# with their policies (checked against Postgres 17). --single-transaction: a failed restore leaves the database empty,
# so the next deploy tries again instead of starting on a partial history.
#
# Env: S3_BUCKET, S3_AWS_REGION; without them it skips. Run from the repository root with kubectl and aws configured.
#
set -euo pipefail

if [ -z "${S3_BUCKET:-}" ] || [ -z "${S3_AWS_REGION:-}" ]; then
  echo "S3_BUCKET and S3_AWS_REGION are required; skipping restore"
  exit 0
fi
latest="aws-assist-backups/latest.dump"

empty="$(kubectl exec -n llm statefulset/litellm-db -c postgres -- \
  psql -U litellm -d aws_assist -tA -c "SELECT to_regclass('public.learners') IS NULL")"
if [ "$(printf '%s' "$empty" | tr -d '[:space:]')" != "t" ]; then
  echo "learners table exists; skipping restore"
  exit 0
fi
# `aws s3 ls` of a missing object prints nothing and exits 1; a real failure (credentials, network, access) also
# writes an error to stderr, and then the deploy stops rather than start on an empty history it would never fill.
errors="$(mktemp)"
trap 'rm -f "$errors"' EXIT
if ! found="$(aws s3 ls "s3://${S3_BUCKET}/${latest}" --region "$S3_AWS_REGION" 2>"$errors")" && [ -s "$errors" ]; then
  echo "could not check for ${latest}: $(head -c 300 "$errors")" >&2
  exit 1
fi
if [ -z "$found" ]; then
  echo "no backup at ${latest}; skipping restore"
  exit 0
fi

aws s3 cp "s3://${S3_BUCKET}/${latest}" - --region "$S3_AWS_REGION" --quiet |
  kubectl exec -i -n llm statefulset/litellm-db -c postgres -- \
    pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error --single-transaction
echo "restored ${latest}"
