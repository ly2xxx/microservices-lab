"""Repo layout epic, piece 3: the old shared folders are gone, and no workflow step running from terraform/ still
calls a script through them. Old names are built from fragments, so tests/test_repo_paths.py does not read them.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD_DIRS = ("".join(("kuber", "netes")), "".join(("scr", "ipts")))
OLD_RELATIVE_SCRIPTS = "/".join(("..", "scr" + "ipts", ""))


def test_old_layout_directories_are_gone() -> None:
    assert [name for name in OLD_DIRS if (ROOT / name).exists()] == []


def test_no_workflow_names_the_relative_old_scripts_directory() -> None:
    found = [path.name for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
             if OLD_RELATIVE_SCRIPTS in path.read_text(encoding="utf-8")]
    assert found == []


def test_moved_scripts_run_from_the_repository_root() -> None:
    # The plan's Verify grep for this was an invalid regex; this is the check it meant.
    pattern = re.compile(r'(^|[\s;&|(])cd(\s|$)|\$\(dirname')
    offenders = [str(path.relative_to(ROOT)) for folder in ("flixtube/deploy", "platform")
                 for path in sorted((ROOT / folder).glob("*.sh")) if pattern.search(path.read_text(encoding="utf-8"))]
    assert offenders == []
