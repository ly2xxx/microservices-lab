<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-3@76eba8e -->
## Summary
Add a new `aws-assist-tools/` module that serves this cluster's read-only AWS assist UI and pod-inspector answers over MCP at `/mcp`. It exposes exactly `cluster_graph`, `search_notes`, `node_details`, `pod_logs` and `cost_report`, uses the existing tokens, reports configuration and backend failures without leaking tokens, and adds pinned requirements, README and offline fake-backend tests.

## Behaviour
1. Given the tools server is running with `ASSIST_UI_TOKEN` and `INSPECTOR_TOKEN` set and fake backends on 127.0.0.1, when an MCP client connects to `127.0.0.1:8080/mcp` and lists tools, then the tool names are exactly `cluster_graph`, `search_notes`, `node_details`, `pod_logs` and `cost_report`.
2. Given fake AWS assist UI returns `/api/graph` with graphs for `eu-west-1` and `us-east-1`, when `cluster_graph(region="eu-west-1")` is called, then the recorded request is `GET /api/graph` with HTTP Basic `admin:<ASSIST_UI_TOKEN>` and the returned `graphs` contains only the `eu-west-1` entry.
3. Given fake AWS assist UI returns `/api/graph` with multiple graphs, when `cluster_graph()` is called without a region, then the returned `graphs` contains all backend entries unchanged and no backend query parameter filters them.
4. Given fake AWS assist UI returns `/api/graph` with no graph for a requested region, when `cluster_graph(region="missing")` is called, then the returned `graphs` is empty.
5. Given fake AWS assist UI returns `/api/search` JSON, when `search_notes(query="vpc", k=3)` is called, then the recorded request is `GET /api/search` with query parameters `q=vpc` and `k=3` and HTTP Basic `admin:<ASSIST_UI_TOKEN>`, and the tool returns the backend JSON unchanged.
6. Given fake AWS assist UI returns `/api/search` JSON, when `search_notes(query="vpc")` is called, then the recorded query parameters include `q=vpc` and `k=5`.
7. Given fake AWS assist UI returns an empty `/api/search` result, when `search_notes(query="no-match")` is called, then the tool returns that empty backend result unchanged.
8. Given fake AWS assist UI `/api/graph` contains a known node, when `node_details(node_id)` is called, then the recorded request is `GET /api/graph` with HTTP Basic `admin:<ASSIST_UI_TOKEN>` and the result is that node with `id`, `kind`, `label`, `detail`, `flags` and `links` in graph order, each link having `label`, `direction` and `node` with `id`, `kind`, `label`.
9. Given fake AWS assist UI `/api/graph` does not contain the requested node, when `node_details(node_id)` is called, then the result is exactly `{"error": "unknown node"}`.
10. Given fake pod-inspector returns plain text for `/api/logs`, when `pod_logs(namespace="ns", pod="p", container="c", tail=100)` is called, then the recorded request is `GET /api/logs` with query parameters `namespace=ns`, `pod=p`, `container=c`, `tail=100` and HTTP Basic `admin:<INSPECTOR_TOKEN>`, and the tool returns the backend text.
11. Given fake pod-inspector returns plain text for `/api/logs`, when `pod_logs(namespace="ns", pod="p", container="c")` is called without `tail`, then the recorded query parameters include `tail=200`.
12. Given fake pod-inspector returns empty text, when `pod_logs(...)` is called with a valid tail, then the tool returns the empty string.
13. Given a `pod_logs` call has `tail=0` or `tail=5001`, when the tool is called, then it raises `ValueError` naming the 1-5000 range and makes no backend request.
14. Given fake pod-inspector returns `/api/audit` JSON, when `cost_report()` is called, then the recorded request is `GET /api/audit` with HTTP Basic `admin:<INSPECTOR_TOKEN>` and no `refresh` query parameter, and the tool returns the backend JSON unchanged.
15. Given fake pod-inspector returns `/api/audit` JSON, when `cost_report(refresh=True)` is called, then the recorded request is `GET /api/audit?refresh=1` with HTTP Basic `admin:<INSPECTOR_TOKEN>` and the tool returns the backend JSON unchanged.
16. Given any of the five tools is called, when the fake backends record requests, then every backend request is `GET` and no write request is made.
17. Given `ASSIST_UI_TOKEN` is unset, when `cluster_graph()`, `search_notes(...)` or `node_details(...)` is called, then it raises `RuntimeError` whose message contains `ASSIST_UI_TOKEN` and no token value.
18. Given `INSPECTOR_TOKEN` is unset, when `pod_logs(...)` or `cost_report(...)` is called, then it raises `RuntimeError` whose message contains `INSPECTOR_TOKEN` and no token value.
19. Given a fake backend returns HTTP 401 with JSON `{"error": "unauthorized"}`, when a tool calls that backend, then it raises `RuntimeError("401: unauthorized")` and the message does not contain the value of `ASSIST_UI_TOKEN` or `INSPECTOR_TOKEN`.
20. Given `aws-assist-tools/requirements.txt`, when read, then it contains `mcp==1.30.0`.
21. Given root `requirements-dev.txt`, when read, then it contains `-r aws-assist-tools/requirements.txt`.
22. Given `aws-assist-tools/README.md`, when read, then it lists the five tool names and a settings section naming `AWS_ASSIST_URL`, `ASSIST_UI_TOKEN`, `POD_INSPECTOR_URL` and `INSPECTOR_TOKEN`.
23. Given the existing test suite, when `pytest` runs offline, then it passes.

