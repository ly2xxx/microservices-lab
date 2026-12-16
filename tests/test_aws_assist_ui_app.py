"""AWS assist UI's server and page (aws-assist-ui epic, piece 2). Offline: the server runs on 127.0.0.1."""
import base64
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_app", ROOT / "aws-assist-ui" / "app.py")
app = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = app  # dataclasses look the module up while the class is made
_SPEC.loader.exec_module(app)


def _get(url, method="GET", auth=None):
    """(status, headers, body) for any status."""
    request = urllib.request.Request(url, method=method)
    if auth is not None:
        request.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


@pytest.fixture
def server():
    started = []

    def start(settings, page="<html>PAGE-BODY</html>", collect=None):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(settings, page, collect))
        httpd.access_log = []
        thread = threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        started.append((httpd, thread))
        return f"http://127.0.0.1:{httpd.server_address[1]}", httpd

    yield start
    for httpd, thread in started:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def _settings(token=""):
    return app.Settings(8080, token, ["eu-west-1"])


GRAPH = {"generated": "2026-01-01T00:00:00Z", "regions": ["eu-west-1"], "graphs": []}


class _Counter:
    def __init__(self, delay=0.0):
        import time
        self.calls = self.active = self.max_active = 0
        self.lock, self.delay, self.sleep = threading.Lock(), delay, time.sleep

    def __call__(self):
        with self.lock:
            self.calls += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            number = self.calls
        self.sleep(self.delay)
        with self.lock:
            self.active -= 1
        return {"generated": f"run-{number}", "regions": ["eu-west-1"], "graphs": []}


# ---------------------------------------------------------------- settings

def test_load_settings_defaults_and_overrides():
    settings = app.load_settings({})
    assert (settings.port, settings.token, settings.regions) == (8080, "", ["eu-west-1"])
    assert settings.assist_tools_url is None
    settings = app.load_settings({"PORT": "9090", "ASSIST_UI_TOKEN": "tok", "REGIONS": "eu-west-1,us-east-1"})
    assert (settings.port, settings.token, settings.regions) == (9090, "tok", ["eu-west-1", "us-east-1"])
    settings = app.load_settings({"ASSIST_TOOLS_URL": "http://tools:8080/mcp"})
    assert settings.assist_tools_url == "http://tools:8080/mcp"
    assert app.load_settings({"ASSIST_TOOLS_URL": "  "}).assist_tools_url is None


def test_load_settings_rejects_bad_regions_and_ports():
    for bad in ({"REGIONS": "eu-west-1,not-a-region"}, {"PORT": "70000"}, {"PORT": "abc"}):
        with pytest.raises(ValueError):
            app.load_settings(bad)


# ---------------------------------------------------------------- routes, login, headers, log

def test_root_serves_page_and_security_headers_without_token(server):
    url, _ = server(_settings())
    status, headers, body = _get(url + "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html") and b"PAGE-BODY" in body
    assert headers["Cache-Control"] == "no-store" and headers["X-Content-Type-Options"] == "nosniff"


def test_api_graph_is_open_without_token_when_collect_provided(server):
    url, _ = server(_settings(), collect=lambda: GRAPH)
    status, _, body = _get(url + "/api/graph")
    assert status == 200 and json.loads(body) == GRAPH


def test_healthz_is_open_when_token_set(server):
    url, _ = server(_settings("tok"))
    status, _, body = _get(url + "/healthz")
    assert status == 200 and json.loads(body) == {"status": "ok"}


def test_root_and_api_graph_require_basic_auth_when_token_set(server):
    url, _ = server(_settings("tok"), collect=lambda: GRAPH)
    # The page is open (it shows its own login form; docs/aws-assist-accounts.md, piece 3); the data needs a login.
    for auth in (None, "alice:wrong"):
        status, _, body = _get(url + "/", auth=auth)
        assert status == 200 and b"PAGE-BODY" in body
    status, headers, body = _get(url + "/api/graph")
    assert status == 401 and headers["WWW-Authenticate"] == 'Basic realm="aws-assist-ui"' and b"tok" not in body


