"""AWS assist tutor, piece 5: aws-assist-ui/deploy/backup.sh dumps the tutor's history to S3 and keeps the newest 10.
kubectl and aws are fakes on PATH (aws keeps its "bucket" in a folder, and lists like the real CLI: bare names).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "aws-assist-ui/deploy/backup.sh"
KEY_RE = r"aws-assist-backups/aws_assist-[0-9]{8}T[0-9]{6}Z\.dump"

FAKE_KUBECTL = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$KUBECTL_LOG"
case "$*" in
  "get statefulset litellm-db -n llm"*) [ -n "${KUBE_API_DOWN:-}" ] && exit 1
                                       [ "${LITELLM_DB_EXISTS:-}" = 1 ] && echo statefulset.apps/litellm-db ;;
  *"SELECT 1 FROM pg_database"*) [ -n "${PSQL_DOWN:-}" ] && exit 2; [ "${AWS_ASSIST_DB_EXISTS:-}" = 1 ] && echo 1 ;;
  *"pg_dump -U litellm -d aws_assist --format=custom --no-owner"*) printf 'FAKE-DUMP' ;;
esac
exit 0
"""

FAKE_AWS = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$AWS_LOG"
path() { printf '%s/%s' "$FAKE_S3" "${1#s3://}"; }
case "$1 $2" in
  "s3 cp")
    if [ "$3" = "-" ]; then mkdir -p "$(dirname "$(path "$4")")"; cat > "$(path "$4")"; cp "$(path "$4")" "$AWS_UPLOAD_STDIN";
    else cp "$(path "$3")" "$(path "$4")"; fi ;;
  "s3 ls")
    [ -n "${LIST_FAILS:-}" ] && { echo "An error occurred (AccessDenied)" >&2; exit 254; }
    dir="$(path "$3")"; [ -d "$dir" ] || exit 1
    for f in $(ls "$dir"); do printf '2026-12-10 10:00:00        9 %s\n' "$f"; done ;;
  "s3 rm") rm "$(path "$3")" ;;
esac
"""


def _setup(tmp_path: Path, seed: int = 0, db: bool = True, statefulset: bool = True) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("kubectl", FAKE_KUBECTL), ("aws", FAKE_AWS)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    s3 = tmp_path / "s3"
    folder = s3 / "bucket" / "aws-assist-backups"
    folder.mkdir(parents=True)
    for day in range(1, seed + 1):
        (folder / f"aws_assist-200011{day:02d}T000000Z.dump").write_text("old")  # older than any real clock
    if seed:
        (folder / "latest.dump").write_text("old")
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "FAKE_S3": str(s3),
           "KUBECTL_LOG": str(tmp_path / "kubectl.log"), "AWS_LOG": str(tmp_path / "aws.log"),
           "AWS_UPLOAD_STDIN": str(tmp_path / "upload"), "S3_BUCKET": "bucket", "S3_AWS_REGION": "eu-west-1"}
    if statefulset:
        env["LITELLM_DB_EXISTS"] = "1"
    if db:
        env["AWS_ASSIST_DB_EXISTS"] = "1"
    return env


def _run(env: dict):
    return subprocess.run(["bash", SCRIPT], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)


def _log(env: dict, name: str) -> list:
    path = Path(env[name])
    return path.read_text().splitlines() if path.exists() else []


def test_backup_requires_bucket_and_region(tmp_path):
    env = _setup(tmp_path)
    for missing in ("S3_BUCKET", "S3_AWS_REGION"):
        proc = _run({**env, missing: ""})
        assert proc.returncode == 2 and missing.split("_")[0] in proc.stderr
    assert _log(env, "AWS_LOG") == [] and _log(env, "KUBECTL_LOG") == []


def test_backup_prints_nothing_to_back_up_when_statefulset_missing(tmp_path):
    env = _setup(tmp_path, statefulset=False)
    proc = _run(env)
    assert proc.returncode == 0 and proc.stdout == "nothing to back up\n"
    assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 cp")]


def test_backup_prints_nothing_to_back_up_when_database_missing(tmp_path):
    env = _setup(tmp_path, db=False)
    proc = _run(env)
    assert proc.returncode == 0 and proc.stdout == "nothing to back up\n"
    assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 cp")]
    assert not [line for line in _log(env, "KUBECTL_LOG") if "pg_dump" in line]


def test_backup_streams_custom_format_dump_copies_latest_and_prints_only_keys(tmp_path):
    env = _setup(tmp_path)
    proc = _run(env)
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    assert len(lines) == 2 and re.fullmatch(KEY_RE, lines[0]) and lines[1] == "aws-assist-backups/latest.dump"
    assert Path(env["AWS_UPLOAD_STDIN"]).read_text() == "FAKE-DUMP"
    dump = [line for line in _log(env, "KUBECTL_LOG") if "pg_dump" in line]
    assert dump == ["exec -i -n llm statefulset/litellm-db -c postgres -- pg_dump -U litellm -d aws_assist --format=custom --no-owner"]
    aws = _log(env, "AWS_LOG")
    assert f"s3 cp - s3://bucket/{lines[0]} --region eu-west-1 --quiet" in aws
    assert f"s3 cp s3://bucket/{lines[0]} s3://bucket/aws-assist-backups/latest.dump --region eu-west-1 --quiet" in aws
    assert (Path(env["FAKE_S3"]) / "bucket" / "aws-assist-backups" / "latest.dump").read_text() == "FAKE-DUMP"


def test_backup_deletes_only_oldest_dumps_above_ten(tmp_path):
    env = _setup(tmp_path, seed=12)
    proc = _run(env)
    assert proc.returncode == 0, proc.stderr
    removed = [line.split()[2] for line in _log(env, "AWS_LOG") if line.startswith("s3 rm")]
    assert removed == [f"s3://bucket/aws-assist-backups/aws_assist-200011{day:02d}T000000Z.dump" for day in (1, 2, 3)]
    folder = Path(env["FAKE_S3"]) / "bucket" / "aws-assist-backups"
    names = sorted(p.name for p in folder.iterdir())
    assert "latest.dump" in names and len([n for n in names if n != "latest.dump"]) == 10
    assert proc.stdout.splitlines()[0].split("/")[1] in names  # the new dump is kept


def test_backup_keeps_all_dumps_at_ten_or_fewer(tmp_path):
    env = _setup(tmp_path, seed=9)
    proc = _run(env)
    assert proc.returncode == 0, proc.stderr
    assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 rm")]


def test_backup_script_is_executable_and_parses():
    assert os.access(ROOT / SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", SCRIPT], cwd=ROOT).returncode == 0


def test_backup_fails_visibly_when_a_probe_fails(tmp_path):
    env = _setup(tmp_path)
    for broken in ("KUBE_API_DOWN", "PSQL_DOWN"):
        proc = _run({**env, broken: "1"})
        assert proc.returncode == 1 and "nothing to back up" not in proc.stdout, broken  # the workflow warns
        assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 cp")]


def test_backup_still_reports_both_keys_when_the_retention_listing_fails(tmp_path):
    env = _setup(tmp_path, seed=12)
    proc = _run({**env, "LIST_FAILS": "1"})
    assert proc.returncode == 0, proc.stderr
    assert len(proc.stdout.splitlines()) == 2 and "none removed" in proc.stderr
    assert not [line for line in _log(env, "AWS_LOG") if line.startswith("s3 rm")]
