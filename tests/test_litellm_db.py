"""LiteLLM console, piece 3: the gp3 StorageClass, Postgres for LiteLLM, and how litellm/deploy/up.sh provisions it."""
import os
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STORAGE_CLASS = REPO_ROOT / "platform" / "storage-class.yaml"
DB_MANIFEST = REPO_ROOT / "litellm" / "deploy" / "litellm-db.yaml"
POSTGRES_IMAGE = "postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _document(text: str, kind: str, name: str) -> str:
    for doc in re.split(r"(?m)^---\s*$", text):
        if re.search(rf"^kind: {kind}$", doc, re.M) and re.search(rf"^  name: {re.escape(name)}$", doc, re.M):
            return doc
    raise AssertionError(f"missing {kind}/{name}")


def test_storage_class_has_gp3_encryption_cluster_tag_and_retention():
    doc = _document(_read(STORAGE_CLASS), "StorageClass", "gp3")
    for part in ("apiVersion: storage.k8s.io/v1", "provisioner: ebs.csi.aws.com", "type: gp3", 'encrypted: "true"',
                 'tagSpecification_1: "microservices-lab/cluster=${EKS_CLUSTER_NAME}"', "reclaimPolicy: Delete",
                 "volumeBindingMode: WaitForFirstConsumer", "allowVolumeExpansion: true"):
        assert part in doc, part


def test_database_statefulset_is_pinned_hardened_and_uses_secret():
    doc = _document(_read(DB_MANIFEST), "StatefulSet", "litellm-db")
    for part in ("namespace: llm", "replicas: 1", "serviceName: litellm-db", f"image: {POSTGRES_IMAGE}",
                 "runAsUser: 70", "runAsGroup: 70", "fsGroup: 70", "runAsNonRoot: true", "type: RuntimeDefault",
                 "readOnlyRootFilesystem: true", "allowPrivilegeEscalation: false"):
        assert part in doc, part
    assert re.search(r"drop:\n\s+- ALL", doc)
    for name, value in (("POSTGRES_USER", "litellm"), ("POSTGRES_DB", "litellm"),
                        ("PGDATA", "/var/lib/postgresql/data/pgdata")):
        assert re.search(rf"- name: {name}\n\s+value: {re.escape(value)}\n", doc), name
    assert re.search(r"- name: POSTGRES_PASSWORD\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: litellm-db\n"
                     r"\s+key: POSTGRES_PASSWORD", doc)


def test_database_statefulset_probe_resources_and_claim():
    doc = _document(_read(DB_MANIFEST), "StatefulSet", "litellm-db")
    template = doc[doc.index("  template:"):doc.index("    spec:")]
    assert 'cluster-autoscaler.kubernetes.io/safe-to-evict: "false"' in template
    assert re.search(r"requests:\n\s+cpu: 50m\n\s+memory: 128Mi\n\s+limits:\n\s+memory: 512Mi", doc)
    assert re.search(r"readinessProbe:\n\s+exec:\n\s+command:\n\s+- sh\n\s+- -c\n\s+- pg_isready -U litellm -d litellm", doc)
    for name, path in (("data", "/var/lib/postgresql/data"), ("postgres-run", "/var/run/postgresql"), ("tmp", "/tmp")):
        assert re.search(rf"- name: {name}\n\s+mountPath: {re.escape(path)}\n", doc), name
    for name in ("postgres-run", "tmp"):
        assert re.search(rf"- name: {name}\n\s+emptyDir: {{}}", doc), name
    claims = doc[doc.index("volumeClaimTemplates:"):]
    for part in ("name: data", "- ReadWriteOnce", "storageClassName: gp3", "storage: 1Gi"):
        assert part in claims, part


def test_database_service_and_networkpolicy():
    text = _read(DB_MANIFEST)
    service = _document(text, "Service", "litellm-db")
    for part in ("namespace: llm", "type: ClusterIP", "app: litellm-db", "port: 5432", "targetPort: 5432"):
        assert part in service, part
    policy = _document(text, "NetworkPolicy", "litellm-db")
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm-db", policy)
    assert re.search(r"policyTypes:\n\s+- Ingress\n", policy)
    ingress = policy[policy.index("ingress:"):]
    assert ingress.count("- from:") == 1 and ingress.count("podSelector:") == 1
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm\n", ingress)
    # gco dev instances reach their own checkpoint database (scorecard approval, gco-dev/deploy/db.sh), and the
    # AWS assist UI its history database aws_assist (aws-assist-ui/deploy/db.sh).
    assert ingress.count("namespaceSelector:") == 2
    assert re.search(r"namespaceSelector:\n\s+matchLabels:\n\s+app\.kubernetes\.io/part-of: gco-dev\n", ingress)
    assert re.search(r"namespaceSelector:\n\s+matchLabels:\n\s+kubernetes\.io/metadata\.name: aws-assist\n", ingress)
    assert "ipBlock" not in ingress
    assert re.search(r"- protocol: TCP\n\s+port: 5432", ingress)


