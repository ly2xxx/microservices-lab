"""Scorecard approval, piece 4: each gco dev instance's checkpoint database in the shared Postgres.

Scripts run with a fake kubectl (and openssl) on PATH; no cluster.
"""
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_SCRIPT = "scripts/gco-dev-db.sh"
EXEC = "exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm"
PASSWORD = "0123456789abcdef" * 3

FAKE_KUBECTL = r"""#!/usr/bin/env bash
echo "$*" >> "$FAKE_KUBECTL_LOG"
case "$*" in
  exec*) cat >> "$FAKE_KUBECTL_STDIN"; exit "${FAKE_EXEC_EXIT:-0}" ;;
  "get namespaces -l"*) cat "${FAKE_NAMESPACES:-/dev/null}" ;;
  "get namespace llm"*) [ "${FAKE_NAMESPACE_EXISTS:-1}" = "1" ] && echo namespace/llm ;;
  "get statefulset litellm-db -n llm"*) [ "${FAKE_STATEFULSET_EXISTS:-1}" = "1" ] && echo statefulset.apps/litellm-db ;;
  "create secret"*) cat >> "$FAKE_SECRET_STDIN"; printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: gco-secrets\n' ;;
  *) [ -t 0 ] || cat > /dev/null ;;
esac
exit 0
"""
FAKE_OPENSSL = f"#!/usr/bin/env bash\necho {PASSWORD}\n"
FAKE_ENVSUBST = "#!/usr/bin/env bash\ncat\n"
CLEARED = ("NAMESPACE", "NOW", "ALL", "GCO_CHECKPOINT_DB_URL", "LEAGUE_UPLOAD_CODE", "OLLAMA_API_KEY", "OLLAMA_MODEL",
           "LITELLM_API_KEY", "LITELLM_BASE_URL")


def _env(tmp_path: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in (("kubectl", FAKE_KUBECTL), ("openssl", FAKE_OPENSSL), ("envsubst", FAKE_ENVSUBST)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in CLEARED}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", FAKE_KUBECTL_LOG=str(tmp_path / "kubectl.log"),
               FAKE_KUBECTL_STDIN=str(tmp_path / "psql.sql"), FAKE_SECRET_STDIN=str(tmp_path / "secret.toml"))
    env.update(extra or {})
    return env


def _run(tmp_path, args, extra=None):
    return subprocess.run(["bash", *args], cwd=REPO_ROOT, env=_env(tmp_path, extra), text=True, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=30)


def run_db(tmp_path, args, *, namespace_exists=True, statefulset_exists=True):
    return _run(tmp_path, [DB_SCRIPT, *args], {"FAKE_NAMESPACE_EXISTS": "1" if namespace_exists else "0",
                                               "FAKE_STATEFULSET_EXISTS": "1" if statefulset_exists else "0"})


def _log(tmp_path) -> list[str]:
    path = tmp_path / "kubectl.log"
    return path.read_text().splitlines() if path.exists() else []


def _sql(tmp_path) -> str:
    path = tmp_path / "psql.sql"
    return path.read_text() if path.exists() else ""


def test_create_prints_only_connection_url(tmp_path):
    proc = run_db(tmp_path, ["create", "gco-alice-1"])
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == (f"postgresql://gco_alice_1:{PASSWORD}@litellm-db.llm.svc.cluster.local:5432/gco_alice_1\n")
    assert proc.stderr == ""
    assert _log(tmp_path) == [EXEC]
    sql = _sql(tmp_path)
    for part in ("CREATE ROLE", "pg_roles WHERE rolname = 'gco_alice_1'", f"ALTER ROLE \"gco_alice_1\" WITH LOGIN PASSWORD '{PASSWORD}'",
                 "CREATE DATABASE", "OWNER", "pg_database WHERE datname = 'gco_alice_1'", "\\gexec"):
        assert part in sql, part


def test_create_fails_when_psql_fails(tmp_path):
    proc = _run(tmp_path, [DB_SCRIPT, "create", "gco-alice"], {"FAKE_EXEC_EXIT": "1"})
    assert proc.returncode != 0 and "postgresql://" not in proc.stdout


@pytest.mark.parametrize("args", [[], ["create"], ["create", ""], ["drop", "alice"], ["drop", "gco-Alice"],
                                  ["create", "gco-alice", "extra"], ["delete", "gco-alice"], ["create", "gco-a;b"]])
def test_create_and_drop_reject_missing_empty_and_invalid_namespaces(tmp_path, args):
    proc = run_db(tmp_path, args)
    assert proc.returncode == 2 and "postgresql://" not in proc.stdout
    assert _log(tmp_path) == []


def test_drop_sends_force_drop_and_role_drop_without_url(tmp_path):
    proc = run_db(tmp_path, ["drop", "gco-alice"])
    assert proc.returncode == 0 and proc.stdout == ""
    sql = _sql(tmp_path)
    assert sql.index('DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);') < sql.index('DROP ROLE IF EXISTS "gco_alice";')
    assert EXEC in _log(tmp_path)


@pytest.mark.parametrize("namespace_exists, statefulset_exists", [(False, True), (True, False), (False, False)])
def test_drop_succeeds_when_postgres_is_absent(tmp_path, namespace_exists, statefulset_exists):
    proc = run_db(tmp_path, ["drop", "gco-alice"], namespace_exists=namespace_exists,
                  statefulset_exists=statefulset_exists)
    assert proc.returncode == 0 and proc.stdout == ""
    assert not [line for line in _log(tmp_path) if line.startswith("exec")]


def test_network_policy_admits_gco_dev_namespaces_on_5432_text():
    text = (REPO_ROOT / "kubernetes" / "litellm-db.yaml").read_text()
    policy = text[text.index("kind: NetworkPolicy"):]
    assert "app.kubernetes.io/part-of: gco-dev" in policy and "app: litellm" in policy and "port: 5432" in policy


def test_network_policy_admits_gco_dev_namespaces_on_5432():
    yaml = pytest.importorskip("yaml")  # not installed in every environment; the text test above always runs
    docs = list(yaml.safe_load_all((REPO_ROOT / "kubernetes" / "litellm-db.yaml").read_text()))
    (policy,) = [d for d in docs if d and d["kind"] == "NetworkPolicy" and d["metadata"]["name"] == "litellm-db"]
    (rule,) = policy["spec"]["ingress"]
    assert {"podSelector": {"matchLabels": {"app": "litellm"}}} in rule["from"]
    assert {"namespaceSelector": {"matchLabels": {"app.kubernetes.io/part-of": "gco-dev"}}} in rule["from"]
    assert rule["ports"] == [{"protocol": "TCP", "port": 5432}]


def test_db_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", DB_SCRIPT], cwd=REPO_ROOT).returncode == 0
