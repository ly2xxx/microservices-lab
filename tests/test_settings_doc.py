"""docs/settings.md lists every secret, variable and setting the lab reads (dev console epic, piece 2).

The scanners read the workflows, Terraform, the service manifest and the gco dev up script, so a new setting
fails this test until it is documented. Offline: local files only.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "docs/settings.md"
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
TERRAFORM = sorted((ROOT / "terraform").glob("*.tf"))
DEPLOY_YAML = ROOT / "flixtube" / "deploy" / "flixtube.yaml"
GCO_UP = ROOT / "gco-dev" / "deploy" / "up.sh"
README = ROOT / "README.md"
LITELLM_DOC = ROOT / "docs" / "litellm-console.md"
SECTIONS = ["GitHub secrets", "GitHub variables", "Terraform variables", "Service environment", "gco dev instance settings"]
HEADER = ["Name", "Required", "Default", "Used by", "What it does"]
ALLOWED_USERS = {"infrastructure", "deploy", "video-streaming", "s3-storage", "db", "litellm", "gco-dev", "sdlc",
                 "pod-inspector", "aws-assist-ui", "aws-assist-tools"}
SEPARATOR = re.compile(r":?-+:?")  # the tables use "| :-- |"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section_text(text: str, heading: str) -> str:
    lines = text.splitlines()
    start = lines.index(f"## {heading}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def _table_lines(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            assert len(cells) == 5, line
            rows.append(cells)
        elif rows:
            break
    return rows


def _table_rows(text: str, section: str) -> list[list[str]]:
    rows = _table_lines(_section_text(text, section))
    return [r for r in rows[1:] if not all(SEPARATOR.fullmatch(c) for c in r)]


def _documented_names(text: str) -> set[str]:
    names = set()
    for section in SECTIONS:
        for row in _table_rows(text, section):
            match = re.search(r"`([A-Za-z_][A-Za-z0-9_]*)`", row[0])
            assert match, row
            names.add(match.group(1))
    return names


def _workflow_names_from_text(text: str) -> set[str]:
    return set(re.findall(r"\b(?:secrets|vars)\.([A-Za-z_][A-Za-z0-9_]*)", text))


def _terraform_names_from_text(text: str) -> set[str]:
    return set(re.findall(r'^\s*variable\s+"([^"]+)"', text, re.MULTILINE))


def _env_names_from_text(text: str) -> set[str]:
    names, env_indent = set(), None
    for line in text.splitlines():
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if env_indent is not None:
            if stripped and indent <= env_indent:
                env_indent = None
            else:
                match = re.match(r"^\s*-\s+name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$", line)
                if match:
                    names.add(match.group(1))
                continue
        if stripped == "env:":
            env_indent = indent
    return names


def _secrets_toml_keys_from_text(text: str) -> set[str]:
    return set(re.findall(r'([A-Z][A-Z0-9_]*) = \\"', text))


def _assert_names_documented(names: set[str], documented: set[str]) -> None:
    missing = sorted(names - documented)
    assert not missing, f"missing settings from docs/settings.md: {missing}"


def test_settings_doc_has_required_sections_and_tables():
    text = _read(SETTINGS)
    positions = [text.index(f"\n## {s}\n") for s in SECTIONS]
    assert positions == sorted(positions)
    for section in SECTIONS:
        lines = _table_lines(_section_text(text, section))
        assert lines[0] == HEADER, section
        rows = _table_rows(text, section)
        assert rows, section
        for row in rows:
            assert re.fullmatch(r"`[A-Za-z_][A-Za-z0-9_]*`", row[0]), row


def test_intro_explains_where_to_set_and_secrets_are_write_only():
    intro = _read(SETTINGS).split("## GitHub secrets", 1)[0].lower()
    for part in ("repository secrets", "repository variables", "github environments", "terraform.tfvars", "write-only"):
        assert part in intro, part


def test_deploy_profile_and_variable_or_secret_rows():
    text = _read(SETTINGS)
    assert "DEPLOY_PROFILE" in _documented_names(text)
    rows = {re.search(r"`(\w+)`", r[0]).group(1): r for r in _table_rows(text, "GitHub variables")}
    for name in ("AWS_REGION", "EKS_CLUSTER_NAME", "S3_AWS_REGION", "S3_BUCKET", "S3_KEY_PREFIX"):
        assert "may be a variable or a secret" in rows[name][4].lower(), name


def test_workflow_names_are_documented():
    names = set().union(*(_workflow_names_from_text(_read(p)) for p in WORKFLOWS))
    assert {"AWS_ACCESS_KEY_ID", "DEPLOY_PROFILE", "LITELLM_UI_ALLOWED_CIDRS"} <= names
    _assert_names_documented(names, _documented_names(_read(SETTINGS)))


def test_terraform_names_are_documented():
    names = set().union(*(_terraform_names_from_text(_read(p)) for p in TERRAFORM))
    assert "node_max_count" in names
    _assert_names_documented(names, _documented_names(_read(SETTINGS)))


def test_kubernetes_env_names_are_documented():
    names = _env_names_from_text(_read(DEPLOY_YAML))
    assert {"PORT", "DBHOST", "S3_BUCKET"} <= names
    _assert_names_documented(names, _documented_names(_read(SETTINGS)))


def test_gco_dev_secrets_toml_keys_are_documented():
    names = _secrets_toml_keys_from_text(_read(GCO_UP))
    assert {"ADMIN_TOKEN", "GCO_CHECKPOINT_DB_URL", "LEAGUE_UPLOAD_CODE"} <= names
    _assert_names_documented(names, _documented_names(_read(SETTINGS)))


def test_table_rows_have_allowed_required_and_used_by():
    text = _read(SETTINGS)
    for section in SECTIONS:
        for row in _table_rows(text, section):
            assert row[1] in ("yes", "no") or re.fullmatch(r"for \S.*", row[1]), row
            users = [u.strip() for u in row[3].split(",")]
            assert users and all(u in ALLOWED_USERS for u in users), row


def test_readme_prerequisites_links_to_settings():
    section = _section_text(_read(README), "Prerequisites")
    assert re.search(r"\[[^\]]+\]\(docs/settings\.md\)", section)


def test_litellm_console_links_to_settings():
    # docs/litellm-console.md sits next to docs/settings.md, so the working relative link is settings.md.
    assert re.search(r"\[[^\]]+\]\((?:docs/)?settings\.md\)", _read(LITELLM_DOC))
    assert (LITELLM_DOC.parent / "settings.md").exists()


def test_scanners_ignore_text_without_matching_settings():
    assert _workflow_names_from_text("no settings") == set()
    assert _terraform_names_from_text("no variables") == set()
    assert _env_names_from_text("containers:\n  - name: app\n") == set()
    assert _secrets_toml_keys_from_text("no keys") == set()


def test_env_scanner_reads_only_env_blocks():
    text = "containers:\n  - name: app\n    env:\n      - name: ONE\n        value: x\n    ports:\n      - name: http\n"
    assert _env_names_from_text(text) == {"ONE"}


def test_missing_documented_name_is_rejected():
    with pytest.raises(AssertionError, match="MISSING_NAME"):
        _assert_names_documented({"MISSING_NAME"}, set())


def test_aws_assist_ui_settings_are_documented():
    rows = {row[0].strip("`"): row for row in _table_rows(_read(SETTINGS), "Service environment")}
    for name in ("ASSIST_UI_TOKEN", "REGIONS", "AWS_ASSIST_UI_IMAGE", "DATABASE_URL"):
        assert name in rows and "aws-assist-ui" in rows[name][3], name
    assert "503" in rows["DATABASE_URL"][4] and "database_url" in rows["DATABASE_URL"][4]
