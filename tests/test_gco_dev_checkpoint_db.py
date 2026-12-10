"""Scorecard approval, piece 4: each gco dev instance's checkpoint database in the shared Postgres.

Scripts run with a fake kubectl (and openssl) on PATH; no cluster.
"""
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_SCRIPT = "gco-dev/deploy/db.sh"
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
  apply*) cat > /dev/null ;;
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
    text = (REPO_ROOT / "litellm" / "deploy" / "litellm-db.yaml").read_text()
    policy = text[text.index("kind: NetworkPolicy"):]
    assert "app.kubernetes.io/part-of: gco-dev" in policy and "app: litellm" in policy and "port: 5432" in policy
    assert "kubernetes.io/metadata.name: aws-assist" in policy  # the AWS assist UI's history database


def test_network_policy_admits_gco_dev_namespaces_on_5432():
    yaml = pytest.importorskip("yaml")  # not installed in every environment; the text test above always runs
    docs = list(yaml.safe_load_all((REPO_ROOT / "litellm" / "deploy" / "litellm-db.yaml").read_text()))
    (policy,) = [d for d in docs if d and d["kind"] == "NetworkPolicy" and d["metadata"]["name"] == "litellm-db"]
    (rule,) = policy["spec"]["ingress"]
    assert {"podSelector": {"matchLabels": {"app": "litellm"}}} in rule["from"]
    assert {"namespaceSelector": {"matchLabels": {"app.kubernetes.io/part-of": "gco-dev"}}} in rule["from"]
    assert {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "aws-assist"}}} in rule["from"]
    assert rule["ports"] == [{"protocol": "TCP", "port": 5432}]


def test_db_script_passes_bash_syntax_check():
    assert subprocess.run(["bash", "-n", DB_SCRIPT], cwd=REPO_ROOT).returncode == 0


# ---------------------------------------------------------------- the up path

import re  # noqa: E402

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gco-dev.yaml"
UP_ENV = {"NAMESPACE": "gco-alice", "OWNER": "alice", "EXPIRES_AT": "123", "GCO_IMAGE": "image", "ADMIN_TOKEN": "admin"}
DB_URL = "postgresql://gco_alice:" + "-".join(("not", "a", "password")) + "@example:5432/gco_alice"
CODE = "-".join(("league", "code"))


def run_up(tmp_path, extra):
    return _run(tmp_path, ["gco-dev/deploy/up.sh"], {**UP_ENV, **extra})


