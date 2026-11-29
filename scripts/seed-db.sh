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

# videos.json is a single JSON object (not an array), so only pass --jsonArray
# when the file actually starts with '['. This keeps the script working for
# both single-object and array fixtures. The "$oid" extended JSON is converted
# to a real ObjectId by mongoimport by default, so lookups by ObjectId succeed.
FIRST_CHAR="$(tr -d '[:space:]' < db-fixture/videos.json | head -c1)"
JSON_ARRAY_FLAG=""
if [ "${FIRST_CHAR}" = "[" ]; then
  JSON_ARRAY_FLAG="--jsonArray"
fi

kubectl exec "${POD}" -c db -- \
  mongoimport --db "${DB}" --collection videos \
  --file /tmp/videos.json ${JSON_ARRAY_FLAG} --mode upsert