# ---------------------------------------------------------------- litellm/deploy/up.sh provisions the database

SCRIPT = REPO_ROOT / "litellm" / "deploy" / "up.sh"
FAKE_OPENSSL = "#!/usr/bin/env bash\nprintf '%048d' 0 | tr 0 a\n"
FAKE_KUBECTL = r"""#!/usr/bin/env bash
# In `create ... | apply`, stdin is read first and the call number taken under a lock.
data=""
case " $* " in *" -f - "*) data="$(cat)" ;; esac
exec 9>"$RECORD_DIR/lock"; flock 9
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$RECORD_DIR/count"
printf '%s' "$*" > "$RECORD_DIR/args-$n.txt"
[ -n "$data" ] && printf '%s' "$data" > "$RECORD_DIR/stdin-$n.yaml"
flock -u 9
if [ "$1 $2 $3" = "get secret litellm-db" ]; then [ "${DB_SECRET_EXISTS:-0}" = "1" ]; exit; fi
case "$*" in
  *curl*)
    if [ "${DB_CONNECTED:-1}" = "1" ]; then printf '{"status":"healthy","db":"connected"}'; else printf '{"status":"healthy"}'; fi ;;
esac
exit 0
"""
CLEARED = ("LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "LITELLM_SCORECARD_MODEL", "LITELLM_SUMMARY_MODEL",
           "EKS_CLUSTER_NAME", "DB_SECRET_EXISTS", "DB_CONNECTED", "LITELLM_UI_ALLOWED_CIDRS", "DEPLOY_PROFILE")
PASSWORD = "a" * 48


def _write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


def _fake_script_env(tmp_path: Path) -> tuple[dict[str, str], Path]:
    bin_dir, record = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir()
    record.mkdir()
    _write_executable(bin_dir / "kubectl", FAKE_KUBECTL)
    _write_executable(bin_dir / "openssl", FAKE_OPENSSL)
    env = {k: v for k, v in os.environ.items() if k not in CLEARED}
    env.update(PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD_DIR=str(record),
               LITELLM_MASTER_KEY="-".join(("fake", "master")), LITELLM_OLLAMA_API_KEY="-".join(("fake", "ollama")),
               EKS_CLUSTER_NAME="unit-test-cluster", DB_SECRET_EXISTS="0",
               LITELLM_UI_ALLOWED_CIDRS="off")  # the console has its own tests
    return env, record


def _run_up(tmp_path: Path, **overrides: str) -> tuple[subprocess.CompletedProcess, list[dict[str, str]]]:
    env, record = _fake_script_env(tmp_path)
    env.update(overrides)
    proc = subprocess.run(["bash", str(SCRIPT)], cwd=REPO_ROOT, env=env, text=True, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=30)
    count = int((record / "count").read_text()) if (record / "count").exists() else 0
    calls = [{"args": (record / f"args-{n}.txt").read_text(),
              "stdin": (record / f"stdin-{n}.yaml").read_text() if (record / f"stdin-{n}.yaml").exists() else ""}
             for n in range(1, count + 1)]
    return proc, calls


def _index(calls: list[dict[str, str]], predicate) -> int:
    (index,) = [i for i, call in enumerate(calls) if predicate(call)]
    return index


def test_script_requires_eks_cluster_name_before_kubectl(tmp_path):
    proc, calls = _run_up(tmp_path, EKS_CLUSTER_NAME="")
    assert proc.returncode == 2 and "set EKS_CLUSTER_NAME" in proc.stderr
    assert calls == []


def test_script_applies_storage_class_with_cluster_tag(tmp_path):
    proc, calls = _run_up(tmp_path)
    assert proc.returncode == 0, proc.stderr
    (stdin,) = [call["stdin"] for call in calls if "kind: StorageClass" in call["stdin"]]
    assert "microservices-lab/cluster=unit-test-cluster" in stdin and "${EKS_CLUSTER_NAME}" not in stdin


def test_script_creates_database_secret_with_generated_password_when_missing(tmp_path):
    proc, calls = _run_up(tmp_path, DB_SECRET_EXISTS="0")
    assert proc.returncode == 0, proc.stderr
    (create,) = [call["args"] for call in calls if call["args"].startswith("create secret generic litellm-db")]
    assert "--namespace llm" in create and "--dry-run" not in create
    password = re.search(r"--from-literal=POSTGRES_PASSWORD=([0-9a-f]{48})(?: |$)", create).group(1)
    assert password == PASSWORD
    url = re.search(r"--from-literal=DATABASE_URL=(\S+)", create).group(1)
    assert url == f"postgresql://litellm:{password}@litellm-db.llm.svc.cluster.local:5432/litellm"
    assert password not in proc.stdout + proc.stderr


