"""Assertions on the deploy job of .github/workflows/deploy.yaml.

These read the workflow as text: they prove that both unit-test suites run in
the deploy job, before any build/push/deploy step, and that neither the test
steps nor the deployment steps are allowed to fail silently.
"""

from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy.yaml"

DEPLOYMENT_SCRIPTS = (
    "scripts/build-images.sh",
    "scripts/push-images.sh",
    "scripts/deploy.sh",
)


def workflow_text():
    return WORKFLOW.read_text(encoding="utf-8")


def steps(text):
    """Map each step name to its YAML text (the name line plus its body)."""
    result = {}
    matches = list(re.finditer(r"^      - name: (.+)$", text, re.M))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result[match.group(1)] = text[match.start():end]
    return result


def test_deploy_job_runs_video_streaming_tests():
    block = steps(workflow_text())["Test video-streaming"]
    assert "working-directory: video-streaming" in block
    assert re.search(r"^\s+run: npm test$", block, re.M)


def test_deploy_job_runs_s3_storage_tests():
    block = steps(workflow_text())["Test s3-storage"]
    assert "working-directory: s3-storage" in block
    assert re.search(r"^\s+run: npm test$", block, re.M)


def test_test_steps_run_before_existing_deployment_steps():
    text = workflow_text()
    video_position = text.index("name: Test video-streaming")
    storage_position = text.index("name: Test s3-storage")
    deployment_position = min(text.index(script) for script in DEPLOYMENT_SCRIPTS)

    assert video_position < storage_position
    assert storage_position < deployment_position


def test_test_steps_are_fail_fast():
    all_steps = steps(workflow_text())
    for name in ("Test video-streaming", "Test s3-storage"):
        assert "continue-on-error" not in all_steps[name]


def test_deployment_steps_are_not_always_run():
    deployment_steps = [
        block
        for block in steps(workflow_text()).values()
        if any(script in block for script in DEPLOYMENT_SCRIPTS)
    ]

    assert deployment_steps
    for block in deployment_steps:
        assert "if: always()" not in block
