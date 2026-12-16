"""AWS assist front-end piece 4: the page builds from TypeScript (docs/aws-assist-frontend.md#piece-4)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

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


# ---------------------------------------------------------------- phase 4: fresh, stale, "$", scope

TAG = "sdlc/061-aws-assist-frontend-piece-4-the/approved"
NAMED = {"tests/test_aws_assist_accounts_2.py", "tests/test_aws_assist_companion_2.py",
         "tests/test_aws_assist_workspace_1.py", "tests/test_aws_assist_workspace_3.py",
         "tests/test_aws_assist_workspace_4.py"}


def test_committed_page_is_fresh():
    npm = shutil.which("npm")
    if npm is None and not os.environ.get("CI"):
        pytest.skip("npm not on PATH")
    if npm is None:
        pytest.fail("npm must be on PATH when CI is set")
    if not (WEB / "node_modules").exists():
        subprocess.run(["npm", "--prefix", "aws-assist-ui/web", "ci"], cwd=ROOT, check=True)
    before = PAGE.read_bytes()
    result = subprocess.run(["npm", "--prefix", "aws-assist-ui/web", "test"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert PAGE.read_bytes() == before


def _scratch_web(tmp_path, main_js=None):
    """A copy of build.mjs with a one-script template and six tiny compiled files, in tmp_path/web."""
    if shutil.which("node") is None:
        pytest.skip("node not on PATH")
    web = tmp_path / "web"
    (web / "dist").mkdir(parents=True)
    shutil.copy(WEB / "build.mjs", web / "build.mjs")
    (web / "index.html").write_text("<script>\n/*@app*/</script>", encoding="utf-8")
    for name in ORDER:
        (web / "dist" / f"{name}.js").write_text(f'"use strict";\nconst {name}Value = 1;\n', encoding="utf-8")
    if main_js is not None:
        (web / "dist" / "main.js").write_text(main_js, encoding="utf-8")
    return web


def test_build_check_reports_stale_page(tmp_path):
    web = _scratch_web(tmp_path)
    (tmp_path / "index.html").write_text("stale", encoding="utf-8")
    result = subprocess.run([shutil.which("node"), "build.mjs", "--check"], cwd=web, capture_output=True, text=True)
    assert result.returncode != 0
    assert "npm --prefix aws-assist-ui/web run build" in result.stderr
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == "stale"


def test_build_replaces_placeholder_with_dollar_literal(tmp_path):
    web = _scratch_web(tmp_path, main_js='"use strict";\nconst amount = "$1$&$\'";\n')
    result = subprocess.run([shutil.which("node"), "build.mjs"], cwd=web, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'const amount = "$1$&$\'";' in page
    assert "/*@app*/" not in page


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def test_only_named_existing_tests_changed():
    result = _git("diff", "--name-only", TAG, "--", "tests")
    assert result.returncode == 0, result.stderr
    changed = {line for line in result.stdout.splitlines() if line.strip()}
    allowed = NAMED | {"tests/test_aws_assist_frontend_4.py"}
    assert changed <= allowed, changed - allowed
    assert NAMED <= changed, NAMED - changed


def test_dockerfile_and_dockerignore_unchanged_from_approved_tag():
    result = _git("diff", "--exit-code", TAG, "--", "aws-assist-ui/Dockerfile", ".dockerignore")
    assert result.returncode == 0, result.stdout + result.stderr
