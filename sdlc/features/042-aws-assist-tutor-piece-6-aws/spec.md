<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-6@fbd4182 -->
## Summary
Adds `aws-assist-mcp`, a local stdio MCP server for the admin that exposes exactly five tools backed by the existing aws-assist-ui API. It uses HTTP Basic as `admin` with `AWS_ASSIST_TOKEN`, ships setup documentation and pinned dependencies, and adds offline tests. It makes no AWS or Kubernetes calls and is not deployed.

## Behaviour
1. Given the MCP server module is loaded, when `await server.list_tools()` is called, then the returned tool names are exactly `cluster_graph`, `search_notes`, `list_learners`, `create_learner`, and `learner_progress`, with no others.
2. Given `AWS_ASSIST_URL` and `AWS_ASSIST_TOKEN` are set, when any tool calls the API through `_api`, then the HTTP request carries Basic authentication with username `admin` and the configured token value.
3. Given `AWS_ASSIST_URL` is missing, when `_api` is called, then it raises `RuntimeError` whose message names `AWS_ASSIST_URL` and does not contain the token value.
4. Given `AWS_ASSIST_TOKEN` is missing, when `_api` is called, then it raises `RuntimeError` whose message names `AWS_ASSIST_TOKEN` and does not contain a token value.
5. Given the API returns an HTTP error with a JSON `error` field, when `_api` handles it, then it raises `RuntimeError` whose message is `"<status>: <error>"` and does not contain the token value.
6. Given the real app handler is used with a wrong token, when `_api` requests the API, then it raises `RuntimeError` starting with `401`, containing the API’s `error` text, and not containing the wrong token.
7. Given `AWS_ASSIST_URL` points to an unreachable URL, when `_api` is called, then it raises `RuntimeError` whose message starts with `cannot reach` and does not contain the token value.
8. Given `_api` makes an HTTP request, when it opens the URL, then it uses `urllib.request` with a 60-second timeout.
9. Given the API returns a fixed graph with multiple regions, when `cluster_graph()` is called, then the result contains one object per region under `regions`, each object has exactly `region`, `nodes`, `flagged`, and `errors`, `nodes` maps every present node `kind` to its count, and `flagged` contains exactly `{"id", "label", "flags"}` for nodes whose `flags` are non-empty.
10. Given the API returns regions `eu-west-1` and `us-east-1`, when `cluster_graph(region="eu-west-1")` is called, then the result contains only the `eu-west-1` object under `regions`.
11. Given the API returns a region with no nodes and no flagged nodes, when `cluster_graph()` is called, then that region has `nodes: {}`, `flagged: []`, and `errors` unchanged.
12. Given `search_notes(query="vpc", k=3)` is called, when the API returns `{"results": [...]}`, then the request is `GET /api/search?q=vpc&k=3` and the tool returns the API’s dict unchanged.
13. Given `search_notes(query="vpc")` is called without `k`, when it calls the API, then the request uses `k=5` and returns the API’s `{"results": [...]}` unchanged.
14. Given `list_learners()` is called, when the API returns learners, then the tool returns `{"learners": [{"name", "disabled"}, ...]}` using the API’s learner list.
15. Given `list_learners()` is called and the API returns an empty list, when the tool returns, then the result is `{"learners": []}`.
16. Given `create_learner(name="alice")` is called, when the API creates the learner, then the tool sends `POST /api/admin/learners` and returns the API’s `{"name", "token"}` unchanged.
17. Given `learner_progress(name="alice")` is called, when the API returns progress, then the request is `GET /api/progress?learner=alice` and the tool returns `{"domains": [...]}` unchanged.
18. Given `learner_progress(name="alice")` is called and the API returns `{"domains": []}`, when the tool returns, then the result is `{"domains": []}`.
19. Given `aws-assist-mcp/requirements.txt` is read, when inspected, then it contains exactly `mcp==1.30.0`.
20. Given root `requirements-dev.txt` is read, when inspected, then it contains both `-r aws-assist-ui/requirements.txt` and `-r aws-assist-mcp/requirements.txt`.
21. Given `aws-assist-mcp/README.md` is read, when inspected, then it explains the server, the two environment variables, the five tools, and contains the `claude mcp add aws-assist` command with `-e AWS_ASSIST_URL=`, `-e AWS_ASSIST_TOKEN=`, and `-- python3 aws-assist-mcp/server.py`.
22. Given root `README.md` is read, when the `## AWS assist UI` section is inspected, then it contains a pointer to `aws-assist-mcp/README.md`.
23. Given `tests/test_aws_assist_mcp.py` runs offline without network access, secrets, or manual steps, when it exercises the MCP server, then it covers the five-tool listing, each tool against the real `app.make_handler` on 127.0.0.1 with a `MemoryStore` and a fixed graph, the Basic header `admin:<token>`, and the missing-env, wrong-token, and unreachable-URL cases.
24. Given the full test suite, when run offline, then all existing tests still pass.

