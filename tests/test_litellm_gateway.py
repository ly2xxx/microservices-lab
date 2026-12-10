"""LiteLLM gateway, piece 3: the manifest, its apply script (fake kubectl) and the deploy step."""
import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "litellm" / "deploy" / "litellm.yaml"
IMAGE = "ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def manifest_documents(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?m)^---\s*$", text) if part.strip() and "kind:" in part]


def document(text: str, kind: str, name: str) -> str:
    for doc in manifest_documents(text):
        if re.search(rf"^kind: {kind}$", doc, re.M) and re.search(rf"^  name: {re.escape(name)}$", doc, re.M):
            return doc
    raise AssertionError(f"missing {kind}/{name}")


def deployment() -> str:
    return document(read(MANIFEST), "Deployment", "litellm")


def test_manifest_has_llm_namespace():
    doc = document(read(MANIFEST), "Namespace", "llm")
    assert "apiVersion: v1" in doc and "name: llm" in doc


def test_manifest_configmap_aliases_and_master_key():
    doc = document(read(MANIFEST), "ConfigMap", "litellm-config")
    assert "config.yaml: |" in doc and doc.count("model_name:") == 2
    for part in ("model_name: scorecard-vision", "model_name: summary", "model: ollama_chat/${LITELLM_SCORECARD_MODEL}",
                 "model: ollama_chat/${LITELLM_SUMMARY_MODEL}", "master_key: os.environ/LITELLM_MASTER_KEY"):
        assert part in doc
    assert doc.count("api_base: https://ollama.com") == 2 and doc.count("api_key: os.environ/OLLAMA_API_KEY") == 2


def test_manifest_deployment_replicas_image_args_and_secret():
    doc = deployment()
    assert "replicas: 1" in doc and f"image: {IMAGE}" in doc
    assert re.search(r"args:\n\s+- --config\n\s+- /app/config.yaml\n\s+- --port\n\s+- \"4000\"", doc)
    assert re.search(r"envFrom:\n\s+- secretRef:\n\s+name: litellm-secrets", doc)


def test_manifest_deployment_volumes_and_mounts():
    doc = deployment()
    for part in ("mountPath: /app/config.yaml", "subPath: config.yaml", "readOnly: true", "name: litellm-config",
                 "key: config.yaml", "emptyDir: {}", "mountPath: /tmp"):
        assert part in doc


def test_manifest_deployment_security_contexts():
    doc = deployment()
    for part in ("runAsNonRoot: true", "type: RuntimeDefault", "readOnlyRootFilesystem: true",
                 "allowPrivilegeEscalation: false", "drop:\n                - ALL"):
        assert part in doc


def test_manifest_deployment_resources():
    doc = deployment()
    assert re.search(r"requests:\n\s+cpu: 100m\n\s+memory: 1Gi", doc)
    assert re.search(r"limits:\n\s+memory: 1536Mi", doc) and not re.search(r"limits:\n\s+cpu:", doc)


def test_manifest_deployment_probes():
    doc = deployment()
    assert re.search(r"readinessProbe:\n\s+httpGet:\n\s+path: /health/readiness\n\s+port: 4000", doc)
    assert re.search(r"livenessProbe:\n\s+httpGet:\n\s+path: /health/liveliness\n\s+port: 4000", doc)
    assert re.search(r"startupProbe:\n\s+httpGet:\n\s+path: /health/liveliness\n\s+port: 4000\n"
                     r"\s+periodSeconds: 5\n\s+failureThreshold: 60", doc)
    assert doc.index("startupProbe:") < doc.index("readinessProbe:")


def test_manifest_deployment_has_checksum_annotation():
    doc = deployment()
    template = doc[doc.index("  template:\n"):doc.index("    spec:\n", doc.index("  template:\n"))]
    assert re.search(r"annotations:\n\s+checksum/config: \"\$\{LITELLM_CONFIG_CHECKSUM\}\"", template)


def test_manifest_service_cluster_ip_and_selector():
    doc = document(read(MANIFEST), "Service", "litellm")
    for part in ("type: ClusterIP", "port: 4000", "targetPort: 4000"):
        assert part in doc
    # The selector itself, not just the metadata label, must pick the Deployment's pods.
    assert re.search(r"selector:\n\s+app: litellm", doc)
    assert re.search(r"template:\n\s+metadata:\n\s+labels:\n\s+app: litellm", document(read(MANIFEST), "Deployment", "litellm"))


