"""AWS assist tutor, piece 1: the AWS assist UI is built as an image (aws-assist-ui/Dockerfile) with its two
pinned runtime dependencies, from the repository root, by aws-assist-ui/deploy/build-image.sh. No real Docker.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = "python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7"


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _lines(path: str) -> list:
    return [line.strip() for line in _read(path).splitlines() if line.strip()]


def test_requirements_pin_exactly_the_runtime_dependencies():
    # mcp: the tutor's client for the tools server (docs/aws-assist-companion.md, piece 5).
    assert _lines("aws-assist-ui/requirements.txt") == ["pydantic==2.14.4", "psycopg[binary]==3.3.9", "mcp==1.30.0"]


def test_dev_requirements_include_aws_assist_ui():
    assert "-r aws-assist-ui/requirements.txt" in _lines("requirements-dev.txt")


def test_dockerfile_uses_pinned_base_and_copies_runtime_files():
    text = _read("aws-assist-ui/Dockerfile")
    assert text.startswith(f"FROM {BASE}")
    for line in ("COPY aws-assist-ui/requirements.txt /app/requirements.txt",
                 "RUN pip install --no-cache-dir -r /app/requirements.txt",
                 "COPY aws-assist-ui/*.py /app/", "COPY aws-assist-ui/index.html /app/",
                 "COPY aws-assist-ui/schema.sql /app/", "COPY docs/ /app/corpus/docs/",
                 "COPY README.md /app/corpus/README.md", "COPY aws-assist-ui/README.md /app/corpus/aws-assist-ui/README.md",
                 "COPY aws-assist-ui/notes/ /app/corpus/aws-assist-ui/notes/",
                 "COPY pod-inspector/README.md /app/corpus/pod-inspector/README.md",
                 "COPY pod-inspector/aws.py /app/aws.py", "USER 65534", 'CMD ["python", "-B", "/app/app.py"]'):
        assert line in text, line


def test_dockerignore_allows_only_image_context():
    # !aws-assist-tools/: the tools server's image shares this build context (docs/aws-assist-companion.md, piece 4).
    assert _lines(".dockerignore") == ["*", "!aws-assist-ui/", "!pod-inspector/aws.py", "!pod-inspector/jsonlog.py", "!docs/", "!README.md",
                                       "!pod-inspector/README.md", "!aws-assist-tools/"]


# Like real docker, it writes progress to stdout: the script must send that to stderr.
FAKE_DOCKER = '#!/usr/bin/env bash\nprintf \'%s\\n\' "$*" >> "$DOCKER_LOG"\necho "docker progress for $1"\n'


def _run(tmp_path: Path, env_overrides: dict, unset: tuple = ()):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o755)
    log = tmp_path / "docker.log"
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "DOCKER_LOG": str(log),
           "ECR_REGISTRY": "registry.example.com", "VERSION": "abc123", **env_overrides}
    for name in unset:
        env.pop(name, None)
    proc = subprocess.run(["bash", "aws-assist-ui/deploy/build-image.sh"], cwd=ROOT, env=env, text=True,
                          capture_output=True)
    return proc, log


def test_build_image_script_outputs_only_image_reference(tmp_path):
    proc, log = _run(tmp_path, {})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "registry.example.com/aws-assist-ui:abc123\n"
    assert "docker progress for build" in proc.stderr and "docker progress for push" in proc.stderr
    assert log.read_text().splitlines() == [
        "build -f aws-assist-ui/Dockerfile -t registry.example.com/aws-assist-ui:abc123 .",
        "push registry.example.com/aws-assist-ui:abc123",
    ]


@pytest.mark.parametrize("overrides, unset", [
    ({}, ("ECR_REGISTRY",)), ({"ECR_REGISTRY": ""}, ()), ({}, ("VERSION",)), ({"VERSION": ""}, ()),
])
def test_build_image_script_requires_both_env_vars(tmp_path, overrides, unset):
    proc, log = _run(tmp_path, overrides, unset)
    assert proc.returncode != 0
    assert proc.stdout == ""
    assert not log.exists() or log.read_text() == ""


def test_build_image_script_is_executable():
    assert os.access(ROOT / "aws-assist-ui/deploy/build-image.sh", os.X_OK)