## Interfaces
**`aws-assist-mcp/server.py`**
- `server = FastMCP("aws-assist")` — the stdio MCP server object; `server.run()` is called under `if __name__ == "__main__":`.
- `_api(method: str, path: str, body: dict | None = None) -> dict | list` — sends a standard-library `urllib.request` request to `AWS_ASSIST_URL + path` with HTTP Basic `admin:<AWS_ASSIST_TOKEN>` and a 60-second timeout. Raises `RuntimeError` naming `AWS_ASSIST_URL` or `AWS_ASSIST_TOKEN` when missing, `RuntimeError(f"{status}: {error}")` on an HTTP error, and `RuntimeError("cannot reach …")` when unreachable; no message contains the token.
- `cluster_graph(region: str | None = None) -> dict` — `@server.tool()`; calls `GET /api/graph`; returns `{"regions": [{"region": str, "nodes": dict[str, int], "flagged": list[{"id": str, "label": str, "flags": list}], "errors": list}]}` and filters to `region` when provided.
- `search_notes(query: str, k: int = 5) -> dict` — `@server.tool()`; calls `GET /api/search?q=<query>&k=<k>`; returns the API’s `{"results": [{"chunk_id": str, "source": str, "text": str}]}` unchanged.
- `list_learners() -> dict` — `@server.tool()`; calls `GET /api/admin/learners`; returns `{"learners": [{"name": str, "disabled": bool}]}`.
- `create_learner(name: str) -> dict` — `@server.tool()`; calls `POST /api/admin/learners`; returns the API’s `{"name": str, "token": str}` unchanged.
- `learner_progress(name: str) -> dict` — `@server.tool()`; calls `GET /api/progress?learner=<name>`; returns the API’s `{"domains": [...]}` unchanged.
- Each tool function has a docstring that the MCP client can show.

**`aws-assist-mcp/requirements.txt`**
- Contains `mcp==1.30.0`.

**`requirements-dev.txt`**
- Adds `-r aws-assist-mcp/requirements.txt` while keeping `-r aws-assist-ui/requirements.txt`.

**`aws-assist-mcp/README.md`**
- New setup and usage README for the server, its environment variables, its five tools, and the `claude mcp add aws-assist` command.

**`README.md`**
- The existing `## AWS assist UI` section points to `aws-assist-mcp/README.md`.

**`tests/test_aws_assist_mcp.py`**
- New offline test module that loads `aws-assist-mcp/server.py` by path and exercises the tool listing, each tool against the real app handler with `MemoryStore` and a fixed graph, Basic authentication, and the error cases.

## Out of scope
- Any AWS or Kubernetes calls by the MCP server; any MCP tool that changes the cluster.
- Deploying the MCP server to the cluster; new GitHub secrets or variables.
- TLS, embeddings or pgvector, ingesting AWS documentation, per-learner LiteLLM keys, or a web framework.
- New aws-assist-ui endpoints or changes to its authentication, store, graph collection, UI, or existing routes beyond consuming them through the documented API.
- Persisting or managing learner tokens beyond returning the API’s `create_learner` response.

## Open questions
1. The approved design does not name the top-level container for `cluster_graph`’s per-region objects. Assumption: it returns `{"regions": [ ... ]}`; when no region matches, it returns `{"regions": []}`.
2. The approved design does not show `create_learner`’s request body. Assumption: it sends JSON `{"name": <name>}` to `POST /api/admin/learners`.