def test_manifest_networkpolicy_ingress_rules():
    doc = document(read(MANIFEST), "NetworkPolicy", "litellm")
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm", doc)
    assert re.search(r"policyTypes:\n\s+- Ingress", doc) and "Egress" not in doc  # it must still reach ollama.com
    assert doc.count("namespaceSelector:") == 3 and re.findall(r"port: (\d+)", doc) == ["4000"]
    for part in ("protocol: TCP", "app.kubernetes.io/part-of: gco-dev", "kubernetes.io/metadata.name: llm",
                 "kubernetes.io/metadata.name: aws-assist"):
        assert part in doc


def test_manifest_has_no_public_service():
    text = read(MANIFEST)
    assert "LoadBalancer" not in text and "NodePort" not in text and "kind: Ingress" not in text


# ---------------------------------------------------------------- litellm/deploy/up.sh with a fake kubectl

SCRIPT = REPO_ROOT / "litellm" / "deploy" / "up.sh"
FAKE_KUBECTL = r'''#!/usr/bin/env bash
# Records each call; in `create ... | apply`, stdin is read first and the number taken under a lock.
data=""
case " $* " in *" -f - "*) data="$(cat)" ;; esac
exec 9>"$RECORD_DIR/lock"; flock 9
n=$(( $(cat "$RECORD_DIR/count" 2>/dev/null || echo 0) + 1 ))
echo "$n" > "$RECORD_DIR/count"
printf '%s\n' "$*" > "$RECORD_DIR/args-$n.txt"
printf '%s' "$data" > "$RECORD_DIR/stdin-$n.yaml"
flock -u 9
if [ -n "${FAIL_ON:-}" ] && printf '%s' "$*" | grep -qF -- "$FAIL_ON"; then exit 1; fi
case "$*" in *"/health/readiness"*) printf '{"status":"healthy","db":"connected"}\n' ;; esac
if [ "$1 $2 $3" = "get secret litellm-db" ] && [ "${DB_SECRET_EXISTS:-0}" != "1" ]; then exit 1; fi
if [ "$1 $2" = "create secret" ] && printf '%s' "$*" | grep -qF -- "--dry-run=client"; then
  printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: litellm-secrets\n'
fi
'''
CLEARED = ("LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "LITELLM_SCORECARD_MODEL", "LITELLM_SUMMARY_MODEL",
           "FAIL_ON", "EKS_CLUSTER_NAME", "DB_SECRET_EXISTS", "LITELLM_UI_ALLOWED_CIDRS", "DEPLOY_PROFILE")
KEYS = {"LITELLM_MASTER_KEY": "master-secret", "LITELLM_OLLAMA_API_KEY": "ollama-secret"}


