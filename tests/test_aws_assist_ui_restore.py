"""AWS assist tutor, piece 5: aws-assist-ui/deploy/restore.sh restores latest.dump into an empty aws_assist database
only. kubectl and aws are fakes on PATH; the dump's bytes must reach pg_restore unchanged.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "aws-assist-ui/deploy/restore.sh"
RESTORE = "pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error --single-transaction"

FAKE_KUBECTL = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$KUBECTL_LOG"
case "$*" in
  *"SELECT to_regclass('public.learners') IS NULL"*) printf '%s\n' "$LEARNERS_MISSING" ;;
  *pg_restore*) cat > "$PG_RESTORE_STDIN" ;;
esac
exit 0
"""

FAKE_AWS = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$AWS_LOG"
case "$1 $2" in
  "s3 ls") [ -n "${S3_DENIED:-}" ] && { echo "An error occurred (AccessDenied) when calling the ListObjectsV2 operation" >&2; exit 254; }
           [ -n "$BACKUP_EXISTS" ] || exit 1; echo "2026-12-10 10:00:00       13 latest.dump" ;;
  "s3 cp") printf 'RESTORE-BYTES' ;;
esac
"""


def _env(tmp_path: Path, learners_missing="t", backup=True) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    for name, body in (("kubectl", FAKE_KUBECTL), ("aws", FAKE_AWS)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "KUBECTL_LOG": str(tmp_path / "k.log"),
            "AWS_LOG": str(tmp_path / "a.log"), "PG_RESTORE_STDIN": str(tmp_path / "stdin"), "S3_BUCKET": "bucket",
            "S3_AWS_REGION": "eu-west-1", "LEARNERS_MISSING": learners_missing, "BACKUP_EXISTS": "1" if backup else ""}


def _run(env):
    return subprocess.run(["bash", SCRIPT], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)


def _log(env, name):
    path = Path(env[name])
    return path.read_text().splitlines() if path.exists() else []


def test_restore_pipes_latest_dump_unmodified_to_pg_restore_with_owner_and_rls_flags(tmp_path):
    env = _env(tmp_path)
    proc = _run(env)
    assert proc.returncode == 0, proc.stderr
    assert Path(env["PG_RESTORE_STDIN"]).read_text() == "RESTORE-BYTES"
    assert f"exec -i -n llm statefulset/litellm-db -c postgres -- {RESTORE}" in _log(env, "KUBECTL_LOG")
    assert "s3 cp s3://bucket/aws-assist-backups/latest.dump - --region eu-west-1 --quiet" in _log(env, "AWS_LOG")
    assert "restored aws-assist-backups/latest.dump" in proc.stdout


def test_restore_skips_when_learners_table_exists(tmp_path):
    env = _env(tmp_path, learners_missing="f")
    proc = _run(env)
    assert proc.returncode == 0 and "learners table exists; skipping restore" in proc.stdout
    assert not [line for line in _log(env, "KUBECTL_LOG") if "pg_restore" in line]
    assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 cp")]


def test_restore_skips_when_latest_dump_missing(tmp_path):
    env = _env(tmp_path, backup=False)
    proc = _run(env)
    assert proc.returncode == 0 and "no backup at aws-assist-backups/latest.dump; skipping restore" in proc.stdout
    assert not [line for line in _log(env, "KUBECTL_LOG") if "pg_restore" in line]


def test_restore_skips_when_required_env_missing(tmp_path):
    for missing in ("S3_BUCKET", "S3_AWS_REGION"):
        env = _env(tmp_path / missing)
        proc = _run({**env, missing: ""})
        assert proc.returncode == 0 and "skipping restore" in proc.stdout
        assert _log(env, "KUBECTL_LOG") == [] and _log(env, "AWS_LOG") == []


def test_restore_script_is_executable_and_parses():
    assert os.access(ROOT / SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", SCRIPT], cwd=ROOT).returncode == 0


def test_restore_fails_when_s3_cannot_be_checked(tmp_path):
    env = _env(tmp_path)
    proc = _run({**env, "S3_DENIED": "1"})
    assert proc.returncode == 1 and "AccessDenied" in proc.stderr and "skipping" not in proc.stdout
    assert not [line for line in _log(env, "KUBECTL_LOG") if "pg_restore" in line]
