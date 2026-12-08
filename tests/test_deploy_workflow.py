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
    "flixtube/deploy/build-images.sh",
    "flixtube/deploy/push-images.sh",
    "flixtube/deploy/up.sh",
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


def test_deploy_job_runs_playwright_e2e_checks_after_seed():
    text = workflow_text()
    all_steps = steps(text)

    for name in (
        "Resolve LoadBalancer endpoint",
        "Install end-to-end dependencies",
        "Run end-to-end deployment checks",
        "Upload Playwright report",
    ):
        assert name in all_steps

    resolve_block = all_steps["Resolve LoadBalancer endpoint"]
    assert "SERVICE: video-streaming" in resolve_block
    assert 'TIMEOUT_SECONDS: "600"' in resolve_block
    assert (
        'run: echo "BASE_URL=$(bash ./platform/wait-for-endpoint.sh)" >> "$GITHUB_ENV"'
        in resolve_block
    )

    install_block = all_steps["Install end-to-end dependencies"]
    assert "working-directory: e2e" in install_block
    assert re.search(r"^\s+run: npm ci$", install_block, re.M)

    check_block = all_steps["Run end-to-end deployment checks"]
    assert "working-directory: e2e" in check_block
    # The step runs Playwright inside a `run: |` block that keeps its exit status (bc2eb8d).
    assert re.search(r"^\s+run: (\|\n(?:\s+.*\n)*?\s+)?npx playwright test$", check_block, re.M)
    assert 'exit "$status"' in check_block
    assert "BASE_URL: ${{ env.BASE_URL }}" in check_block
    assert "VIDEO_ID: 5d9e690ad76fe06a3d7ae416" in check_block
    assert "continue-on-error" not in check_block
    assert "if: always()" not in check_block

    upload_block = all_steps["Upload Playwright report"]
    assert "if: failure()" in upload_block
    assert "uses: actions/upload-artifact@v4" in upload_block
    assert "name: playwright-report" in upload_block
    assert "e2e/playwright-report" in upload_block
    assert "e2e/test-results" in upload_block
    assert "retention-days: 7" in upload_block

    seed_position = text.index("flixtube/deploy/seed-db.sh")
    resolve_position = text.index("name: Resolve LoadBalancer endpoint")
    install_position = text.index("name: Install end-to-end dependencies")
    check_position = text.index("name: Run end-to-end deployment checks")
    upload_position = text.index("name: Upload Playwright report")
    assert (
        seed_position
        < resolve_position
        < install_position
        < check_position
        < upload_position
    )