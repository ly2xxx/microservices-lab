#!/usr/bin/env bash
#
# The AWS assist tutor's history database (docs/aws-assist-tutor.md) in the shared Postgres (StatefulSet litellm-db in
# namespace llm): role and database aws_assist. The pattern of gco-dev/deploy/db.sh.
#
#   aws-assist-ui/deploy/db.sh create   creates the role and database if missing, sets a new password, and prints
#                                       only the connection URL (aws-assist-ui/deploy/up.sh stores it in a Secret)
#   aws-assist-ui/deploy/db.sh drop     drops them; success when Postgres isn't there
#
# SQL goes to psql on stdin through kubectl exec (the superuser on the pod's trusted local socket), so the password
# never appears in a command line or the log. Run from the repository root.
#
set -euo pipefail

if [ "$#" -ne 1 ] || { [ "$1" != "create" ] && [ "$1" != "drop" ]; }; then
  echo "usage: $0 create|drop" >&2
  exit 2
fi
command="$1"

psql_in_cluster() {
  kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -q -At -U litellm -d litellm >/dev/null
}

if ! kubectl get statefulset litellm-db -n llm >/dev/null 2>&1; then
  if [ "$command" = "drop" ]; then
    exit 0
  fi
  echo "StatefulSet litellm-db not found in namespace llm (deploy LiteLLM first)" >&2
  exit 1
fi

if [ "$command" = "create" ]; then
  password="$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
  psql_in_cluster <<SQL
SELECT 'CREATE ROLE aws_assist' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aws_assist')\gexec
ALTER ROLE aws_assist WITH LOGIN PASSWORD '${password}';
SELECT 'CREATE DATABASE aws_assist OWNER aws_assist' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'aws_assist')\gexec
SQL
  printf 'postgresql://aws_assist:%s@litellm-db.llm.svc.cluster.local:5432/aws_assist\n' "$password"
  exit 0
fi

psql_in_cluster <<SQL
DROP DATABASE IF EXISTS aws_assist WITH (FORCE);
DROP ROLE IF EXISTS aws_assist;
SQL
