"""AWS assist front-end piece 4: the page builds from TypeScript (docs/aws-assist-frontend.md#piece-4)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aws-assist-ui" / "web"
PAGE = ROOT / "aws-assist-ui" / "index.html"
ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"]
IMPORT_EXPORT = re.compile(r"^\s*(import|export)\b", re.M)


def _json(name):
    return json.loads((WEB / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- phase 1: the package, config, template, build

def test_package_json_pins_and_scripts():
    package = _json("package.json")
    assert package["name"] == "aws-assist-ui-web"
    assert package["private"] is True
    assert package["type"] == "module"
    assert package["devDependencies"] == {"typescript": "7.0.2", "@types/node": "22.20.8"}
    assert package["scripts"] == {"build": "tsc -p . && node build.mjs", "test": "tsc -p . && node build.mjs --check"}
    assert "dependencies" not in package


def test_package_lock_pins_typescript_and_types_node():
    packages = _json("package-lock.json")["packages"]
    assert packages[""]["devDependencies"] == {"typescript": "7.0.2", "@types/node": "22.20.8"}
    assert packages["node_modules/typescript"]["version"] == "7.0.2"
    assert packages["node_modules/@types/node"]["version"] == "22.20.8"


def test_tsconfig_options():
    config = _json("tsconfig.json")
    options = config["compilerOptions"]
    assert options["target"] == "ES2022"
    assert options["lib"] == ["ES2022", "DOM"]
    assert options["rootDir"] == "src"
    assert options["outDir"] == "dist"
    assert options["strict"] is False
    assert options["skipLibCheck"] is True
    assert options["types"] == []
    assert config["include"] == ["src"]


def test_web_gitignore_lists_node_modules_and_dist():
    lines = {line.strip() for line in (WEB / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {"node_modules/", "dist/"} <= lines


def test_template_has_app_placeholder_and_single_script():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.count("<script") == 1
    assert html.count("</script>") == 1
    assert "<script src" not in html
    assert "<link" not in html
    assert re.search(r"<script>(.*?)</script>", html, re.S).group(1).strip() == "/*@app*/"


def _source(name):
    return (WEB / "src" / f"{name}.ts").read_text(encoding="utf-8")


def _assert_global_script(text):
    assert not IMPORT_EXPORT.search(text)
    assert not text.startswith('"use strict";')


def test_errors_and_layout_sources_are_global_scripts():
    errors, layout = _source("errors"), _source("layout")
    for text in (errors, layout):
        _assert_global_script(text)
    for name in ("learnerListError", "errorText"):
        assert f"function {name}(" in errors, name
    for name in ("COLUMN_ORDER", "SVG_NS"):
        assert f"const {name} =" in layout, name
    for name in ("layout", "neighbours", "graphForRegion", "subtitle", "shorten", "nodeAnchorText", "regionOfNode"):
        assert f"function {name}(" in layout, name


def test_build_mjs_order_and_replacer():
    text = (WEB / "build.mjs").read_text(encoding="utf-8")
    assert 'const ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"];' in text
    assert 'replace("/*@app*/", () =>' in text
    assert not re.search(r"^\s*export\b", text, re.M)  # a CLI: it exports nothing


# ---------------------------------------------------------------- phase 2: all six sources

DECLARATIONS = {
    "errors": ["learnerListError", "errorText"],
    "layout": ["COLUMN_ORDER", "COLUMN_TITLES", "NODE_WIDTH", "NODE_HEIGHT", "COLUMN_GAP", "ROW_GAP", "MARGIN", "HEADER",
               "SVG_NS", "layout", "neighbours", "graphForRegion", "subtitle", "shorten",
               "nodeAnchorText", "regionOfNode"],
    "tutor": ["chatVisible", "showChat", "ANSWER_SECTIONS", "progressRows", "ANSWER_SECTION_KEYS", "toolCitations",
              "hasContent", "answerSections", "practiceVisibility", "conversationMode", "canExplain", "checkResultText",
              "explainQuestion"],
    "accounts": ["loginView", "whoLabel", "viewAsQuery", "viewAsOptions", "viewAsVisibility", "viewAsBannerText",
                 "applyViewAs", "populateViewAs", "selectedLearnerName", "learnerQuery", "tokenMessage",
                 "tokenConfirm", "tokenPath", "newTokenButtonLabel", "applyTokenReset", "requestNewToken"],
    "drawers": ["setDrawerOpen", "closeAdminDrawer", "closeHistoryDrawer", "openAdminDrawer", "openHistoryDrawer"],
}
TOP_LEVEL = re.compile(r"^(?:async function|function|const) (\w+)", re.M)


def test_all_sources_are_global_scripts_in_approved_order():
    assert list(DECLARATIONS) + ["main"] == ORDER
    for name in ORDER:
        assert (WEB / "src" / f"{name}.ts").is_file(), name
        text = _source(name)
        _assert_global_script(text)
        if name in DECLARATIONS:
            # every approved declaration is here, top level, in today's order
            found = [n for n in TOP_LEVEL.findall(text)]
            assert found == DECLARATIONS[name], (name, found)
    accounts = _source("accounts")
    declare = "declare function api(path: string, options?: any): Promise<any>;"
    assert declare in accounts
    assert accounts.index(declare) < accounts.index("async function requestNewToken(")
    main = _source("main")
    assert 'if (typeof document !== "undefined") {' in main
    assert TOP_LEVEL.findall(main) == []  # only the one guarded block at top level


# ---------------------------------------------------------------- phase 3: the built page

def test_built_page_has_single_inline_script_without_src_or_link():
    page = PAGE.read_text(encoding="utf-8")
    assert page.count("<script") == 1
    assert page.count("</script>") == 1
    assert "<script src" not in page
    assert "<link" not in page
    body = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    assert body.startswith('\n"use strict";\n')
    assert body.endswith("\n")
    dist = WEB / "dist"
    if not all((dist / f"{name}.js").is_file() for name in ORDER):
        pytest.skip("no aws-assist-ui/web/dist: run npm --prefix aws-assist-ui/web run build")
    stripped = [re.sub(r'^"use strict";\r?\n', "", (dist / f"{name}.js").read_text(encoding="utf-8"), count=1)
                for name in ORDER]
    assert body[1:-1] == '"use strict";\n' + "\n".join(stripped)
