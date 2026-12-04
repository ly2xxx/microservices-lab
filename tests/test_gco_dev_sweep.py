"""gco dev instances, piece 4: the expiry sweep (with a fake kubectl), its workflow, and the destroy step."""
import os
import re
import subprocess
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (repo_root() / path).read_text(encoding="utf-8")


FAKE_KUBECTL = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_KUBECTL_LOG"
case "$1" in
  get) cat "$FAKE_KUBECTL_NAMESPACES" ;;
  delete) exit 0 ;;
  *) exit 1 ;;
esac
"""
FAKE_DATE = '#!/usr/bin/env bash\necho "${FAKE_DATE_NOW:-2000}"\n'


def run_sweep(tmp_path: Path, namespace_lines: list[str], env: dict[str, str] | None = None,
              now: str | None = None) -> subprocess.CompletedProcess:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in (("kubectl", FAKE_KUBECTL), ("date", FAKE_DATE)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    (tmp_path / "namespaces").write_text("\n".join(namespace_lines))
    full = {k: v for k, v in os.environ.items() if k not in ("NOW", "ALL")}
    full.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_KUBECTL_LOG=str(tmp_path / "kubectl.log"),
                FAKE_KUBECTL_NAMESPACES=str(tmp_path / "namespaces"), **(env or {}))
    if now is not None:
        full["NOW"] = now
    return subprocess.run(["bash", "scripts/gco-dev-sweep.sh"], cwd=repo_root(), env=full, text=True,
                          capture_output=True, check=False)


def kubectl_log(tmp_path: Path) -> str:
    log = tmp_path / "kubectl.log"
    return log.read_text() if log.exists() else ""


def test_sweep_deletes_expired_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-expired\t2000"], now="2000")
    assert proc.returncode == 0 and proc.stdout == "gco-expired deleted: expired at 2000 (now 2000)\n"
    assert "delete namespace gco-expired" in kubectl_log(tmp_path)


def test_sweep_keeps_future_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-future\t3000"], now="2000")
    assert proc.returncode == 0 and proc.stdout == "gco-future kept: expires at 3000 (now 2000)\n"
    assert "delete" not in kubectl_log(tmp_path)


def test_sweep_deletes_namespace_with_missing_expiry(tmp_path):
    proc = run_sweep(tmp_path, ["gco-missing\t<no value>"], now="2000")
    assert proc.stdout == "gco-missing deleted: expiry is missing\n"
    assert "delete namespace gco-missing" in kubectl_log(tmp_path)


def test_sweep_deletes_namespace_with_non_numeric_expiry(tmp_path):
    proc = run_sweep(tmp_path, ["gco-bad\tsoon"], now="2000")
    assert proc.stdout == "gco-bad deleted: expiry is non-numeric\n"
    assert "delete namespace gco-bad" in kubectl_log(tmp_path)


def test_sweep_all_deletes_every_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-a\t1000", "gco-b\t3000"], env={"ALL": "1"}, now="2000")
    lines = proc.stdout.splitlines()
    assert len(lines) == 2 and all("deleted: ALL=1" in line for line in lines)
    log = kubectl_log(tmp_path)
    assert "delete namespace gco-a" in log and "delete namespace gco-b" in log


def test_sweep_no_namespaces_exits_zero(tmp_path):
    proc = run_sweep(tmp_path, [], now="2000")
    assert (proc.returncode, proc.stdout) == (0, "") and "delete" not in kubectl_log(tmp_path)


def test_sweep_default_now_uses_date_plus_s(tmp_path):
    proc = run_sweep(tmp_path, ["gco-past\t1999", "gco-future\t2001"], env={"FAKE_DATE_NOW": "2000"})
    assert proc.stdout.splitlines() == ["gco-past deleted: expired at 1999 (now 2000)",
                                        "gco-future kept: expires at 2001 (now 2000)"]


def test_sweep_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", "scripts/gco-dev-sweep.sh"], cwd=repo_root(), check=True)
