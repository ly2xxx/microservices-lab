"""AWS assist tutor, piece 3: the deployment gives the tutor its settings, LiteLLM admits the aws-assist namespace,
the image carries the corpus at /app/corpus, and docs/settings.md lists the new names. Reads the working tree only.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TUTOR_ENV = ("LITELLM_URL", "LITELLM_API_KEY", "TUTOR_MODEL", "TUTOR_DAILY_LIMIT")


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _document(text: str, kind: str, name: str) -> str:
    return next(d for d in text.split("\n---\n") if f"kind: {kind}\n" in d and f"\n  name: {name}\n" in d)


def test_deployment_sets_tutor_env():
    env = _document(_read("aws-assist-ui/deploy/aws-assist-ui.yaml"), "Deployment", "aws-assist-ui")
    env = env[env.index("env:"):env.index("readinessProbe:")]
    assert re.search(r'- name: LITELLM_URL\n\s+value: "http://litellm\.llm\.svc\.cluster\.local:4000"\n', env)
    assert re.search(r"- name: LITELLM_API_KEY\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: aws-assist-ui\n\s+key: token\n", env)
    assert re.search(r'- name: TUTOR_MODEL\n\s+value: "summary"\n', env)
    assert re.search(r'- name: TUTOR_DAILY_LIMIT\n\s+value: "50"\n', env)


def test_settings_doc_has_tutor_rows():
    rows = [line for line in _read("docs/settings.md").splitlines() if line.startswith("| `")]
    mine = [r for r in rows if r.split("|")[4].strip() == "aws-assist-ui"]  # gco dev has its own LITELLM_API_KEY row
    for name in TUTOR_ENV:
        assert len([r for r in mine if r.startswith(f"| `{name}` |")]) == 1, name
    assert "key `token`" in next(r for r in mine if r.startswith("| `LITELLM_API_KEY` |"))


def test_litellm_policy_admits_aws_assist():
    policy = _document(_read("litellm/deploy/litellm.yaml"), "NetworkPolicy", "litellm")
    assert "kubernetes.io/metadata.name: aws-assist" in policy
    assert "app.kubernetes.io/part-of: gco-dev" in policy  # the gco dev instances keep their access
    assert "part-of: gco-dev" not in _read("aws-assist-ui/deploy/aws-assist-ui.yaml")  # the sweep deletes those


def test_image_context_includes_corpus_paths():
    dockerfile = _read("aws-assist-ui/Dockerfile")
    for line in ("COPY docs/ /app/corpus/docs/", "COPY README.md /app/corpus/README.md",
                 "COPY aws-assist-ui/README.md /app/corpus/aws-assist-ui/README.md",
                 "COPY aws-assist-ui/notes/ /app/corpus/aws-assist-ui/notes/",
                 "COPY pod-inspector/README.md /app/corpus/pod-inspector/README.md"):
        assert line in dockerfile, line
    assert dockerfile.index("/app/corpus/") < dockerfile.index("USER 65534")
    ignore = [line.strip() for line in _read(".dockerignore").splitlines()]
    for line in ("!docs/", "!README.md", "!pod-inspector/README.md"):
        assert line in ignore, line
