"""AWS assist front-end piece 5: strict types and page tests (docs/aws-assist-frontend.md#piece-5)."""
from __future__ import annotations

import re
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
