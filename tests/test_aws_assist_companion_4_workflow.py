"""AWS assist companion, piece 4: the tools server's build, deploy and destroy steps in the deploy workflow. Located by
step name as text: PyYAML is not installed by the pipeline (tests/test_aws_assist_ui_deploy.py records the same)."""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yaml"


def _job_block(text: str, job: str) -> str:
    lines = text.splitlines(keepends=True)
    start = lines.index(f"  {job}:\n")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^  [A-Za-z0-9_-]+:\s*$", lines[i])), len(lines))
    return "".join(lines[start:end])


def _step_names(block: str) -> list[str]:
    return re.findall(r"^      - name: (.+)$", block, re.MULTILINE)


def _step_block(block: str, name: str) -> str:
    start = block.index(f"      - name: {name}\n")
    following = block.find("      - name: ", start + 1)
    return block[start:following if following != -1 else len(block)]


# Phase 3: workflow build, deploy and destroy steps.

def test_tools_build_step_follows_ui_build_and_writes_env():
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "deploy")
    names = _step_names(block)
    name = "Build and push AWS assist tools image"
    assert names.index(name) == names.index("Build and push AWS assist UI image") + 1
    step = _step_block(block, name)
    for part in ("aws-assist-tools/deploy/build-image.sh", "AWS_ASSIST_TOOLS_IMAGE", "$GITHUB_ENV"):
        assert part in step, part
    assert "secrets." not in step
    assert "vars." not in step


def test_tools_deploy_step_follows_ui_deploy():
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "deploy")
    names = _step_names(block)
    name = "Deploy AWS assist tools"
    assert names.index(name) == names.index("Deploy AWS assist UI") + 1
    assert "aws-assist-tools/deploy/up.sh" in _step_block(block, name)


def test_tools_destroy_step_directly_follows_ui_delete():
    block = _job_block(WORKFLOW.read_text(encoding="utf-8"), "destroy")
    names = _step_names(block)
    after = names.index("Delete AWS assist UI (releases its load balancer)") + 1
    assert names[after] == "Delete AWS assist tools"
    assert "aws-assist-tools/deploy/down.sh" in _step_block(block, "Delete AWS assist tools")


def test_existing_step_names_and_image_source_unchanged():
    text = WORKFLOW.read_text(encoding="utf-8")
    for name in ("Build and push AWS assist UI image", "Deploy AWS assist UI",
                 "Delete AWS assist UI (releases its load balancer)"):
        assert name in text, name
    assert "secrets.AWS_ASSIST_TOOLS_IMAGE" not in text
    assert "vars.AWS_ASSIST_TOOLS_IMAGE" not in text