def test_script_reuses_existing_database_secret(tmp_path):
    proc, calls = _run_up(tmp_path, DB_SECRET_EXISTS="1")
    assert proc.returncode == 0, proc.stderr
    assert not any("create secret generic litellm-db" in call["args"] for call in calls)
    assert any(call["args"] == "rollout status deployment/litellm -n llm --timeout=300s" for call in calls)
    assert any(call["args"].startswith("run litellm-healthcheck-") for call in calls)


def test_script_orders_storage_database_and_litellm(tmp_path):
    proc, calls = _run_up(tmp_path, DB_SECRET_EXISTS="0")
    assert proc.returncode == 0, proc.stderr
    order = [
        _index(calls, lambda c: c["args"] == "create namespace llm --dry-run=client -o yaml") + 1,
        _index(calls, lambda c: "kind: StorageClass" in c["stdin"]),
        _index(calls, lambda c: c["args"] == "get secret litellm-db --namespace llm"),
        _index(calls, lambda c: c["args"].startswith("create secret generic litellm-db")),
        _index(calls, lambda c: c["args"] == "apply -f litellm/deploy/litellm-db.yaml"),
        _index(calls, lambda c: c["args"] == "rollout status statefulset/litellm-db -n llm --timeout=300s"),
        _index(calls, lambda c: "kind: Deployment" in c["stdin"]),
        _index(calls, lambda c: c["args"] == "rollout status deployment/litellm -n llm --timeout=300s"),
        _index(calls, lambda c: c["args"].startswith("run litellm-healthcheck-")),
        _index(calls, lambda c: c["args"] == "delete service,networkpolicy litellm-ui -n llm --ignore-not-found"),
    ]
    assert order == sorted(order) and len(set(order)) == len(order)


def _deploy_step(workflow: str) -> str:
    text = _read(REPO_ROOT / ".github" / "workflows" / workflow)
    start = text.index("- name: Deploy LiteLLM gateway\n")
    end = text.find("\n      - name: ", start + 1)
    return text[start:end if end != -1 else len(text)]


def test_deploy_workflow_litellm_step_passes_eks_cluster_name():
    step = _deploy_step("deploy.yaml")
    assert "EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}" in step and "litellm/deploy/up.sh" in step


def test_gco_dev_workflow_litellm_step_passes_eks_cluster_name():
    step = _deploy_step("gco-dev.yaml")
    assert "EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}" in step and "litellm/deploy/up.sh" in step


# ---------------------------------------------------------------- LiteLLM uses the database

LITELLM_MANIFEST = REPO_ROOT / "litellm" / "deploy" / "litellm.yaml"


def test_litellm_manifest_connects_to_database_and_stores_models():
    text = _read(LITELLM_MANIFEST)
    config = _document(text, "ConfigMap", "litellm-config")
    settings = config[config.index("general_settings:"):]
    assert "master_key: os.environ/LITELLM_MASTER_KEY" in settings
    assert "database_url: os.environ/DATABASE_URL" in settings
    deployment = _document(text, "Deployment", "litellm")
    assert re.search(r"- name: DATABASE_URL\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: litellm-db\n\s+key: DATABASE_URL",
                     deployment)
    assert re.search(r'- name: STORE_MODEL_IN_DB\n\s+value: "True"', deployment)
    assert re.search(r"envFrom:\n\s+- secretRef:\n\s+name: litellm-secrets", deployment)


def test_script_smoke_requires_db_connected(tmp_path):
    proc, calls = _run_up(tmp_path, DB_CONNECTED="1", DB_SECRET_EXISTS="0")
    assert proc.returncode == 0, proc.stderr
    (smoke,) = [call["args"] for call in calls if call["args"].startswith("run litellm-healthcheck-")]
    assert "http://litellm.llm.svc.cluster.local:4000/health/readiness" in smoke
    assert not any("health/liveliness" in call["args"] for call in calls)
    assert "health/liveliness" not in proc.stdout + proc.stderr
    assert '"db":"connected"' not in proc.stdout  # the body is checked, not printed


def test_script_smoke_fails_without_db_connected(tmp_path):
    proc, _ = _run_up(tmp_path, DB_CONNECTED="0", DB_SECRET_EXISTS="0")
    assert proc.returncode != 0
    assert "LiteLLM readiness did not report db connected" in proc.stderr
