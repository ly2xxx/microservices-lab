# aws-assist-mcp

An [MCP](https://modelcontextprotocol.io) server that lets an admin's MCP client (Claude Code, Claude Desktop) use
the AWS assist UI's API: the cluster graph, the tutor's notes, learners and their progress
(docs/aws-assist-tutor.md, piece 6). It is a skeleton: read tools plus learner creation.

It runs on the admin's own machine over stdio (`aws-assist-mcp/server.py`, `FastMCP("aws-assist")`) and talks only to
aws-assist-ui, as the admin: HTTP Basic with user `admin` and the admin password. It makes no AWS or Kubernetes calls
of its own; everything it sees, the aws-assist-ui API returns. Errors name the HTTP status and the API's error text,
never the token.

## Settings

| Variable | What it is |
| :-- | :-- |
| `AWS_ASSIST_URL` | The AWS assist UI's address: the NLB URL a Deploy run prints (`AWS assist UI: http://<host>/`), or `http://127.0.0.1:8080` through `kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`. |
| `AWS_ASSIST_TOKEN` | The admin password: the UI's `ASSIST_UI_TOKEN`, which the deploy sets to `LITELLM_MASTER_KEY`. |

## Set up

```bash
pip install -r aws-assist-mcp/requirements.txt   # mcp==1.30.0
claude mcp add aws-assist \
  -e AWS_ASSIST_URL=http://127.0.0.1:8080 \
  -e AWS_ASSIST_TOKEN=<token> \
  -- python3 aws-assist-mcp/server.py
```

Run it from the repository root (or give the full path to `server.py`). Keep the token out of shell history and
shared configuration: it is the LiteLLM master key.

## Tools

| Tool | Calls | Returns |
| :-- | :-- | :-- |
| `cluster_graph(region=None)` | `GET /api/graph` | `{"regions": [{"region", "nodes": {kind: count}, "flagged": [{"id", "label", "flags"}], "errors"}]}`, one region when `region` is given |
| `search_notes(query, k=5)` | `GET /api/search` | `{"results": [{"chunk_id", "source", "text", ...}]}`, best first (k at most 20) |
| `list_learners()` | `GET /api/admin/learners` | `{"learners": [{"name", "disabled"}]}` |
| `create_learner(name)` | `POST /api/admin/learners` | `{"name", "token"}`: the token is shown only this once; give it to the learner |
| `learner_progress(name)` | `GET /api/progress?learner=` | `{"domains": [{"domain", "weight", "quiz_correct", "quiz_total", "topics_seen"}]}` |
| `reset_learner_token(name)` | `POST /api/admin/learners/<name>/token` | `{"name", "token", "disabled": false}`: the token is shown only this once; the old token stops working |

The learner and progress tools need the UI's history store (`DATABASE_URL`); without it they fail with
`503: history store unavailable`.

## Tests

`tests/test_aws_assist_mcp.py` runs every tool against the real aws-assist-ui handler on 127.0.0.1 with an in-memory
store and a fixed graph: `python -m pytest tests/test_aws_assist_mcp.py`.