def _run_litellm_up(tmp_path: Path, env: dict[str, str], fail_on: str | None = None):
    bin_dir, record_dir = tmp_path / "bin", tmp_path / "record"
    bin_dir.mkdir(exist_ok=True)
    record_dir.mkdir(exist_ok=True)
    (bin_dir / "kubectl").write_text(FAKE_KUBECTL)
    (bin_dir / "kubectl").chmod(0o755)
    full = {k: v for k, v in os.environ.items() if k not in CLEARED}
    # UI off: these tests pin the gateway's own call sequence (the console has tests/test_litellm_ui.py).
    full.update({"EKS_CLUSTER_NAME": "test-cluster", "DB_SECRET_EXISTS": "0", "LITELLM_UI_ALLOWED_CIDRS": "off"})
    full.update(env, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", RECORD_DIR=str(record_dir))
    if fail_on:
        full["FAIL_ON"] = fail_on
    proc = subprocess.run(["bash", str(SCRIPT)], cwd=REPO_ROOT, env=full, text=True, capture_output=True)
    return proc, record_dir


def _recorded_calls(record_dir: Path) -> list[dict[str, str]]:
    count = int((record_dir / "count").read_text()) if (record_dir / "count").exists() else 0
    return [{"args": (record_dir / f"args-{n}.txt").read_text().strip(),
             "stdin": (record_dir / f"stdin-{n}.yaml").read_text()} for n in range(1, count + 1)]


@pytest.mark.parametrize("missing", ["LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "EKS_CLUSTER_NAME"])
def test_script_requires_keys_before_kubectl(tmp_path, missing):
    proc, record_dir = _run_litellm_up(tmp_path, {**KEYS, missing: ""})
    assert proc.returncode == 2 and f"set {missing}" in proc.stderr
    assert not (record_dir / "count").exists()


def _checksum(scorecard: str, summary: str, master: str, ollama: str) -> str:
    return hashlib.sha256(f"{scorecard}\n{summary}\n{master}\n{ollama}\n".encode()).hexdigest()[:16]


def _manifest_call(calls: list[dict[str, str]]) -> dict[str, str]:
    (manifest,) = [call for call in calls if call["args"] == "apply -f -" and "kind: Deployment" in call["stdin"]]
    return manifest


def test_script_applies_namespace_secret_manifest_rollout_then_healthcheck(tmp_path):
    proc, record_dir = _run_litellm_up(tmp_path, KEYS)
    assert proc.returncode == 0, proc.stderr
    calls = _recorded_calls(record_dir)
    assert len(calls) == 13
    (namespace, namespace_apply, storage_class, create, secret, db_get, db_create, db_apply, db_rollout,
     manifest, rollout, smoke, ui_delete) = calls
    assert namespace["args"] == "create namespace llm --dry-run=client -o yaml"
    assert namespace_apply["args"] == "apply -f -"
    assert storage_class["args"] == "apply -f -" and "kind: StorageClass" in storage_class["stdin"]
    assert create["args"].startswith("create secret generic litellm-secrets")
    assert secret["args"] == "apply -f -" and "kind: Secret" in secret["stdin"] and "name: litellm-secrets" in secret["stdin"]
    assert db_get["args"] == "get secret litellm-db --namespace llm"
    assert db_create["args"].startswith("create secret generic litellm-db --namespace llm")
    assert db_apply["args"] == "apply -f litellm/deploy/litellm-db.yaml"
    assert db_rollout["args"] == "rollout status statefulset/litellm-db -n llm --timeout=300s"
    assert manifest is _manifest_call(calls)
    assert re.search(r"kind: Namespace\nmetadata:\n\s+name: llm", manifest["stdin"])
    assert manifest["stdin"].count("model: ollama_chat/gemma4:31b-cloud") == 2 and "${LITELLM_" not in manifest["stdin"]
    assert rollout["args"] == "rollout status deployment/litellm -n llm --timeout=300s"
    for part in ("run litellm-healthcheck-", "--namespace llm", "--image=curlimages/curl:8.11.1", "--restart=Never", "--rm",
                 "-i", "curl -fsS http://litellm.llm.svc.cluster.local:4000/health/readiness"):
        assert part in smoke["args"]
    assert not any("delete pod" in call["args"] for call in calls)
    assert ui_delete["args"] == "delete service,networkpolicy litellm-ui -n llm --ignore-not-found"


def test_script_secret_has_llm_namespace_and_expected_keys(tmp_path):
    proc, record_dir = _run_litellm_up(tmp_path, KEYS)
    assert proc.returncode == 0, proc.stderr
    (create,) = [call for call in _recorded_calls(record_dir) if call["args"].startswith("create secret generic litellm-secrets")]
    for part in ("create secret generic litellm-secrets", "--namespace llm", "--from-literal=LITELLM_MASTER_KEY=master-secret",
                 "--from-literal=OLLAMA_API_KEY=ollama-secret", "--dry-run=client", "-o yaml"):
        assert part in create["args"]


def test_script_uses_unique_healthcheck_pod_names(tmp_path):
    names = []
    for run in ("a", "b"):
        (tmp_path / run).mkdir()
        proc, record_dir = _run_litellm_up(tmp_path / run, KEYS)
        assert proc.returncode == 0, proc.stderr
        (smoke,) = [c["args"] for c in _recorded_calls(record_dir) if c["args"].startswith("run litellm-healthcheck-")]
        names.append(re.match(r"run (litellm-healthcheck-\d+-\d+) ", smoke).group(1))
    assert names[0] != names[1]


@pytest.mark.parametrize("change", [{"LITELLM_SUMMARY_MODEL": "other-model"},
                                    {"LITELLM_OLLAMA_API_KEY": "-".join(("another", "value"))}])
def test_script_checksum_changes_with_model_or_key(tmp_path, change):
    values = []
    for run, env in (("before", KEYS), ("after", {**KEYS, **change})):
        (tmp_path / run).mkdir()
        proc, record_dir = _run_litellm_up(tmp_path / run, env)
        assert proc.returncode == 0, proc.stderr
        annotation = re.search(r'checksum/config: "([0-9a-f]{16})"', _manifest_call(_recorded_calls(record_dir))["stdin"])
        assert annotation, "no rendered checksum"
        expected = _checksum(env.get("LITELLM_SCORECARD_MODEL", "gemma4:31b-cloud"),
                             env.get("LITELLM_SUMMARY_MODEL", "gemma4:31b-cloud"),
                             env["LITELLM_MASTER_KEY"], env["LITELLM_OLLAMA_API_KEY"])
        assert annotation.group(1) == expected
        values.append(annotation.group(1))
    assert values[0] != values[1]


@pytest.mark.parametrize("override, model", [({"LITELLM_SCORECARD_MODEL": "score-only"}, "score-only"),
                                             ({"LITELLM_SUMMARY_MODEL": "summary-only"}, "summary-only")])
def test_script_model_overrides(tmp_path, override, model):
    proc, record_dir = _run_litellm_up(tmp_path, {**KEYS, **override})
    assert proc.returncode == 0, proc.stderr
    manifest = _manifest_call(_recorded_calls(record_dir))["stdin"]
    assert f"ollama_chat/{model}" in manifest and "ollama_chat/gemma4:31b-cloud" in manifest
    assert "${LITELLM_" not in manifest


def test_script_does_not_print_secret_values(tmp_path):
    proc, _ = _run_litellm_up(tmp_path, {"LITELLM_MASTER_KEY": "master-unique-123",
                                         "LITELLM_OLLAMA_API_KEY": "ollama-unique-456"})
    assert proc.returncode == 0
    assert "master-unique-123" not in proc.stdout + proc.stderr and "ollama-unique-456" not in proc.stdout + proc.stderr


@pytest.mark.parametrize("fail_on", ["rollout status", "run litellm-healthcheck"])
def test_script_fails_when_rollout_or_smoke_test_fails(tmp_path, fail_on):
    proc, _ = _run_litellm_up(tmp_path, KEYS, fail_on=fail_on)
    assert proc.returncode != 0


def test_script_passes_bash_syntax_check():
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)


# ---------------------------------------------------------------- the deploy job step

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy.yaml"


def _workflow_steps(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    return {m.group(1): text[m.start():(matches[i + 1].start() if i + 1 < len(matches) else len(text))]
            for i, m in enumerate(matches)}


def _run_block(step: str) -> str:
    lines = step.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "run: |")
    body = [line for line in lines[start + 1:]]
    indent = min(len(line) - len(line.lstrip()) for line in body if line.strip())
    out = []
    for line in body:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        out.append(line[indent:])
    return "\n".join(out)


def _deploy_job_steps() -> dict[str, str]:
    text = read(WORKFLOW)
    return _workflow_steps(text[text.index("\n  deploy:\n"):text.index("\n  destroy:\n")])


def test_deploy_workflow_has_litellm_step_after_eks():
    steps = _deploy_job_steps()
    names = list(steps)
    # The AWS Load Balancer Controller installs the UI's NLB, so it goes up right after the app
    # deploy and before LiteLLM (which creates and waits on that NLB).
    assert names.index("Install AWS Load Balancer Controller") == names.index("Deploy to EKS") + 1
    assert names.index("Deploy LiteLLM gateway") == names.index("Install AWS Load Balancer Controller") + 1
    block = steps["Deploy LiteLLM gateway"]
    for part in ("LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}",
                 "LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}", "bash ./litellm/deploy/up.sh"):
        assert part in block
    assert "secrets." not in _run_block(block)


def _run_step(tmp_path: Path, master_key: str):
    (tmp_path / "litellm" / "deploy").mkdir(parents=True)
    marker = tmp_path / "invoked"
    (tmp_path / "litellm" / "deploy" / "up.sh").write_text('echo once >> "$MARKER"\n')
    proc = subprocess.run(["bash", "-e", "-c", _run_block(_deploy_job_steps()["Deploy LiteLLM gateway"])],
                          cwd=tmp_path, env={**os.environ, "LITELLM_MASTER_KEY": master_key, "MARKER": str(marker)},
                          text=True, capture_output=True)
    return proc, marker


def test_deploy_workflow_litellm_step_skips_when_master_key_empty(tmp_path):
    proc, marker = _run_step(tmp_path, "")
    assert proc.returncode == 0 and "skipping LiteLLM gateway" in proc.stdout and not marker.exists()


def test_deploy_workflow_litellm_step_invokes_script_when_master_key_set(tmp_path):
    proc, marker = _run_step(tmp_path, "fake-master")
    assert proc.returncode == 0 and marker.read_text() == "once\n"
