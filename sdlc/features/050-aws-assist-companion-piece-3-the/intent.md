<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-3@01dbc06 -->
# Intent: Read-only cluster tools over MCP

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A tutor or IDE client that wants to ask about this cluster has to know and call the AWS assist UI and pod-inspector separately, with different endpoints and credentials, for the graph, notes, node details, logs and cost audit. That costs time on every question and makes it easy to miss or mix up the read-only answers the cluster already exposes.

## Outcome
A new `aws-assist-tools/` module serves this cluster's read-only answers over MCP so a tutor or IDE can ask one server. It exposes exactly the five tools `cluster_graph`, `search_notes`, `node_details`, `pod_logs` and `cost_report`, backed by the existing AWS assist UI and pod-inspector services, using their existing tokens. It never writes to Kubernetes, AWS or the history store, and reports configuration or backend failures as errors that do not leak tokens.

## Done when
- An MCP client can connect to the tools server at `/mcp` and list exactly the five documented tools named in this intent.
- `cluster_graph` filters by region when asked, `search_notes` passes its query and `k`, and fake-backend tests record each tool's path, query and `Authorization` header.
- `node_details` returns a known node with its links and `{"error": "unknown node"}` for an unknown id; `pod_logs` enforces `tail` 1-5000; `cost_report` maps `refresh` to the backend's refresh control.
- A missing required environment variable raises `RuntimeError` naming it, and a backend 401 becomes a `RuntimeError` of the form `"<status>: <error>"` that never contains a token.
- `aws-assist-tools/requirements.txt` pins `mcp==1.30.0`, root `requirements-dev.txt` includes it, and `aws-assist-tools/README.md` lists the tools, environment and settings rows.
- The existing tests still pass.

## Not in scope
- Deploying the tools server to the cluster, adding manifests or changing workflows, Terraform, the AWS assist UI, or `docs/settings.md`; those belong to a later piece.
- Any tool that changes the cluster, AWS resources or the history store.
- A new Python package, a new GitHub secret or variable, embeddings or pgvector, TLS, per-learner LiteLLM keys, or ingesting AWS documentation.

## Open questions
- The idea names piece 3 but not deployment. Assumption: this intent adds the module, its requirements, README and tests only; deployment and settings-document wiring wait for piece 4.
- The design says the README lists “the settings rows” but piece 3 does not touch `docs/settings.md`. Assumption: the README documents the server's environment and the settings rows it will need, and no `docs/settings.md` change is required until piece 4.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-companion.md#rules-for-every-piece`
- `docs/aws-assist-companion.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-companion.md#done`
- `docs/aws-assist-companion.md#piece-3`