def _secret_toml(tmp_path) -> str:
    path = tmp_path / "secret.toml"
    return path.read_text() if path.exists() else ""


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def steps(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


def run_text(block: str) -> str:
    return block[block.index("run:"):] if "run:" in block else ""


def test_up_script_writes_checkpoint_and_league_code_to_secrets_toml(tmp_path):
    proc = run_up(tmp_path, {"GCO_CHECKPOINT_DB_URL": DB_URL, "LEAGUE_UPLOAD_CODE": CODE})
    assert proc.returncode == 0, proc.stderr
    lines = _secret_toml(tmp_path).splitlines()
    assert 'ADMIN_TOKEN = "admin"' in lines
    assert f'GCO_CHECKPOINT_DB_URL = "{DB_URL}"' in lines and f'LEAGUE_UPLOAD_CODE = "{CODE}"' in lines
    assert DB_URL not in proc.stdout + proc.stderr and CODE not in proc.stdout + proc.stderr


@pytest.mark.parametrize("extra", [{}, {"GCO_CHECKPOINT_DB_URL": "", "LEAGUE_UPLOAD_CODE": ""}])
def test_up_script_omits_empty_checkpoint_and_league_code(tmp_path, extra):
    proc = run_up(tmp_path, extra)
    assert proc.returncode == 0, proc.stderr
    toml = _secret_toml(tmp_path)
    assert 'ADMIN_TOKEN = "admin"' in toml
    assert "GCO_CHECKPOINT_DB_URL =" not in toml and "LEAGUE_UPLOAD_CODE =" not in toml


@pytest.mark.parametrize("name", ["GCO_CHECKPOINT_DB_URL", "LEAGUE_UPLOAD_CODE"])
@pytest.mark.parametrize("bad", ['"', "\\", "\n"])
def test_up_script_rejects_unsafe_new_settings_before_secret_apply(tmp_path, name, bad):
    proc = run_up(tmp_path, {name: f"a{bad}b"})
    assert proc.returncode == 2
    assert f"{name} must not contain a double quote, backslash or line break" in proc.stderr
    assert not [line for line in _log(tmp_path) if "create secret" in line]


def test_checkpoint_step_is_between_gateway_and_up_step():
    text = workflow_text()
    gateway = text.index("name: Deploy LiteLLM gateway")
    checkpoint = text.index("name: Create gco checkpoint database")
    assert gateway < checkpoint < text.index("name: Start or update gco dev instance with LiteLLM")
    names = list(steps(text))
    assert names[names.index("Deploy LiteLLM gateway") + 1] == "Create gco checkpoint database"


def test_checkpoint_step_masks_and_exports_url_on_the_gateway_route_only():
    block = steps(workflow_text())["Create gco checkpoint database"]
    assert "if: inputs.action == 'up' && inputs.llm != 'direct'" in block
    run = run_text(block)
    for part in ('bash gco-dev/deploy/db.sh create "$NAMESPACE"', "::add-mask::", "GCO_CHECKPOINT_DB_URL=",
                 '>> "$GITHUB_ENV"'):
        assert part in run, part
    assert run.index("::add-mask::") < run.index('>> "$GITHUB_ENV"')
    assert "secrets." not in block


def test_up_step_env_has_checkpoint_url_and_league_code():
    all_steps = steps(workflow_text())
    block = all_steps["Start or update gco dev instance with LiteLLM"]
    assert "GCO_CHECKPOINT_DB_URL: ${{ env.GCO_CHECKPOINT_DB_URL }}" in block
    assert "LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}" in block
    assert "secrets.GCO_LEAGUE_UPLOAD_CODE" not in run_text(block)
    # The direct route has no gateway Postgres, so it gets neither setting.
    direct = all_steps["Start or update gco dev instance"]
    assert "GCO_CHECKPOINT_DB_URL" not in direct and "LEAGUE_UPLOAD_CODE" not in direct


# ---------------------------------------------------------------- teardown: down and the sweep

def run_down(tmp_path, extra=None):
    return _run(tmp_path, ["gco-dev/deploy/down.sh"], {"NAMESPACE": "gco-alice", **(extra or {})})


def run_sweep(tmp_path, namespaces, *, now=None, all_flag=None, extra=None):
    (tmp_path / "namespaces").write_text("".join(f"{line}\n" for line in namespaces))
    env = {"FAKE_NAMESPACES": str(tmp_path / "namespaces"), **(extra or {})}
    if now is not None:
        env["NOW"] = now
    if all_flag is not None:
        env["ALL"] = all_flag
    return _run(tmp_path, ["gco-dev/deploy/sweep.sh"], env)


def _index(log, prefix):
    return next(i for i, line in enumerate(log) if line.startswith(prefix))


def test_down_drops_database_before_deleting_namespace(tmp_path):
    proc = run_down(tmp_path)
    assert proc.returncode == 0, proc.stderr
    sql = _sql(tmp_path)
    assert 'DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);' in sql and 'DROP ROLE IF EXISTS "gco_alice";' in sql
    log = _log(tmp_path)
    assert _index(log, "exec") < _index(log, "delete namespace gco-alice")
    assert "postgresql://" not in proc.stdout


def test_down_still_deletes_the_namespace_when_the_drop_fails(tmp_path):
    proc = run_down(tmp_path, {"FAKE_EXEC_EXIT": "1"})
    assert proc.returncode == 0
    assert "could not drop the checkpoint database of gco-alice" in proc.stderr
    assert [line for line in _log(tmp_path) if line.startswith("delete namespace gco-alice")]


@pytest.mark.parametrize("line, now, all_flag, reason", [
    ("gco-alice\t9999999999", "2000", "1", "ALL=1"),
    ("gco-alice\t<no value>", "2000", None, "expiry is missing"),
    ("gco-alice\tsoon", "2000", None, "expiry is non-numeric"),
    ("gco-alice\t1000", "2000", None, "expired at 1000"),
])
def test_sweep_drops_database_for_each_delete_reason(tmp_path, line, now, all_flag, reason):
    proc = run_sweep(tmp_path, [line], now=now, all_flag=all_flag)
    assert proc.returncode == 0, proc.stderr
    assert 'DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);' in _sql(tmp_path)
    log = _log(tmp_path)
    assert _index(log, "exec") < _index(log, "delete namespace gco-alice")
    assert f"gco-alice deleted: {reason}" in proc.stdout


def test_sweep_does_not_drop_kept_namespace(tmp_path):
    proc = run_sweep(tmp_path, ["gco-alice\t3000"], now="2000")
    assert proc.returncode == 0 and "gco-alice kept" in proc.stdout
    assert not [line for line in _log(tmp_path) if line.startswith(("exec", "delete"))]


def test_sweep_continues_when_one_drop_fails(tmp_path):
    proc = run_sweep(tmp_path, ["gco-alice\t1000", "gco-bob\t1000"], now="2000", extra={"FAKE_EXEC_EXIT": "1"})
    assert proc.returncode == 0
    assert "gco-alice deleted" in proc.stdout and "gco-bob deleted" in proc.stdout
    assert proc.stderr.count("could not drop the checkpoint database") == 2


def test_readme_documents_league_upload_code():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    line = next(l for l in readme.splitlines() if "GCO_LEAGUE_UPLOAD_CODE" in l)
    assert "league upload code" in line and "secrets.toml" in line
