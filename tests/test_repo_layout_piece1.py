"""Repo layout epic, piece 1 (re-planned, tag 1424d992a196): the pod inspector's and the AWS assist UI's deploy files
and the cost-audit script live with their components, and nothing current names the old paths. Old paths are built
from fragments, so tests/test_repo_paths.py does not read them as references.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def old_path(*parts: str) -> str:
    return "/".join(parts)


K, S = "kubernetes", "scripts"
MOVES = [
    (old_path(K, "pod-inspector.yaml"), "pod-inspector/deploy/pod-inspector.yaml"),
    (old_path(K, "pod-inspector-public.yaml"), "pod-inspector/deploy/public.yaml"),
    (old_path(S, "pod-inspector-up.sh"), "pod-inspector/deploy/up.sh"),
    (old_path(S, "pod-inspector-down.sh"), "pod-inspector/deploy/down.sh"),
    (old_path(K, "aws-assist-ui.yaml"), "aws-assist-ui/deploy/aws-assist-ui.yaml"),
    (old_path(K, "aws-assist-ui-public.yaml"), "aws-assist-ui/deploy/public.yaml"),
    (old_path(S, "aws-assist-ui-up.sh"), "aws-assist-ui/deploy/up.sh"),
    (old_path(S, "aws-assist-ui-down.sh"), "aws-assist-ui/deploy/down.sh"),
    (old_path(S, "aws-cost-audit.ps1"), "tools/aws-cost-audit.ps1"),
]
OLD_PATHS = [old for old, _ in MOVES]
SCRIPTS = ["pod-inspector/deploy/up.sh", "pod-inspector/deploy/down.sh",
           "aws-assist-ui/deploy/up.sh", "aws-assist-ui/deploy/down.sh"]
MANIFESTS = ["pod-inspector/deploy/pod-inspector.yaml", "pod-inspector/deploy/public.yaml",
             "aws-assist-ui/deploy/aws-assist-ui.yaml", "aws-assist-ui/deploy/public.yaml"]
# The manifests each up script applies (the down scripts delete by name and name no file).
UP_MANIFESTS = {
    "pod-inspector/deploy/up.sh": ["pod-inspector/deploy/pod-inspector.yaml", "pod-inspector/deploy/public.yaml"],
    "aws-assist-ui/deploy/up.sh": ["aws-assist-ui/deploy/aws-assist-ui.yaml", "aws-assist-ui/deploy/public.yaml"],
}
CURRENT_REFERENCES = [
    ".github/workflows/deploy.yaml", ".github/workflows/gco-dev.yaml", ".github/workflows/gco-dev-sweep.yaml",
    *SCRIPTS, *MANIFESTS,
    "terraform/iam.tf", "README.md", "docs/settings.md", "pod-inspector/README.md", "aws-assist-ui/README.md",
    "pod-inspector/audit.py",
    "tests/test_pod_inspector_deploy.py", "tests/test_aws_assist_ui_deploy.py", "tests/test_pod_inspector_aws.py",
]


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_move_table_is_applied() -> None:
    for old, new in MOVES:
        assert not (REPO_ROOT / old).exists(), old
        assert (REPO_ROOT / new).exists(), new


def test_scripts_use_new_root_relative_manifest_paths() -> None:
    for script in SCRIPTS:
        text = _read(script)
        for manifest in UP_MANIFESTS.get(script, []):
            assert manifest in text, f"{script} does not name {manifest}"
        for old in OLD_PATHS:
            assert old not in text, f"{script} still names {old}"
        assert not re.search(r"(^|[\s;&|(])cd ", text, re.MULTILINE), f"{script} changes directory"
        assert '$(dirname "$0")' not in text, f"{script} resolves paths from its own directory"


def test_pod_inspector_configmap_excludes_deploy_directory() -> None:
    text = _read("pod-inspector/deploy/up.sh")
    # The script names its list APP_FILES=(...); match it case-insensitively.
    match = re.search(r"files=\(([\s\S]*?)\)", text, re.IGNORECASE)
    assert match, "no ConfigMap file list in pod-inspector/deploy/up.sh"
    tokens = match.group(1).split()
    assert "pod-inspector/*.py" in tokens
    assert "pod-inspector/index.html" in tokens
    assert not any(token.startswith("pod-inspector/deploy/") for token in tokens), tokens


def test_no_old_moved_paths_in_current_references() -> None:
    found = [(relative, old) for relative in CURRENT_REFERENCES for old in OLD_PATHS if old in _read(relative)]
    assert not found, found


def test_cost_audit_paths_updated() -> None:
    new, old = "tools/aws-cost-audit.ps1", old_path(S, "aws-cost-audit.ps1")
    new_join = '"tools" / "aws-cost-audit.ps1"'
    for relative in ("pod-inspector/audit.py", "pod-inspector/README.md", "aws-assist-ui/README.md",
                     "tests/test_pod_inspector_aws.py"):
        assert old not in _read(relative), f"{relative} still names {old}"
    # aws-assist-ui/README.md never named the script, so only the files that did must name the new path.
    for relative in ("pod-inspector/audit.py", "pod-inspector/README.md"):
        assert new in _read(relative), f"{relative} does not name {new}"
    assert new_join in _read("tests/test_pod_inspector_aws.py")