def test_correct_basic_auth_any_username_is_accepted(server):
    url, _ = server(_settings("tok"), collect=lambda: GRAPH)
    status, _, body = _get(url + "/", auth="alice:tok")
    assert status == 200 and b"PAGE-BODY" in body
    status, _, body = _get(url + "/api/graph", auth="bob:tok")
    assert status == 200 and json.loads(body) == GRAPH


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "TRACE"])
@pytest.mark.parametrize("path", ["/", "/api/graph", "/healthz", "/missing"])
def test_non_get_returns_405(server, method, path):
    url, _ = server(_settings())
    assert _get(url + path, method=method)[0] == 405


def test_post_unknown_path_returns_405(server):
    url, _ = server(_settings())
    assert _get(url + "/missing", method="POST")[0] == 405


def test_unknown_path_returns_404_json(server):
    url, _ = server(_settings())
    status, _, body = _get(url + "/missing")
    assert status == 404 and json.loads(body) == {"error": "not found"}


def test_security_headers_on_error_responses(server):
    url, _ = server(_settings())
    for answer in (_get(url + "/missing"), _get(url + "/", method="POST")):
        assert answer[1]["Cache-Control"] == "no-store" and answer[1]["X-Content-Type-Options"] == "nosniff"


def test_access_log_omits_query_and_shows_method_path_status(server):
    url, httpd = server(_settings())
    _get(url + "/?x=tok&y=1")
    assert httpd.access_log[-1] == "GET / 200"
    assert not [line for line in httpd.access_log if "tok" in line or "?" in line]


def test_token_never_appears_in_bodies_or_logs(server):
    url, httpd = server(_settings("s3cr3t"), collect=lambda: GRAPH)
    bodies = [_get(url + "/")[2], _get(url + "/api/graph")[2], _get(url + "/", auth="me:s3cr3t")[2]]
    assert all(b"s3cr3t" not in body for body in bodies)
    assert not [line for line in httpd.access_log if "s3cr3t" in line]


# ---------------------------------------------------------------- the graph and its cache

def test_api_graph_returns_503_when_collect_none(server):
    url, _ = server(_settings())
    status, _, body = _get(url + "/api/graph")
    assert status == 503 and json.loads(body) == {"error": "collection unavailable"}


def test_api_graph_returns_collect_object_and_caches(server):
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    first, second = json.loads(_get(url + "/api/graph")[2]), json.loads(_get(url + "/api/graph")[2])
    assert first == second and first["generated"] == "run-1" and counter.calls == 1


def test_api_graph_refresh_forces_collection(server):
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    _get(url + "/api/graph")
    assert json.loads(_get(url + "/api/graph?refresh=1")[2])["generated"] == "run-2" and counter.calls == 2


def test_cache_expires_after_sixty_seconds(server, monkeypatch):
    now = {"t": 100.0}

    class FakeTime:
        @staticmethod
        def monotonic():
            return now["t"]

    monkeypatch.setattr(app, "time", FakeTime)
    counter = _Counter()
    url, _ = server(_settings(), collect=counter)
    _get(url + "/api/graph")
    now["t"] = 159.9
    _get(url + "/api/graph")
    assert counter.calls == 1
    now["t"] = 160.1
    _get(url + "/api/graph")
    assert counter.calls == 2 and app.CACHE_SECONDS == 60.0


