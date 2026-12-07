#!/usr/bin/env bash
#
# A gco dev instance's own checkpoint database in the shared Postgres (StatefulSet litellm-db in
# namespace llm), for gco's scorecard approval workflow (docs/scorecard-approval.md).
#
#   scripts/gco-dev-db.sh create <namespace>   role and database "<namespace with - as _>"; a new password
#                                              each time; prints only the connection URL
#   scripts/gco-dev-db.sh drop <namespace>     drops them; success when Postgres isn't there
#
# SQL goes to psql on stdin through kubectl exec (the superuser on the pod's trusted local socket), so the
# password never appears in a command line or the log.
#
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: $0 create|drop <namespace>" >&2
  exit 2
fi
command="$1"
namespace="$2"
case "${command}" in
  create | drop) ;;
  *) echo "usage: $0 create|drop <namespace>" >&2; exit 2 ;;
esac
if ! [[ "${namespace}" =~ ^gco-[a-z0-9-]+$ ]]; then
  echo "namespace must look like gco-<user> (lowercase letters, digits, -): ${namespace}" >&2
  exit 2
fi

role="${namespace//-/_}"
psql_in_cluster() {
  kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm >/dev/null
}

if [ "${command}" = "create" ]; then
  password="$(openssl rand -hex 24)"
  psql_in_cluster <<SQL
SELECT format('CREATE ROLE %I', '${role}') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${role}')\gexec
ALTER ROLE "${role}" WITH LOGIN PASSWORD '${password}';
SELECT format('CREATE DATABASE %I OWNER %I', '${role}', '${role}') WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = '${role}')\gexec
SQL
  printf 'postgresql://%s:%s@litellm-db.llm.svc.cluster.local:5432/%s\n' "${role}" "${password}" "${role}"
  exit 0
fi

namespace_present="$(kubectl get namespace llm --ignore-not-found -o name 2>/dev/null || true)"
statefulset_present="$(kubectl get statefulset litellm-db -n llm --ignore-not-found -o name 2>/dev/null || true)"
if [ -z "${namespace_present}" ] || [ -z "${statefulset_present}" ]; then
  exit 0
fi
psql_in_cluster <<SQL
DROP DATABASE IF EXISTS "${role}" WITH (FORCE);
DROP ROLE IF EXISTS "${role}";
SQL
