"""gco dev instances, piece 3: the smoke script (with a fake curl) and the gco-dev workflow, read as text."""
from pathlib import Path
import re
import subprocess

REPO_ROOT = Path(__file__).resolve().parent.parent
SMOKE = REPO_ROOT / "scripts" / "gco-dev-smoke.sh"
FAKE_CURL = """#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  */_stcore/health) printf '%s' "$FAKE_HEALTH" ;;
  */) printf '%s' "$FAKE_ROOT_STATUS" ;;
  *) printf '000' ;;
esac
"""


def run_smoke(tmp_path, monkeypatch, health, root_status, args=None, timeout="0"):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    curl = bin_dir / "curl"
    curl.write_text(FAKE_CURL)
    curl.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{__import__('os').environ['PATH']}")
    for name, value in (("SMOKE_TIMEOUT_SECONDS", timeout), ("SMOKE_INTERVAL_SECONDS", "0"),
                        ("FAKE_HEALTH", health), ("FAKE_ROOT_STATUS", root_status)):
        monkeypatch.setenv(name, value)
    return subprocess.run(["bash", str(SMOKE)] + (["http://gco.example"] if args is None else args),
                          text=True, capture_output=True)


def test_smoke_script_passes_when_health_ok_and_root_200(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "ok", "200")
    assert (proc.returncode, proc.stderr) == (0, "")


def test_smoke_script_fails_when_health_not_ok(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "not-ok", "200")
    assert proc.returncode != 0
    assert "gco dev smoke test failed" in proc.stderr and "health='not-ok'" in proc.stderr


def test_smoke_script_fails_when_root_not_200(tmp_path, monkeypatch):
    proc = run_smoke(tmp_path, monkeypatch, "ok", "503")
    assert proc.returncode != 0 and "root_status='503'" in proc.stderr


def test_smoke_script_requires_base_url(tmp_path, monkeypatch):
    for args in ([], [""]):
        proc = run_smoke(tmp_path, monkeypatch, "ok", "200", args=args)
        assert proc.returncode != 0 and "usage:" in proc.stderr


def test_smoke_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", str(SMOKE)], capture_output=True).returncode == 0