## Interfaces
`aws-assist-tools/server.py` (new):
```python
server = FastMCP(
    "aws-assist-tools",
    host="0.0.0.0",
    port=8080,
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
)

@server.tool()
def cluster_graph(region: str | None = None) -> dict

@server.tool()
def search_notes(query: str, k: int = 5) -> dict

@server.tool()
def node_details(node_id: str) -> dict

@server.tool()
def pod_logs(namespace: str, pod: str, container: str, tail: int = 200) -> str

@server.tool()
def cost_report(refresh: bool = False) -> dict
```
`aws-assist-tools/server.py` also runs under `__main__` with `server.run(transport="streamable-http")`. Backend calls use the standard library only (`urllib.request`, timeout 60), HTTP Basic `admin:<ASSIST_UI_TOKEN>` for `AWS_ASSIST_URL` and HTTP Basic `admin:<INSPECTOR_TOKEN>` for `POD_INSPECTOR_URL`.

`aws-assist-tools/server.py` environment:
- `AWS_ASSIST_URL`, default `http://aws-assist-ui.aws-assist.svc.cluster.local`
- `ASSIST_UI_TOKEN`, required
- `POD_INSPECTOR_URL`, default `http://pod-inspector.pod-inspector.svc.cluster.local`
- `INSPECTOR_TOKEN`, required

`aws-assist-tools/requirements.txt` (new): contains `mcp==1.30.0`.

`requirements-dev.txt`: gains `-r aws-assist-tools/requirements.txt`.

`aws-assist-tools/README.md` (new): lists the five tools, the environment and the settings rows.

`tests/test_aws_assist_companion_3.py` (new): pytest tests that load `aws-assist-tools/server.py` by path as `tests/test_aws_assist_mcp.py` does and use fake backends on 127.0.0.1.

## Out of scope
- Deploying the tools server to the cluster, adding deployment manifests, or changing workflows, Terraform, the AWS assist UI or `docs/settings.md`; these wait for piece 4.
- Any tool that changes Kubernetes, AWS resources or the history store.
- A new Python package, a new GitHub secret or variable, embeddings or pgvector, TLS, per-learner LiteLLM keys, or ingesting AWS documentation.
- Changing the existing `aws-assist-mcp` server or its tool set.

## Open questions
- The intent names piece 3 but not deployment. Assumption: this piece adds the module, requirements, README and tests only; deployment, manifests, workflows, Terraform and `docs/settings.md` wait for piece 4.
- The README must list “the settings rows” but this piece does not touch `docs/settings.md`. Assumption: the README documents the four environment variables and the settings rows the server needs, and `docs/settings.md` is unchanged until piece 4.
- The design names `/api/graph` but not whether `cluster_graph` returns the graph or a summary. Assumption: it returns the `/api/graph` JSON with `graphs` filtered by `region`.
- The design does not name response shapes for `search_notes` and `cost_report`. Assumption: both return the backend JSON unchanged.
- The design does not name the known-node shape for `node_details`. Assumption: it uses the `tutor.focus_node` node-and-links shape from Done, the only node-plus-links shape in the facts.
- The design does not name the error for `pod_logs` outside 1-5000. Assumption: it raises `ValueError` naming the 1-5000 range and does not call the backend.
- The design does not say which environment variables are required. Assumption: `ASSIST_UI_TOKEN` and `INSPECTOR_TOKEN` are required; `AWS_ASSIST_URL` and `POD_INSPECTOR_URL` use the stated defaults.
