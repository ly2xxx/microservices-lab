"""AWS assist companion, piece 4: the tools server's four settings are documented in its README and docs/settings.md.
Text-level checks only."""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAMES = ("AWS_ASSIST_URL", "ASSIST_UI_TOKEN", "POD_INSPECTOR_URL", "INSPECTOR_TOKEN")


# Phase 4: the settings rows.

def test_readme_settings_table_still_names_four_variables():
    text = (ROOT / "aws-assist-tools" / "README.md").read_text()
    assert "## Settings" in text
    settings = text.split("## Settings", 1)[1].split("## ", 1)[0]
    for name in NAMES:
        assert f"`{name}`" in settings, name


def test_settings_doc_has_a_row_per_variable():
    lines = (ROOT / "docs" / "settings.md").read_text().splitlines()
    for name in NAMES:
        rows = [line for line in lines if line.startswith(f"| `{name}` |")]
        assert len(rows) == 1, (name, rows)
