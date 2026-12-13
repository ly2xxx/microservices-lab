"""AWS assist companion, piece 4: docs/settings.md documents the tools server's settings. Text-level checks only."""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


# Phase 4: the settings rows.

def test_settings_has_tools_rows():
    lines = (ROOT / "docs" / "settings.md").read_text().splitlines()
    for name in ("AWS_ASSIST_URL", "POD_INSPECTOR_URL", "AWS_ASSIST_TOOLS_IMAGE"):
        assert any(line.lstrip().startswith("|") and name in line for line in lines), name
