# AWS assist tutor: status

Design: [`docs/aws-assist-tutor.md`](../../docs/aws-assist-tutor.md) · Base branch: `epic/aws-assist-tutor` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The module ships as an image | microservices-lab | | | | planned |
| 2: Learners and their history store | microservices-lab | | | | planned |
| 3: The tutor API | microservices-lab | | | | planned |
| 4: The tutor page | microservices-lab | | | | planned |
| 5: History survives a destroy | microservices-lab | | | | planned |
| 6: The aws-assist-mcp skeleton | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: a RAG tutor in aws-assist-ui for junior developers preparing for SAA-C03; answers in one
  consistent Pydantic shape; each learner's conversation history in Postgres for future reference; a learner is the
  tenant; a built image with Pydantic; history kept across a destroy by an S3 dump and restore; corpus v1 = repo
  docs, the live graph and curated notes (AWS docs later); a skeleton admin MCP module if there is capacity. As
  before, the user merges only the final epic pull request.
- Made here: retrieval is in-memory BM25 over the corpus baked into the image (a few hundred chunks; no Postgres
  full-text search or embeddings yet); learners get app-issued tokens (SHA-256 stored) and log in with Basic auth,
  the admin keeps the master-key login; the tutor calls LiteLLM's existing `summary` alias with the master key and
  the learner in the `user` field (no new model alias or variable); the history lives in a new `aws_assist`
  database in the LiteLLM Postgres (the gco dev pattern) with row-level security per learner; backups go to the
  existing `S3_BUCKET` under `aws-assist-backups/`; a failed backup warns and the destroy continues (a stuck
  destroy keeps billing); a daily limit of 50 questions per learner; the tutor and history need LiteLLM, the
  diagram does not; the MCP server runs on the admin's machine over stdio and talks only to the aws-assist-ui API
  (no AWS or Kubernetes calls of its own), with read tools plus learner creation; the image is built in the deploy
  job into a new ECR repository `aws-assist-ui`.

## Next

Piece 1: open its `sdlc` issue with the design lines (rules, facts, piece-1).

## Deviations and follow-ups

None yet.
