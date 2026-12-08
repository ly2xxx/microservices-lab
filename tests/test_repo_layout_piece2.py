"""Repo layout epic, piece 2: LiteLLM's and gco dev's deploy files live with their components and the cluster-wide
storage class in platform/. Old paths are built from fragments, so tests/test_repo_paths.py does not read them as
references.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

NEW_PATHS = [
    "litellm/deploy/litellm.yaml",
    "litellm/deploy/litellm-db.yaml",
    "litellm/deploy/litellm-ui.yaml",
    "litellm/deploy/up.sh",
    "litellm/deploy/down.sh",
    "platform/storage-class.yaml",
    "gco-dev/deploy/gco-dev.yaml",
    "gco-dev/deploy/up.sh",
    "gco-dev/deploy/down.sh",
    "gco-dev/deploy/namespace.sh",
    "gco-dev/deploy/db.sh",
    "gco-dev/deploy/smoke.sh",
    "gco-dev/deploy/sweep.sh",
]
OLD_PATHS = [
    "/".join(("kubernetes", "litellm.yaml")),
    "/".join(("kubernetes", "litellm-db.yaml")),
    "/".join(("kubernetes", "litellm-ui.yaml")),
    "/".join(("scripts", "litellm-up.sh")),
    "/".join(("scripts", "litellm-down.sh")),
    "/".join(("kubernetes", "storage-class.yaml")),
    "/".join(("kubernetes", "gco-dev.yaml")),
    "/".join(("scripts", "gco-dev-up.sh")),
    "/".join(("scripts", "gco-dev-down.sh")),
    "/".join(("scripts", "gco-dev-namespace.sh")),
    "/".join(("scripts", "gco-dev-db.sh")),
    "/".join(("scripts", "gco-dev-smoke.sh")),
    "/".join(("scripts", "gco-dev-sweep.sh")),
]
SCRIPTS = [path for path in NEW_PATHS if path.endswith(".sh")]


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_piece2_new_paths_exist() -> None:
    for path in NEW_PATHS:
        assert (REPO_ROOT / path).is_file(), path


def test_piece2_old_paths_are_gone() -> None:
    for path in OLD_PATHS:
        assert not (REPO_ROOT / path).exists(), path


def test_piece2_scripts_avoid_cd_and_dirname() -> None:
    for script in SCRIPTS:
        text = _read(script)
        assert "cd " not in text, f"{script} changes directory"
        assert '$(dirname "$0")' not in text, f"{script} resolves paths from its own directory"


def test_piece2_litellm_up_inputs() -> None:
    text = _read("litellm/deploy/up.sh")
    for manifest in ("litellm/deploy/litellm-ui.yaml", "platform/storage-class.yaml",
                     "litellm/deploy/litellm-db.yaml", "litellm/deploy/litellm.yaml"):
        assert manifest in text, manifest


def test_piece2_gco_up_input() -> None:
    assert "gco-dev/deploy/gco-dev.yaml" in _read("gco-dev/deploy/up.sh")


def test_piece2_gco_db_drop_calls() -> None:
    for script in ("gco-dev/deploy/down.sh", "gco-dev/deploy/sweep.sh"):
        assert "bash gco-dev/deploy/db.sh drop" in _read(script), script


MANIFESTS = [path for path in NEW_PATHS if path.endswith(".yaml")]
WORKFLOWS = [".github/workflows/deploy.yaml", ".github/workflows/gco-dev.yaml", ".github/workflows/gco-dev-sweep.yaml"]


def _old_paths_in(text: str) -> list[str]:
    return [path for path in OLD_PATHS if path in text]


def test_piece2_manifest_headers_use_new_paths() -> None:
    assert "litellm/deploy/up.sh" in _read("litellm/deploy/litellm-ui.yaml")
    assert "gco-dev/deploy/db.sh" in _read("litellm/deploy/litellm-db.yaml")
    storage_class = _read("platform/storage-class.yaml")
    assert "litellm/deploy/up.sh" in storage_class
    # The EBS sweep script moves in piece 3, so only its file name is pinned here.
    assert "sweep-ebs-volumes.sh" in storage_class
    for manifest in MANIFESTS:
        assert not _old_paths_in(_read(manifest)), manifest


def test_piece2_workflows_use_new_paths() -> None:
    for workflow in WORKFLOWS:
        assert not _old_paths_in(_read(workflow)), workflow
    deploy = _read(".github/workflows/deploy.yaml")
    assert "litellm/deploy/up.sh" in deploy and "litellm/deploy/down.sh" in deploy
    gco_dev = _read(".github/workflows/gco-dev.yaml")
    assert "gco-dev/deploy/up.sh" in gco_dev and "gco-dev/deploy/down.sh" in gco_dev
    assert "bash ./gco-dev/deploy/sweep.sh" in _read(".github/workflows/gco-dev-sweep.yaml")


def test_piece2_readme_and_settings_doc_have_no_old_paths() -> None:
    for doc in ("README.md", "docs/settings.md"):
        assert not _old_paths_in(_read(doc)), doc
    assert "litellm/deploy/up.sh" in _read("README.md")


def test_piece2_gitleaks_comment_uses_new_paths() -> None:
    text = _read(".gitleaksignore")
    assert "litellm/deploy/up.sh" in text and "gco-dev/deploy/db.sh" in text
    assert not _old_paths_in(text)


def test_piece2_no_old_path_literals_in_tests() -> None:
    found = [(test.name, old) for test in sorted((REPO_ROOT / "tests").glob("*.py"))
             for old in _old_paths_in(test.read_text(encoding="utf-8"))]
    assert not found, found
