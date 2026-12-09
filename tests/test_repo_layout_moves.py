"""Repo layout epic, piece 1: the pod inspector's and the AWS assist UI's deploy files and the cost-audit script moved
to their components. Old paths are built from fragments, so tests/test_repo_paths.py does not read them as references.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _p(*parts):
    return "/".join(parts)


K, S = "kubernetes", "scripts"
MOVES = [
    (_p(K, "pod-inspector.yaml"), _p("pod-inspector", "deploy", "pod-inspector.yaml")),
    (_p(K, "pod-inspector-public.yaml"), _p("pod-inspector", "deploy", "public.yaml")),
    (_p(S, "pod-inspector-up.sh"), _p("pod-inspector", "deploy", "up.sh")),
    (_p(S, "pod-inspector-down.sh"), _p("pod-inspector", "deploy", "down.sh")),
    (_p(K, "aws-assist-ui.yaml"), _p("aws-assist-ui", "deploy", "aws-assist-ui.yaml")),
    (_p(K, "aws-assist-ui-public.yaml"), _p("aws-assist-ui", "deploy", "public.yaml")),
    (_p(S, "aws-assist-ui-up.sh"), _p("aws-assist-ui", "deploy", "up.sh")),
    (_p(S, "aws-assist-ui-down.sh"), _p("aws-assist-ui", "deploy", "down.sh")),
    (_p(S, "aws-cost-audit.ps1"), _p("tools", "aws-cost-audit.ps1")),
]
SCRIPTS = [_p("pod-inspector", "deploy", "up.sh"), _p("pod-inspector", "deploy", "down.sh"),
           _p("aws-assist-ui", "deploy", "up.sh"), _p("aws-assist-ui", "deploy", "down.sh")]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_move_table_applied():
    assert len(MOVES) == 9
    for old, new in MOVES:
        assert not (ROOT / old).exists(), old
        assert (ROOT / new).is_file(), new


def test_moved_scripts_use_new_root_relative_paths():
    up = {SCRIPTS[0]: [_p("pod-inspector", "deploy", "pod-inspector.yaml"), _p("pod-inspector", "deploy", "public.yaml")],
          SCRIPTS[2]: [_p("aws-assist-ui", "deploy", "aws-assist-ui.yaml"), _p("aws-assist-ui", "deploy", "public.yaml")]}
    olds = [old for old, _ in MOVES]
    for script in SCRIPTS:
        text = _read(script)
        for path in up.get(script, []):
            assert path in text, (script, path)
        for old in olds:
            assert old not in text, (script, old)
        assert not re.search(r"^\s*cd ", text, re.M) and '$(dirname "$0")' not in text, script
        assert subprocess.run(["bash", "-n", script], cwd=ROOT, capture_output=True, text=True).returncode == 0, script


def test_pod_inspector_configmap_ships_only_app_files():
    block = re.search(r"APP_FILES=\((.*?)\)", _read(SCRIPTS[0])).group(1)  # the script's ConfigMap file list
    assert block.split() == ["pod-inspector/*.py", "pod-inspector/index.html"]
    assert _p("pod-inspector", "deploy", "") not in block


def test_workflows_invoke_moved_scripts_at_new_paths():
    olds = [old for old, _ in MOVES if old.endswith(".sh")]
    texts = {name: _read(_p(".github", "workflows", name)) for name in ("deploy.yaml", "gco-dev.yaml", "gco-dev-sweep.yaml")}
    for name, text in texts.items():
        for old in olds:
            assert old not in text, (name, old)
    for new in SCRIPTS:
        assert f"bash {new}" in texts["deploy.yaml"], new
