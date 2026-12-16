"""AWS assist front-end piece 5: strict types and page tests (docs/aws-assist-frontend.md#piece-5)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aws-assist-ui" / "web"
SRC = WEB / "src"

INTERFACES = ["Me", "GraphNode", "Edge", "GraphError", "Graph", "GraphData", "Citation", "ClusterEvidence",
              "CheckQuestion", "Answer", "Conversation", "Message", "QuizOutcome", "DomainProgress", "Progress",
              "LearnerRow", "ApiError", "Document"]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _interface(source: str, name: str) -> str:
    """The body of `interface <name> ... { ... }` (interfaces here hold no nested braces)."""
    match = re.search(r"(?m)^interface " + name + r"\b[^{]*\{([^}]*)\}", source)
    assert match, name
    return match.group(1)


# ---------------------------------------------------------------- phase 1: types and annotations

def test_types_ts_is_global_script_with_required_interfaces():
    source = _read(SRC / "types.ts")
    assert re.search(r"(?m)^\s*(import|export)\b", source) is None
    for name in INTERFACES:
        assert re.search(r"(?m)^interface " + name + r"\b", source), name
    assert "getElementById(elementId: string): HTMLElement;" in _interface(source, "Document")
    assert "[key: string]: unknown;" in _interface(source, "Answer")
    assert "quiz_choice: string | null;" in _interface(source, "Message")
    assert re.search(r"(?m)^interface ApiError extends Error\b", source)


def test_build_order_does_not_include_types():
    build = _read(WEB / "build.mjs")
    order = re.search(r"const ORDER = \[([^\]]*)\]", build)
    assert order, "build.mjs defines ORDER"
    assert '"types"' not in order.group(1) and "'types'" not in order.group(1)
    assert '"errors", "layout", "tutor", "accounts", "drawers", "main"' in order.group(1)


def test_accounts_ts_has_no_generic_query_selector():
    accounts = _read(SRC / "accounts.ts")
    assert "querySelector<" not in accounts
    # the call text the existing tests match stays as written
    assert 'querySelectorAll("[data-check-answer]")' in accounts
    assert "declare function api(path: string, options?: any): Promise<any>;" in accounts


def test_main_has_typed_api_and_anchor():
    main = _read(SRC / "main.ts")
    assert "async function api<T = any>(path: string, options: any = {}): Promise<T>" in main
    assert "async function anchorNode(node: GraphNode)" in main
    for path in sorted(SRC.glob("*.ts")):
        assert "querySelector<" not in _read(path), path.name


# ---------------------------------------------------------------- phase 2: strict, the moved comment, the page

TAG = "sdlc/062-aws-assist-frontend-piece-5-strict/approved"
COMMENT_START = "// An error as the page shows it:"


def _at_tag(path: str) -> str:
    result = subprocess.run(["git", "show", f"{TAG}:{path}"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_tsconfig_strict_true_and_no_other_option_changed():
    current = json.loads(_read(WEB / "tsconfig.json"))
    approved = json.loads(_at_tag("aws-assist-ui/web/tsconfig.json"))
    approved["compilerOptions"]["strict"] = True
    assert current == approved


def test_index_diff_from_approved_tag_is_only_the_moved_comment():
    comment = next(line for line in _at_tag("aws-assist-ui/web/src/tutor.ts").splitlines() if COMMENT_START in line)
    approved = _at_tag("aws-assist-ui/index.html")
    current = _read(ROOT / "aws-assist-ui" / "index.html")
    assert current.replace(comment + "\n", "", 1) == approved.replace(comment + "\n", "", 1)
    assert current.index(comment) < current.index("function errorText(")
    assert current.index(comment + "\nfunction errorText(") >= 0
    assert approved.index(comment) < approved.index("function chatVisible(")
    assert comment not in _read(SRC / "tutor.ts")
    errors = _read(SRC / "errors.ts")
    assert errors.index(comment) < errors.index("function errorText(")


# ---------------------------------------------------------------- phase 3: the page tests and npm test

TEST_DIR = WEB / "test"
PAGE_TESTS = {"errors": ["errorText", "learnerListError"], "layout": ["layout", "COLUMN_ORDER", "neighbours"],
              "tutor": ["chatVisible"], "accounts": ["whoLabel", "tokenMessage"]}
TEST_SCRIPT = "tsc -p . && tsc -p tsconfig.test.json && node --test dist/test/*.test.js && node build.mjs --check"


def test_page_test_tsconfig_options():
    config = json.loads(_read(WEB / "tsconfig.test.json"))
    assert config["compilerOptions"] == {
        "target": "ES2022", "module": "nodenext", "moduleResolution": "nodenext", "lib": ["ES2022"],
        "rootDir": "test", "outDir": "dist/test", "strict": True, "skipLibCheck": True, "types": ["node"],
    }
    assert config["include"] == ["test"]


def test_page_tests_and_loader_use_node_vm():
    loader = _read(TEST_DIR / "load.ts")
    for part in ('import * as vm from "node:vm"', "vm.createContext({})", "new URL(`../${name}.js`, import.meta.url)",
                 "export function load(...names: string[]): any", "export function plain<T>(value: T): T"):
        assert part in loader, part
    for name, functions in PAGE_TESTS.items():
        source = _read(TEST_DIR / f"{name}.test.ts")
        assert 'from "node:test"' in source, name
        assert 'from "node:assert/strict"' in source, name
        assert f'load("{name}")' in source, name
        for function in functions:
            assert function in source, (name, function)


def test_package_json_test_script_runs_strict_and_page_tests():
    package = json.loads(_read(WEB / "package.json"))
    assert package["scripts"]["test"] == TEST_SCRIPT
    assert package["scripts"]["build"] == "tsc -p . && node build.mjs"


def test_page_tests_cover_named_behaviours():
    errors = _read(TEST_DIR / "errors.test.ts")
    assert "request_id" in errors and "errorText(null)" in errors and 'errorText("boom")' in errors
    assert "learnerListError(" in errors
    layout = _read(TEST_DIR / "layout.test.ts")
    assert "COLUMN_ORDER" in layout and "{ nodes: [], edges: [] }" in layout
    assert 'neighbours(twice, "a")' in layout and 'neighbours(twice, "b")' in layout
    tutor = _read(TEST_DIR / "tutor.test.ts")
    assert 'admin: true }, "learner")' in tutor and "admin: true }, null)" in tutor and "chatVisible(null" in tutor
    assert "admin: false }, null)" in tutor
    accounts = _read(TEST_DIR / "accounts.test.ts")
    assert "whoLabel(null)" in accounts and 'whoLabel({ name: "", admin: false })' in accounts
    assert "admin: true })" in accounts and "tokenMessage(" in accounts


# ---------------------------------------------------------------- phase 4: CI runs the page tests

def test_deploy_workflow_runs_web_tests_after_s3_storage():
    text = _read(ROOT / ".github" / "workflows" / "deploy.yaml")
    assert re.search(r"- name: Install test dependencies \(aws-assist-ui web\)\n\s+working-directory: aws-assist-ui/web\n"
                     r"\s+run: npm ci", text)
    assert re.search(r"- name: Test aws-assist-ui web\n\s+working-directory: aws-assist-ui/web\n\s+run: npm test", text)
    s3 = text.index("name: Test s3-storage")
    install = text.index("Install test dependencies (aws-assist-ui web)")
    run = text.index("Test aws-assist-ui web")
    assert s3 < install < run
    # nothing else between the s3-storage test and the two new steps
    between = text[s3:install]
    assert between.count("- name:") == 1, between
