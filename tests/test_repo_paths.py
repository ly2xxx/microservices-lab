"""Every path a workflow, script, manifest, README or test names under a component, kubernetes/ or scripts/ exists
(repo layout epic, piece 1). A moved file whose old path is still named anywhere fails here, not in a deploy.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT_ROOTS = (
    "kubernetes",
    "scripts",
    "pod-inspector",
    "aws-assist-ui",
    "litellm",
    "gco-dev",
    "flixtube",
    "platform",
    "tools",
)
PATH_SUFFIXES = (".sh", ".yaml", ".yml", ".ps1", ".py", ".html")
SCANNED_SUFFIXES = {".sh", ".yaml", ".py", ".ps1"}
_ROOT_GROUP = "|".join(re.escape(root) for root in COMPONENT_ROOTS)
_DIRECT_PATH_RE = re.compile(
    rf"(?<![\w./-])(?:\./)?((?:{_ROOT_GROUP})/[A-Za-z0-9_./-]+\.(?:sh|yaml|yml|ps1|py|html))(?![A-Za-z0-9_-])"
)
_JOIN_RE = re.compile(rf'"({_ROOT_GROUP})"((?:\s*/\s*"[^"]+")+)')
_QUOTED_RE = re.compile(r'"([^"]+)"')

def _scanned_files(repo_root: Path) -> list[Path]:
    candidates: list[Path] = []
    candidates.extend(repo_root.glob(".github/workflows/*.y*ml"))
    candidates.extend([repo_root / "README.md", repo_root / "docs/settings.md"])
    candidates.extend(repo_root.glob("*/README.md"))
    candidates.extend(repo_root.glob("tests/*.py"))
    candidates.extend(repo_root.glob("terraform/*.tf"))
    for root in COMPONENT_ROOTS:
        root_path = repo_root / root
        if root_path.is_dir():
            candidates.extend(
                path for path in root_path.rglob("*")
                if path.is_file() and path.suffix in SCANNED_SUFFIXES
            )
    return sorted({path for path in candidates if path.is_file()})

def _direct_paths(text: str) -> set[str]:
    return {match.group(1) for match in _DIRECT_PATH_RE.finditer(text)}

def _join_paths(text: str) -> set[str]:
    paths: set[str] = set()
    for match in _JOIN_RE.finditer(text):
        root = match.group(1)
        parts = _QUOTED_RE.findall(match.group(2))
        candidate = "/".join([root, *parts])
        if candidate.endswith(PATH_SUFFIXES):
            paths.add(candidate)
    return paths

def _candidate_paths(text: str, *, include_joins: bool) -> set[str]:
    paths = _direct_paths(text)
    if include_joins:
        paths |= _join_paths(text)
    return paths

def find_missing_paths(repo_root: Path) -> list[tuple[str, str]]:
    missing: set[tuple[str, str]] = set()
    for file in _scanned_files(repo_root):
        rel = file.relative_to(repo_root).as_posix()
        text = file.read_text(encoding="utf-8", errors="replace")
        include_joins = rel.startswith("tests/") and rel.endswith(".py")
        for candidate in _candidate_paths(text, include_joins=include_joins):
            if not (repo_root / candidate).exists():
                missing.add((candidate, rel))
    return sorted(missing)

def missing_paths_message(missing: list[tuple[str, str]]) -> str:
    if not missing:
        return ""
    return "Missing repository paths:\n" + "\n".join(
        f"  {path} (named by {file})" for path, file in missing
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- the repository

def test_repository_has_no_missing_paths():
    missing = find_missing_paths(REPO_ROOT)
    assert missing == [], missing_paths_message(missing)


# ---------------------------------------------------------------- the guard itself (fixture paths are built, not written)

def _p(*parts: str) -> str:
    return "/".join(parts)


def test_guard_reports_every_missing_path_with_its_file(tmp_path):
    first, second = _p("scripts", "gone-up.sh"), _p("litellm", "deploy", "gone.yaml")
    _write(tmp_path / "README.md", f"Run bash ./{first}, then apply {second}.\n")
    missing = find_missing_paths(tmp_path)
    assert missing == sorted([(first, "README.md"), (second, "README.md")])
    message = missing_paths_message(missing)
    assert first in message and second in message and "named by README.md" in message


def test_guard_passes_when_no_candidates(tmp_path):
    _write(tmp_path / "README.md", "Nothing to see here: see docs/other.md and https://example.com/a.yaml.\n")
    assert find_missing_paths(tmp_path) == []


def test_guard_missing_scan_root_is_not_a_failure(tmp_path):
    assert find_missing_paths(tmp_path) == []


def test_guard_reads_literal_joins_in_test_files(tmp_path):
    name = "missing-" + "module.py"
    join = '"' + "pod-inspector" + '" / "' + name + '"'
    _write(tmp_path / _p("tests", "test_sample.py"), f"PATH = ROOT / {join}\n")
    assert find_missing_paths(tmp_path) == [(_p("pod-inspector", name), "tests/test_sample.py")]


def test_guard_checks_existing_paths(tmp_path):
    present = _p("kubernetes", "present.yaml")
    _write(tmp_path / present, "kind: Namespace\n")
    _write(tmp_path / "README.md", f"Apply {present}.\n")
    assert find_missing_paths(tmp_path) == []


def test_guard_ignores_paths_outside_the_roots(tmp_path):
    _write(tmp_path / "README.md", "See " + _p("video-streaming", "src", "nowhere.js") + " and " + _p("e2e", "x.yaml") + ".\n")
    assert find_missing_paths(tmp_path) == []


def test_guard_scans_scripts_inside_component_folders(tmp_path):
    target = _p("platform", "gone.yaml")
    _write(tmp_path / _p("gco-dev", "deploy", "up.sh"), f"kubectl apply -f {target}\n")
    assert find_missing_paths(tmp_path) == [(target, _p("gco-dev", "deploy", "up.sh"))]


# ---------------------------------------------------------------- the plan's checks (034)

def test_current_repository_has_no_missing_paths():
    assert missing_paths_message(find_missing_paths(REPO_ROOT)) == ""


def test_missing_path_is_reported_with_the_file_that_names_it(tmp_path):
    gone = _p("kubernetes", "gone.yaml")
    _write(tmp_path / "README.md", f"Apply {gone}.\n")
    message = missing_paths_message(find_missing_paths(tmp_path))
    assert gone in message and "README.md" in message


def test_single_failure_lists_every_missing_path_and_file(tmp_path):
    paths = [_p("scripts", "a.sh"), _p("tools", "b.ps1"), _p("platform", "c.yml")]
    _write(tmp_path / "README.md", f"{paths[0]} and {paths[1]}\n")
    _write(tmp_path / _p("docs", "settings.md"), f"{paths[2]}\n")
    message = missing_paths_message(find_missing_paths(tmp_path))
    assert all(p in message for p in paths) and "README.md" in message and _p("docs", "settings.md") in message


def test_no_matching_references_passes(tmp_path):
    _write(tmp_path / "README.md", "Plain prose only.\n")
    assert missing_paths_message(find_missing_paths(tmp_path)) == ""


def test_absent_component_directories_are_ignored(tmp_path):
    _write(tmp_path / "README.md", "\n")
    assert missing_paths_message(find_missing_paths(tmp_path)) == ""


def test_scans_all_approved_locations(tmp_path):
    sources = {_p(".github", "workflows", "deploy.yaml"): "flixtube", "README.md": "gco-dev", _p("docs", "settings.md"): "litellm",
               _p("pod-inspector", "README.md"): "aws-assist-ui", _p("tests", "test_sample.py"): "pod-inspector",
               _p("terraform", "iam.tf"): "tools", _p("litellm", "script.sh"): "platform"}
    expected = []
    for source, prefix in sources.items():
        target = _p(prefix, "missing-" + source.replace("/", "-").replace(".", "-") + ".sh")
        _write(tmp_path / source, f"run {target}\n")
        expected.append((target, source))
    assert sorted(find_missing_paths(tmp_path)) == sorted(expected)


def test_quoted_dir_file_join_is_checked(tmp_path):
    join = 'ROOT / "' + "scripts" + '" / "' + "joined-gone.sh" + '"'
    _write(tmp_path / _p("tests", "test_join.py"), join + "\n")
    assert find_missing_paths(tmp_path) == [(_p("scripts", "joined-gone.sh"), _p("tests", "test_join.py"))]


@pytest.mark.parametrize("prefix", COMPONENT_ROOTS)
@pytest.mark.parametrize("suffix", PATH_SUFFIXES)
def test_every_prefix_and_suffix_is_checked(tmp_path, prefix, suffix):
    target = _p(prefix, "gone" + suffix)
    _write(tmp_path / "README.md", f"see {target} here\n")
    assert find_missing_paths(tmp_path) == [(target, "README.md")]


# ---------------------------------------------------------------- the re-planned definition of done (plan tag 1424d992a196)

def _write_guard_sample(repo_root: Path, relative: str, text: str) -> None:
    path = repo_root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _quoted_path(*parts: str) -> str:
    return '"' + "/".join(parts) + '"'


def _source_join(*parts: str) -> str:
    return " / ".join(f'"{part}"' for part in parts)


SAMPLE = "tests/test_sample.py"


def test_guard_passes_when_scanned_paths_exist(tmp_path: Path) -> None:
    target = tmp_path.joinpath("pod-inspector", "deploy", "up.sh")
    target.parent.mkdir(parents=True)
    target.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    _write_guard_sample(tmp_path, SAMPLE, f"P = {_quoted_path('pod-inspector', 'deploy', 'up.sh')}\n")
    assert not find_missing_paths(tmp_path)


def test_guard_reports_missing_path_and_naming_file(tmp_path: Path) -> None:
    _write_guard_sample(tmp_path, SAMPLE, f"P = {_quoted_path('scripts', 'missing.sh')}\n")
    missing = find_missing_paths(tmp_path)
    assert missing
    message = missing_paths_message(missing)
    assert "/".join(("scripts", "missing.sh")) in message
    assert SAMPLE in message


def test_guard_reports_every_missing_path_and_file_in_one_message(tmp_path: Path) -> None:
    _write_guard_sample(tmp_path, "tests/test_one.py", f"P = {_quoted_path('scripts', 'missing.sh')}\n")
    _write_guard_sample(tmp_path, "tests/test_two.py", f"P = {_quoted_path('tools', 'missing.ps1')}\n")
    message = missing_paths_message(find_missing_paths(tmp_path))
    for expected in ("/".join(("scripts", "missing.sh")), "/".join(("tools", "missing.ps1")),
                     "tests/test_one.py", "tests/test_two.py"):
        assert expected in message


def test_guard_passes_with_no_matching_references(tmp_path: Path) -> None:
    _write_guard_sample(tmp_path, SAMPLE, 'X = "hello"\n')
    assert not find_missing_paths(tmp_path)


def test_guard_passes_when_component_directories_are_absent(tmp_path: Path) -> None:
    _write_guard_sample(tmp_path, "README.md", "No component paths here.\n")
    assert not any(tmp_path.joinpath(root).exists() for root in COMPONENT_ROOTS)
    assert not find_missing_paths(tmp_path)


def test_guard_requires_paths_in_test_string_joins(tmp_path: Path) -> None:
    _write_guard_sample(tmp_path, SAMPLE, "P = ROOT / " + _source_join("pod-inspector", "deploy", "missing.py") + "\n")
    message = missing_paths_message(find_missing_paths(tmp_path))
    assert "/".join(("pod-inspector", "deploy", "missing.py")) in message
    assert SAMPLE in message


def test_repo_paths_exist() -> None:
    missing = find_missing_paths(REPO_ROOT)
    assert not missing, missing_paths_message(missing)
