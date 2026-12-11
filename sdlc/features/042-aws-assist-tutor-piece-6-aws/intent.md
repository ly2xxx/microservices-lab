<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-6@61e9911 -->
# Intent: AWS assist MCP skeleton

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
An admin can use the AWS assist UI API and web pages, but no MCP interface lets an MCP client such as Claude Code or Claude Desktop use the cluster graph, notes, learners, and learner progress. This forces the admin to leave the MCP client and use separate tools, slowing the review and tutoring workflow. Piece 6 adds the minimal MCP server skeleton that closes this gap.

## Outcome
A new `aws-assist-mcp` component provides a stdio MCP server that the admin runs locally with `AWS_ASSIST_URL` and `AWS_ASSIST_TOKEN`, using the aws-assist-ui API as the admin. The server exposes exactly five tools: `cluster_graph`, `search_notes`, `list_learners`, `create_learner`, and `learner_progress`, returning the API’s data in the documented shapes. Its README explains setup and use, its dependency file pins `mcp==1.30.0`, the root dev requirements include it, and the root README’s AWS assist UI section points to it. It makes no AWS or Kubernetes calls of its own.

## Done when
- An MCP client can start the server on stdio with the two environment variables and sees exactly the five named tools.
- `cluster_graph` returns per-region node counts and flagged nodes, optionally limited to one region; `search_notes` returns the API’s results; `list_learners`, `create_learner`, and `learner_progress` return the admin data shapes from the design.
- Authentication uses HTTP Basic as user `admin` with the configured token; a wrong token, a missing environment variable, or an unreachable URL produces a clear error that never includes the token.
- The README and setup documentation describe the server, its tools, and the `claude mcp add aws-assist` command; the dependency and root README changes are present.
- Automated tests cover the five-tool listing and each tool against the real app handler with a `MemoryStore` and a fixed graph, plus the authentication and error cases.
- The existing tests still pass.

## Not in scope
- Any AWS or Kubernetes calls by the MCP server.
- MCP tools that change the cluster.
- Deploying the MCP server to the cluster or adding GitHub secrets or variables.
- TLS, embeddings or pgvector, ingesting AWS documentation, per-learner LiteLLM keys, or a web framework.

## Open questions
None; the approved design fixes the tool list, response shapes, authentication, documentation, and test coverage.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#done`
- `docs/aws-assist-tutor.md#piece-6`

