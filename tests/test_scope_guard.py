"""Scope-guard tests for Phase 3.

These tests verify that the feature branch only changes the allowed files
(listed in ALLOWED_CHANGED_PATHS), appends exactly the three .gitignore lines,
touches no existing tracked file except .gitignore, and contains no browser
install commands or browser-based Playwright projects.

The tests compare HEAD against the approved plan tag, so they remain valid
after later commits.
"""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TAG = "sdlc/002-playwright-e2e-piece-1-harness-and/approved"

ALLOWED_CHANGED_PATHS = {
    ".gitignore",
    "e2e/package.json",
    "e2e/package-lock.json",
    "e2e/playwright.config.js",
    "e2e/tests/deployment.spec.js",
    "scripts/wait-for-endpoint.sh",
    "tests/test_e2e_harness.py",
    "tests/test_wait_for_endpoint.py",
    "tests/test_scope_guard.py",
    "sdlc/features/002-playwright-e2e-piece-1-harness-and/build-log.md",
}


def git(*args: str) -> str:
    """Run git and return stdout."""
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.stdout


def changed_paths() -> set[str]:
    """Return every path that differs from the approved tag or is untracked."""
    paths = set()

    # Diff against the approved tag
    for line in git("diff", "--name-only", TAG, "--").splitlines():
        line = line.strip()
        if not line:
            continue
        # Handle rename lines: "old -> new"
        if " -> " in line:
            old, new = line.split(" -> ", 1)
            paths.add(old.strip())
            paths.add(new.strip())
        else:
            paths.add(line)

    # Untracked files
    for line in git("status", "--porcelain", "--untracked-files=all").splitlines():
        line = line.strip()
        if not line:
            continue
        # "?? path" -> extract path
        if line.startswith("?? "):
            paths.add(line[3:].strip())

    # Filter out generated noise
    filtered = set()
    for p in paths:
        if p.startswith(".pytest_cache/"):
            continue
        if "/__pycache__/" in p:
            continue
        if p.startswith("__pycache__/"):
            continue
        if p.endswith(".pyc"):
            continue
        filtered.add(p)

    return filtered


def exists_in_tag(path: str) -> bool:
    """Return True if the path exists at the approved tag."""
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{TAG}:{path}"],
        cwd=REPO_ROOT,
        capture_output=True,
        timeout=10,
    )
    return result.returncode == 0


def test_gitignore_adds_exactly_three_lines():
    """.gitignore must start with the approved version and append exactly 3 lines."""
    current = (REPO_ROOT / ".gitignore").read_text()
    base = git("show", f"{TAG}:.gitignore")
    # Normalize both to end with a newline
    if not base.endswith("\n"):
        base += "\n"
    if not current.endswith("\n"):
        current += "\n"

    assert current.startswith(base), (
        f".gitignore was modified before the append point. "
        f"Approved version ends with {base[-30:]!r}, current starts with {current[len(base) - 30:len(base) + 30]!r}"
    )

    appended = current[len(base):]
    expected = "e2e/node_modules/\ne2e/test-results/\ne2e/playwright-report/\n"
    assert appended == expected, (
        f"Appended .gitignore content mismatch.\n"
        f"Expected: {expected!r}\n"
        f"Got:      {appended!r}"
    )


def test_change_set_contains_only_allowed_new_files_and_gitignore():
    """Every changed path must be in ALLOWED_CHANGED_PATHS."""
    changes = changed_paths()
    extra = changes - ALLOWED_CHANGED_PATHS
    assert not extra, f"Disallowed changes: {sorted(extra)}"
    missing = ALLOWED_CHANGED_PATHS - changes
    # Some allowed files (like build-log.md or scope guard test) might not
    # appear in diffs if they are only in this phase. That's fine.


def test_no_existing_file_is_modified_except_gitignore():
    """Every changed path except .gitignore must not exist at the approved tag."""
    for path in changed_paths():
        if path == ".gitignore":
            continue
        assert not exists_in_tag(path), (
            f"Path {path!r} was modified but it already existed at the approved tag. "
            f"Only .gitignore may be edited."
        )


def test_no_playwright_install_or_browser_project():
    """No browser install commands or browserName/project key in harness files."""
    package_json = (REPO_ROOT / "e2e" / "package.json").read_text()
    config_js = (REPO_ROOT / "e2e" / "playwright.config.js").read_text()
    spec_js = (REPO_ROOT / "e2e" / "tests" / "deployment.spec.js").read_text()

    assert "playwright install" not in package_json, "package.json must not contain 'playwright install'"
    assert "playwright install" not in config_js, "playwright.config.js must not contain 'playwright install'"
    assert "playwright install" not in spec_js, "deployment.spec.js must not contain 'playwright install'"

    assert "browserName" not in config_js, "config must not set browserName"
    assert "browserName" not in spec_js, "spec must not reference browserName"

    # Config must not have a top-level `projects` key
    assert '"projects"' not in config_js and "projects:" not in config_js, (
        "playwright.config.js must not define projects"
    )
