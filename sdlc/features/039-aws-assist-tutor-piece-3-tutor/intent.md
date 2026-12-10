<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-3@144223d -->
# Intent: AWS Assist Tutor Piece 3: Tutor API

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A learner preparing for SAA-C03 needs to ask questions in a conversation and get an answer they can trust, tied to curated notes, repository documentation, and this cluster's actual AWS resources. Without a tutor API, that guidance is manual, inconsistent, and cannot be reviewed or reused later. The cost is slower study, weaker exam preparation, and answers that are not validated against the learner's own conversation or the cluster evidence.

## Outcome
In `aws-assist-ui`, a learner can create a conversation, ask a question, and receive a validated `TutorAnswer` with citations, cluster evidence, Well-Architected guidance, an exam domain, and an optional check question. Answers are stored with their schema version and stay private to the learner; search is available from the curated corpus. The tutor API behaves predictably when the daily limit is reached, the model is unavailable, or storage is missing.

## Done when
- `aws-assist-ui/notes/` contains the eight named SAA-C03 notes, and corpus loading plus search return cited chunks from the approved notes, docs, and README paths while skipping missing files.
- `TutorAnswer` and its citation, evidence, and check-question shapes enforce the approved fields, domains, pillars, and limits; an answer validates only when its citations come from retrieved chunks and its node IDs come from the graph, with one retry and then `502` with nothing stored.
- Learner-only conversation routes create, list, and fetch conversations and post questions, returning stored answer JSON; another learner's conversation returns `404`, the admin receives `403`, and stored messages are returned oldest first.
- Search works for learners and the admin, the daily tutor limit returns `429`, an unreachable LiteLLM returns `502`, and a missing store returns `503`.
- Deployment provides the tutor environment settings, documents them in `docs/settings.md`, admits `aws-assist` to the LiteLLM NetworkPolicy, and includes the corpus files in the image context with the pinning tests updated.
- The existing tests still pass.

## Not in scope
- Embeddings or pgvector, ingesting AWS documentation, per-learner LiteLLM keys, TLS, and MCP tools that change the cluster.
- A tutor UI or front-end workflow beyond the API behavior described here.
- New GitHub secrets or variables, new runtime dependencies, or a web framework.

## Open questions
None; the approved design fixes the API routes, answer shape, validation behavior, limits, and deployment settings.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#done`
- `docs/aws-assist-tutor.md#piece-3`

