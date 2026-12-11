"""AWS assist tutor, piece 5: aws-assist-ui/deploy/up.sh restores the last backup after db.sh create and before the
Deployment, only when S3_BUCKET is set. kubectl and aws are fakes on PATH.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAKE_KUBECTL = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$KUBECTL_LOG"
case "$*" in
  "get namespace"*) exit 1 ;;
  "get statefulset litellm-db -n llm"*) [ "${LITELLM_DB_EXISTS:-}" = 1 ] || exit 1 ;;
  *"SELECT to_regclass('public.learners') IS NULL"*) echo t ;;
  *pg_restore*) cat > "$PG_RESTORE_STDIN" ;;
  *"apply -f -"*) n=$(wc -l < "$KUBECTL_LOG"); cat > "$KUBECTL_LOG.apply.$n" ;;
  "exec -i "*) cat > /dev/null ;;  # db.sh's SQL on stdin
esac
exit 0
"""

FAKE_AWS = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$AWS_LOG"
case "$1 $2" in
  "s3 ls") echo "2026-12-10 10:00:00       13 latest.dump" ;;
  "s3 cp") printf 'RESTORE-BYTES' ;;
esac
"""


def _run(tmp_path: Path, bucket: str, litellm_db: bool = True):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("kubectl", FAKE_KUBECTL), ("aws", FAKE_AWS)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    log = tmp_path / "kubectl.log"
    env = {**{k: v for k, v in os.environ.items() if k not in ("AWS_ASSIST_UI_TOKEN", "DEPLOY_PROFILE", "GITHUB_STEP_SUMMARY")},
           "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "AWS_ASSIST_UI_IMAGE": "example.com/aws-assist-ui:test",
           "LITELLM_MASTER_KEY": "test-master-key", "S3_BUCKET": bucket, "S3_AWS_REGION": "eu-west-1", "REGIONS": "eu-west-1",
           "DEPLOY_PROFILE": "production", "LITELLM_DB_EXISTS": "1" if litellm_db else "", "KUBECTL_LOG": str(log),
           "AWS_LOG": str(tmp_path / "aws.log"), "PG_RESTORE_STDIN": str(tmp_path / "stdin")}
    proc = subprocess.run(["bash", "aws-assist-ui/deploy/up.sh"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    lines = log.read_text().splitlines() if log.exists() else []
    applies = {int(p.name.rsplit(".", 1)[1]): p.read_text() for p in tmp_path.glob("kubectl.log.apply.*")}
    return proc, lines, applies, env


def _index(lines, predicate):
    return next(i for i, line in enumerate(lines) if predicate(line))


def test_up_runs_restore_after_db_create_and_before_deployment_when_bucket_set(tmp_path):
    proc, lines, applies, env = _run(tmp_path, "test-bucket")
    assert proc.returncode == 0, proc.stderr
    create = _index(lines, lambda l: l.startswith("exec -i -n llm statefulset/litellm-db -c postgres -- psql"))
    check = _index(lines, lambda l: "to_regclass" in l)
    restore = _index(lines, lambda l: "pg_restore" in l)
    deployment = next(n for n, text in sorted(applies.items()) if "kind: Deployment" in text) - 1  # 1-based line count
    assert create < check < restore < deployment
    assert Path(env["PG_RESTORE_STDIN"]).read_text() == "RESTORE-BYTES"
    assert "restored aws-assist-backups/latest.dump" in proc.stdout


def test_up_skips_restore_when_bucket_unset(tmp_path):
    proc, lines, _, env = _run(tmp_path, "")
    assert proc.returncode == 0, proc.stderr
    assert not [line for line in lines if "pg_restore" in line or "to_regclass" in line]
    aws_log = Path(env["AWS_LOG"])
    assert not aws_log.exists() or "s3 cp" not in aws_log.read_text()


def test_up_skips_restore_without_litellm_db(tmp_path):
    proc, lines, _, _ = _run(tmp_path, "test-bucket", litellm_db=False)
    assert proc.returncode == 0, proc.stderr
    assert not [line for line in lines if "pg_restore" in line or "to_regclass" in line or line.startswith("exec")]
