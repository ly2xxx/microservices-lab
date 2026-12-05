"""gco dev instances and the LiteLLM gateway: scripts/gco-dev-up.sh settings and the gco dev workflow route.

Runs with fake kubectl and envsubst on PATH; no cluster, network or secrets.
"""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
UP_SCRIPT = "scripts/gco-dev-up.sh"
GATEWAY_URL = "http://litellm.llm.svc.cluster.local:4000"
# Made-up key values, built at runtime so secret scanners do not read them as real keys.
KEY_VALUE = "-".join(("not", "a", "real", "key"))
UNIQUE_VALUE = "-".join(("never", "printed", "anywhere"))

FAKE_KUBECTL = """#!/usr/bin/env bash
# Records each call as <n>.args and, for the secret it builds, its stdin as <n>.stdin.
n=$(ls "$KUBECTL_RECORD_DIR" | grep -c '\\.args$' || true)
printf '%s' "$*" > "$KUBECTL_RECORD_DIR/$n.args"
case "$*" in
  *--from-file=secrets.toml=/dev/stdin*) cat > "$KUBECTL_RECORD_DIR/$n.stdin" ;;
esac
exit 0
"""
FAKE_ENVSUBST = "#!/usr/bin/env bash\ncat\n"
REQUIRED = {"NAMESPACE": "alice", "OWNER": "alice", "EXPIRES_AT": "1893456000",
            "GCO_IMAGE": "registry/gco:test", "ADMIN_TOKEN": "admin-token"}
CLEARED = ("OLLAMA_API_KEY", "OLLAMA_MODEL", "LITELLM_API_KEY", "LITELLM_BASE_URL")


def run_up(tmp_path: Path, extra_env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, Path]:
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    for name, body in (("kubectl", FAKE_KUBECTL), ("envsubst", FAKE_ENVSUBST)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in CLEARED}
    env.update(REQUIRED, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", KUBECTL_RECORD_DIR=str(record))
    env.update(extra_env or {})
    proc = subprocess.run(["bash", UP_SCRIPT], cwd=REPO_ROOT, env=env, text=True, capture_output=True,
                          stdin=subprocess.DEVNULL)
    return proc, record


def secrets_toml(record: Path) -> str:
    (stdin,) = record.glob("*.stdin")
    return stdin.read_text()


@pytest.mark.parametrize("extra", [{}, {"LITELLM_API_KEY": "", "LITELLM_BASE_URL": ""}])
def test_up_omits_litellm_settings_when_unset_or_empty(tmp_path, extra):
    proc, record = run_up(tmp_path, extra)
    assert proc.returncode == 0, proc.stderr
    content = secrets_toml(record)
    assert 'ADMIN_TOKEN = "admin-token"' in content
    assert "LITELLM_API_KEY" not in content and "LITELLM_BASE_URL" not in content


def test_up_writes_litellm_settings_when_set(tmp_path):
    proc, record = run_up(tmp_path, {"LITELLM_API_KEY": KEY_VALUE, "LITELLM_BASE_URL": GATEWAY_URL})
    assert proc.returncode == 0, proc.stderr
    lines = secrets_toml(record).splitlines()
    assert f'LITELLM_API_KEY = "{KEY_VALUE}"' in lines
    assert f'LITELLM_BASE_URL = "{GATEWAY_URL}"' in lines


@pytest.mark.parametrize("name", ["LITELLM_API_KEY", "LITELLM_BASE_URL"])
@pytest.mark.parametrize("bad", ['"', "\\", "\n", "\r"])
def test_up_rejects_invalid_litellm_values_before_kubectl(tmp_path, name, bad):
    proc, record = run_up(tmp_path, {name: f"a{bad}b"})
    assert proc.returncode == 2
    assert f"{name} must not contain a double quote, backslash or line break" in proc.stderr
    assert not list(record.glob("*.args"))


def test_up_does_not_print_litellm_secret(tmp_path):
    proc, record = run_up(tmp_path, {"LITELLM_API_KEY": UNIQUE_VALUE, "LITELLM_BASE_URL": GATEWAY_URL})
    assert proc.returncode == 0, proc.stderr
    assert UNIQUE_VALUE not in proc.stdout + proc.stderr
    assert f'LITELLM_API_KEY = "{UNIQUE_VALUE}"' in secrets_toml(record)
