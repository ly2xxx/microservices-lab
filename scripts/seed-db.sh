#!/usr/bin/env bash
#
# Imports db-fixture/videos.json into MongoDB running in the cluster so the
# video-streaming service can resolve video ids to S3 paths. Idempotent:
# repeated runs upsert the same records.
#
# Optional env: DBNAME (default "video-streaming")
#
set -euo pipefail

DB="${DBNAME:-video-streaming}"

POD="$(kubectl get pod -l app=db -o jsonpath='{.items[0].metadata.name}')"
if [ -z "${POD}" ]; then
  echo "No db pod found; is deployment/db running?" >&2
  exit 1
fi

echo "Seeding database '${DB}' in pod ${POD}"
kubectl cp db-fixture/videos.json "${POD}:/tmp/videos.json" -c db
kubectl exec "${POD}" -c db -- \
  mongoimport --db "${DB}" --collection videos \
  --file /tmp/videos.json --jsonArray --mode upsert