def test_api_graph_does_not_collect_concurrently(server):
    counter = _Counter(delay=0.15)
    url, _ = server(_settings(), collect=counter)
    barrier, statuses = threading.Barrier(2), []

    def hit():
        barrier.wait()
        statuses.append(_get(url + "/api/graph?refresh=1")[0])

    threads = [threading.Thread(target=hit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert statuses == [200, 200] and counter.max_active == 1
    assert counter.calls == 1  # the refresh that waited got the result that had just been collected


def test_api_graph_collect_failure_is_502(server):
    def broken():
        raise RuntimeError("boom")
    url, _ = server(_settings(), collect=broken)
    status, _, body = _get(url + "/api/graph")
    assert status == 502 and json.loads(body) == {"error": "collection failed"}


# ---------------------------------------------------------------- the page: layout and neighbours in Node

import re  # noqa: E402
import shutil  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402

INDEX = ROOT / "aws-assist-ui" / "index.html"
KINDS = ["internet", "eip", "load_balancer", "nat_gateway", "k8s_service", "instance", "volume", "eks_cluster"]


def _node(extra: str):
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("node is required to test the page's JavaScript")
        pytest.skip("node is not installed")
    script = re.search(r"<script>(.*?)</script>", INDEX.read_text(encoding="utf-8"), re.S).group(1)
    result = subprocess.run(["node", "-e", script + "\n" + extra], cwd=ROOT, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _graph(nodes, edges=()):
    return {"region": "eu-west-1", "nodes": [{"id": i, "kind": k, "label": label, "detail": {}, "flags": []}
                                             for i, k, label in nodes],
            "edges": [{"from": a, "to": b, "label": label} for a, b, label in edges], "errors": []}


def test_layout_places_each_kind_in_approved_columns():
    graph = _graph([(f"n-{k}", k, k) for k in reversed(KINDS)])
    out = _node(f"console.log(JSON.stringify(layout({json.dumps(graph)})))")
    assert len(out["nodes"]) == 8
    xs = {n["kind"]: n["x"] for n in out["nodes"]}
    assert all(xs[a] < xs[b] for a, b in zip(KINDS, KINDS[1:]))


def test_layout_sorts_by_label_and_does_not_overlap():
    out = _node(f"console.log(JSON.stringify(layout({json.dumps(_graph([('i2', 'instance', 'b'), ('i1', 'instance', 'a')]))})))")
    first, second = out["nodes"]
    assert [first["label"], second["label"]] == ["a", "b"] and first["x"] == second["x"]
    assert abs(second["y"] - first["y"]) >= out["nodeHeight"]


def test_layout_edge_path_is_curve_with_source_and_target_endpoints_and_label():
    graph = _graph([("lb", "load_balancer", "nlb"), ("i", "instance", "node")], [("lb", "i", "depends")])
    out = _node(f"console.log(JSON.stringify(layout({json.dumps(graph)})))")
    nodes = {n["id"]: n for n in out["nodes"]}
    [edge] = out["edges"]
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", edge["d"])]
    assert "C" in edge["d"] and edge["label"] == "depends"
    assert numbers[:2] == [nodes["lb"]["x"], nodes["lb"]["y"]] and numbers[-2:] == [nodes["i"]["x"], nodes["i"]["y"]]


def test_layout_empty_graph():
    out = _node('console.log(JSON.stringify(layout({region: "eu-west-1", nodes: [], edges: [], errors: []})))')
    assert out["nodes"] == [] and out["edges"] == [] and out["width"] == 0 and out["height"] == 0


def test_layout_skips_edges_to_missing_nodes_and_keeps_unconnected_nodes():
    graph = _graph([("a", "eip", "a"), ("b", "volume", "b")], [("a", "ghost", "")])
    out = _node(f"console.log(JSON.stringify(layout({json.dumps(graph)})))")
    assert len(out["nodes"]) == 2 and out["edges"] == []


def test_neighbours_returns_connected_ids():
    graph = _graph([("A", "eip", "A"), ("B", "eip", "B"), ("C", "eip", "C")], [("A", "B", ""), ("B", "C", ""), ("C", "A", "")])
    assert sorted(_node(f"console.log(JSON.stringify(neighbours({json.dumps(graph)}, 'B')))")) == ["A", "C"]


def test_graph_for_region_and_subtitle():
    data = {"regions": ["eu-west-1", "ap-east-1"], "graphs": [{"region": "eu-west-1"}, {"region": "ap-east-1"}]}
    out = _node(f"""const data = {json.dumps(data)};
console.log(JSON.stringify([graphForRegion(data, "ap-east-1").region, graphForRegion(data, "us-east-1"),
  subtitle({{kind: "load_balancer", detail: {{type: "network", scheme: "internet-facing"}}, flags: []}}),
  subtitle({{kind: "eip", detail: {{}}, flags: ["idle"]}}),
  subtitle({{kind: "volume", detail: {{size_gib: "10", type: "gp3"}}, flags: []}})]))""")
    assert out == ["ap-east-1", None, "network · internet-facing", "idle", "10 GiB · gp3"]


def test_index_html_has_required_controls_and_legend():
    text = INDEX.read_text(encoding="utf-8")
    for part in ('id="region"', 'id="refresh"', 'id="generated"', 'id="errors"', 'id="diagram"', 'id="detail"',
                 'id="detail-body"', 'id="legend"', "overflow-x: auto", '<meta name="viewport"', "/api/graph?refresh=1",
                 'addEventListener("click"'):
        assert part in text, part


def test_index_html_has_no_cdn_no_innerhtml_and_uses_textcontent():
    text = INDEX.read_text(encoding="utf-8")
    assert not re.search(r"<script[^>]+src=", text) and not re.search(r"<link[^>]+href=", text)
    assert "innerHTML" not in text and "insertAdjacentHTML" not in text and "cdn." not in text
    assert text.count("textContent") >= 5


def test_index_html_warning_outline_and_flagged():
    text = INDEX.read_text(encoding="utf-8")
    assert "flagged" in text and "#b00020" in text


def test_root_serves_the_real_page(server):
    url, _ = server(_settings(), page=INDEX.read_text(encoding="utf-8"))
    status, headers, body = _get(url + "/")
    assert status == 200 and body.decode("utf-8") == INDEX.read_text(encoding="utf-8")


def test_readme_documents_purpose_run_settings_routes_iam_and_next():
    text = (ROOT / "aws-assist-ui" / "README.md").read_text(encoding="utf-8")
    for part in ("read-only", "python3 aws-assist-ui/app.py", "http://127.0.0.1:8080/", "PORT", "ASSIST_UI_TOKEN", "REGIONS",
                 "/healthz", "/api/graph", "DescribeAddresses", "DescribeNetworkInterfaces", "DescribeInstances",
                 "DescribeVolumes", "DescribeNatGateways", "DescribeLoadBalancers", "DescribeTags",
                 "DescribeTargetGroups", "DescribeTargetHealth", "ListClusters", "aws-assist-mcp",
                 "aws-assist-ui/Dockerfile", "http.server", "pydantic", "psycopg", "USER 65534", "DATABASE_URL",
                 "schema.sql", "SHA-256", "503", "GET /api/me", "GET /api/admin/learners", "POST /api/admin/learners",
                 "POST /api/admin/learners/<name>/disable"):
        assert part in text, part
    assert "standard library" not in text.lower() and "three files" not in text


# ---------------------------------------------------------------- the Tutor tab (AWS assist tutor, piece 4)

SECTIONS = ["summary", "key concepts", "in this cluster", "architect lens", "exam-domain badge", "common traps",
            "check question", "sources"]


def test_index_html_has_tutor_tab_and_learner_controls():
    text = INDEX.read_text(encoding="utf-8")
    # No tabs: the chat docks under the diagram, history in a drawer (docs/aws-assist-workspace.md, piece 3).
    for part in ('id="chat"', 'id="history-drawer"', 'id="history-toggle"', 'id="diagram-view"', 'id="conversations"',
                 'id="messages"', 'id="ask"', 'id="question"', 'id="progress"', 'id="new-conversation"', 'id="mode"'):
        assert part in text, part


def test_mode_select_has_existing_modes_and_learn_default():
    text = INDEX.read_text(encoding="utf-8")
    select = re.search(r'<select id="mode">(.*?)</select>', text, re.S).group(1)
    assert re.findall(r'<option value="(\w+)"', select) == ["learn", "quiz", "compare", "explain"]
    assert re.search(r'<option value="learn" selected>', select)


def test_answer_sections_order():
    assert _node("console.log(JSON.stringify(answerSections({})))") == SECTIONS


def test_answer_sections_includes_tool_evidence_only_when_tool_citation_present():
    with_tool = {"citations": [{"chunk_id": "t1", "source": "pod_logs", "tool": "pod_logs"}]}
    assert "Tool evidence" in _node(f"console.log(JSON.stringify(answerSections({json.dumps(with_tool)})))")
    for answer in ({"citations": []}, {}, {"citations": [{"chunk_id": "c1", "source": "notes.md"}]},
                   {"citations": [{"chunk_id": "c1", "source": "notes.md", "tool": ""}]}):
        assert "Tool evidence" not in _node(f"console.log(JSON.stringify(answerSections({json.dumps(answer)})))")


def test_render_tool_evidence_uses_textcontent_and_no_innerhtml():
    text = INDEX.read_text(encoding="utf-8")
    start = text.index("function renderToolEvidence")
    end = text.index("function ", start + 1)
    body = text[start:end]
    assert "Tool evidence" in body
    assert "textContent" in body
    assert "innerHTML" not in body
    render_start = text.index("function renderAnswer")
    render_body = text[render_start:text.index("function ", render_start + 1)]
    assert "renderToolEvidence" in render_body


def test_progress_rows_preserve_domain_order():
    progress = {"domains": [{"domain": d, "weight": w, "quiz_correct": 1, "quiz_total": 2, "topics_seen": 3, "extra": 0}
                            for d, w in (("secure", 30), ("resilient", 26), ("performant", 24), ("cost", 20))]}
    rows = _node(f"console.log(JSON.stringify(progressRows({json.dumps(progress)})))")
    assert [r["domain"] for r in rows] == ["secure", "resilient", "performant", "cost"]
    assert rows[0] == {"domain": "secure", "weight": 30, "quiz_correct": 1, "quiz_total": 2, "topics_seen": 3}
    assert _node("console.log(JSON.stringify(progressRows({})))") == []


def test_region_of_node_returns_region_or_null():
    data = {"graphs": [{"region": "eu-west-1", "nodes": [{"id": "i-1"}]}, {"region": "ap-east-1", "nodes": [{"id": "i-2"}]}]}
    out = _node(f"const d = {json.dumps(data)}; console.log(JSON.stringify([regionOfNode(d, 'i-1'), regionOfNode(d, 'i-2'), "
                "regionOfNode(d, 'nope'), regionOfNode(null, 'i-1')]))")
    assert out == ["eu-west-1", "ap-east-1", None, None]


def test_can_explain_is_learner_only():
    out = _node("console.log(JSON.stringify([canExplain({role: 'learner'}), canExplain({role: 'admin'}), "
                "canExplain({name: 'alice', admin: false}), canExplain({name: null, admin: true}), canExplain(null)]))")
    assert out == [True, False, True, False, False]


def test_explain_question_names_the_node():
    out = _node("console.log(JSON.stringify(explainQuestion({label: 'pod-inspector-public', kind: 'load_balancer'})))")
    assert out == "Explain pod-inspector-public (load_balancer) in this cluster and why it matters for SAA-C03."


def test_tutor_page_wires_required_routes_and_check_ui():
    text = INDEX.read_text(encoding="utf-8")
    for part in ('"/api/me"', '"/api/conversations"', '"/api/messages/"', '"/api/progress"', '"Explain this"',
                 'radio.type = "radio"', "/quiz", "jumpToNode(evidence.node_id)", "canExplain(currentMe)"):
        assert part in text, part


def test_index_html_has_admin_learner_controls():
    text = INDEX.read_text(encoding="utf-8")
    for part in ('id="learners"', 'id="learner-name"', 'id="add-learner"', 'id="learner-token"', 'id="learner-list"'):
        assert part in text, part
    assert re.search(r'<div id="learners" hidden>', text)  # hidden until /api/me says admin


def test_admin_view_wires_learner_routes():
    text = INDEX.read_text(encoding="utf-8")
    assert 'api("/api/admin/learners")' in text and 'api("/api/admin/learners", { body: { name, role } })' in text
    assert '"/api/admin/learners/" + encodeURIComponent(learner.name) + "/disable"' in text


def test_admin_add_writes_token_with_textcontent():
    text = INDEX.read_text(encoding="utf-8")
    assert re.search(r'output\.textContent = "Token for " \+ body\.name .*\+ body\.token;', text)
    assert '"duplicate learner"' in text and "innerHTML" not in text


def test_can_explain_is_learner_only_still_holds():
    assert _node("console.log(JSON.stringify([canExplain({role: 'admin'}), canExplain({name: null, admin: true})]))") == [False, False]


def test_check_result_text_names_the_right_option():
    out = _node("console.log(JSON.stringify([checkResultText({correct: true, answer_index: 1, explanation: 'NLB.'}, "
                "['ALB', 'NLB', 'CLB', 'GWLB']), checkResultText({correct: false, answer_index: 0, explanation: 'E.'}, "
                "['ALB', 'NLB', 'CLB', 'GWLB'])]))")
    assert out == ["Right: option 2 (NLB). NLB.", "Not quite: the answer is option 1 (ALB). E."]


def test_answer_without_check_keeps_the_check_heading():
    text = INDEX.read_text(encoding="utf-8")
    assert "No check question in this answer" in text
    assert "if (!answer.check) continue;" not in text  # every one of the eight headings is shown
