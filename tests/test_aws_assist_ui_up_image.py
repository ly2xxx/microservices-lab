"""AWS assist tutor, piece 1: aws-assist-ui/deploy/up.sh deploys the image AWS_ASSIST_UI_IMAGE (no ConfigMap, no
checksum), and keeps the Secret, the public NLB and the port-forward behaviour. kubectl is a fake on PATH.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "aws-assist-ui/deploy/aws-assist-ui.yaml"
IMAGE = "registry.example.com/aws-assist-ui:sha123"

FAKE_KUBECTL = r"""#!/usr/bin/env bash
line="$*"
printf '%s\n' "$line" >> "$KUBECTL_LOG"
case "$line" in
  *"apply -f -"*) cat > "$(mktemp "$KUBECTL_STDIN_DIR/stdin.XXXXXX")" ;;
esac
case "$line" in
  *"get service"*|*"get svc"*) printf 'lb.example.com' ;;
  *"get statefulset litellm-db"*) exit 1 ;;  # no LiteLLM Postgres here: database_url stays empty
esac
exit 0
"""


@pytest.fixture
def run_up(tmp_path):
    bin_dir, stdin_dir, log = tmp_path / "bin", tmp_path / "stdin", tmp_path / "kubectl.log"
    bin_dir.mkdir()
    stdin_dir.mkdir()
    kubectl = bin_dir / "kubectl"
    kubectl.write_text(FAKE_KUBECTL)
    kubectl.chmod(0o755)
    (bin_dir / "sleep").write_text("#!/usr/bin/env bash\nexit 0\n")
    (bin_dir / "sleep").chmod(0o755)

    def run(env: dict, unset: tuple = ()):
        full = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "KUBECTL_LOG": str(log),
                "KUBECTL_STDIN_DIR": str(stdin_dir), **env}
        full.pop("GITHUB_STEP_SUMMARY", None)
        for name in unset:
            full.pop(name, None)
        proc = subprocess.run(["bash", "aws-assist-ui/deploy/up.sh"], cwd=ROOT, env=full, text=True, capture_output=True)
        lines = log.read_text().splitlines() if log.exists() else []
        docs = [path.read_text() for path in sorted(stdin_dir.iterdir())]
        return proc, lines, docs

    return run


def test_manifest_uses_placeholder_image_and_no_configmap():
    text = MANIFEST.read_text(encoding="utf-8")
    assert "image: __IMAGE__" in text
    for gone in ("__CHECKSUM__", "checksum/config", "configMap:", "volumeMounts:", "name: app\n"):
        assert gone not in text, gone
    for kept in ("runAsNonRoot: true", "readOnlyRootFilesystem: true", "allowPrivilegeEscalation: false", 'drop: ["ALL"]'):
        assert kept in text, kept


def test_up_requires_image_before_kubectl(run_up):
    proc, lines, _ = run_up({"DEPLOY_PROFILE": "production", "AWS_ASSIST_UI_TOKEN": "secret-token"},
                            unset=("AWS_ASSIST_UI_IMAGE",))
    assert proc.returncode == 2
    assert lines == []


def test_up_substitutes_image_and_regions_without_configmap(run_up):
    proc, _, docs = run_up({"AWS_ASSIST_UI_IMAGE": IMAGE, "REGIONS": "eu-west-1,ap-east-1",
                            "DEPLOY_PROFILE": "production", "AWS_ASSIST_UI_TOKEN": "secret-token"})
    assert proc.returncode == 0, proc.stderr
    [deployment] = [d for d in docs if "kind: Deployment" in d]
    assert f"image: {IMAGE}" in deployment and "__IMAGE__" not in deployment
    assert 'value: "eu-west-1,ap-east-1"' in deployment and "__REGIONS__" not in deployment
    for gone in ("__CHECKSUM__", "checksum/config", "configMap:"):
        assert gone not in deployment, gone


def test_up_deletes_configmap_and_applies_secret(run_up):
    proc, lines, docs = run_up({"AWS_ASSIST_UI_IMAGE": IMAGE, "DEPLOY_PROFILE": "production",
                                "AWS_ASSIST_UI_TOKEN": "secret-token"})
    assert proc.returncode == 0, proc.stderr
    assert "delete configmap aws-assist-ui-app -n aws-assist --ignore-not-found" in lines
    assert not [line for line in lines if "create configmap" in line]
    assert not [line for line in lines if line.startswith("apply") and "aws-assist-ui-app" in line]
    assert not [d for d in docs if "kind: ConfigMap" in d]
    [secret] = [d for d in docs if "kind: Secret" in d]
    # base64 in `data`, so no character of the token can break the YAML (tests/test_aws_assist_ui_deploy.py)
    assert "name: aws-assist-ui" in secret and 'token: "c2VjcmV0LXRva2Vu"' in secret
    assert 'database_url: ""' in secret  # base64 of the empty URL: no LiteLLM Postgres
    assert "secret-token" not in proc.stdout and "secret-token" not in proc.stderr


@pytest.mark.parametrize("env", [{"DEPLOY_PROFILE": "staging"}, {"REGIONS": "not-a-region"}])
def test_invalid_profile_and_regions_exit_before_kubectl(run_up, env):
    proc, lines, _ = run_up({"AWS_ASSIST_UI_IMAGE": IMAGE, **env})
    assert proc.returncode == 2
    assert lines == []


def test_production_profile_prints_port_forward(run_up):
    proc, lines, _ = run_up({"AWS_ASSIST_UI_IMAGE": IMAGE, "DEPLOY_PROFILE": "production", "AWS_ASSIST_UI_TOKEN": "tok"})
    assert proc.returncode == 0, proc.stderr
    assert "kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80" in proc.stdout
    assert "delete service aws-assist-ui-public -n aws-assist --ignore-not-found" in lines


def test_dev_profile_with_token_applies_public_and_prints_url(run_up):
    proc, lines, docs = run_up({"AWS_ASSIST_UI_IMAGE": IMAGE, "DEPLOY_PROFILE": "dev", "AWS_ASSIST_UI_TOKEN": "tok",
                             "AWS_ASSIST_UI_CERT_ARN": "arn:aws:acm:eu-west-1:123456789012:certificate/abc-123"})
    assert proc.returncode == 0, proc.stderr
    assert "apply -f aws-assist-ui/deploy/public.yaml" not in lines and "apply -f -" in lines
    assert "AWS assist UI: https://lb.example.com/" in proc.stdout
    assert [d for d in docs if "aws-assist-ui-public" in d and "port: 443" in d]
