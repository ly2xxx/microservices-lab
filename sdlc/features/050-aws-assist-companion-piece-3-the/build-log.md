# Build log: 050 aws-assist-companion-piece-3-the

## Phase 1: AWS assist UI read tools
**Status:** done. **Files:** `aws-assist-tools/server.py` (new), `tests/test_aws_assist_companion_3.py` (new).

Built the `FastMCP("aws-assist-tools", host="0.0.0.0", port=8080, streamable_http_path="/mcp",
stateless_http=True, json_response=True)` server with the stdlib HTTP helpers (`_required`, `_base_url`,
`_basic_auth`, `_redact`, `_http_error_message`, `_request`, `_assist_json`, `_node_ref`) and the three AWS assist
UI tools `cluster_graph`, `search_notes`, `node_details`, plus the `__main__` streamable-http run. The new test file
loads the server by path and drives a fake backend on 127.0.0.1 that records method, path, query and
`Authorization`.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_3.py -v` -> 13 passed in 2.55s.

Deviations:

- `node_details` resolves each edge's other end through an id -> node map built from every graph's `nodes`, because
  an edge carries only ids while `_node_ref` needs the node's `kind` and `label`; a link whose other end is not in
  the graph is omitted. The link order, direction literals and node shape are as the plan states.
