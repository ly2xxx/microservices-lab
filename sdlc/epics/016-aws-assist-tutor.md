# AWS assist tutor: status

Design: [`docs/aws-assist-tutor.md`](../../docs/aws-assist-tutor.md) · Base branch: `epic/aws-assist-tutor` (one pull request into `main` at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The module ships as an image | microservices-lab | 037-aws-assist-tutor-piece-1-ship | #284, #291 | #288 | merged |
| 2: Learners and their history store | microservices-lab | 038-aws-assist-tutor-piece-2-learners | #293, #297 | #302 | merged |
| 3: The tutor API | microservices-lab | 039-aws-assist-tutor-piece-3-tutor | #305, #312 | #310 | merged |
| 4: The tutor page | microservices-lab | 040-aws-assist-tutor-piece-4-tutor | #314, #322 | #319 | merged |
| 5: History survives a destroy | microservices-lab | 041-aws-assist-tutor-piece-5-history | #324, #329, #334, #337 | #330 | merged |
| 6: The aws-assist-mcp skeleton | microservices-lab | 042-aws-assist-tutor-piece-6-aws | #339 | #343 | merged |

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

Nothing: every piece is merged. The epic's pull request into `main` removes the `base:` line from `.github/workflows/sdlc.yml`; the user reviews and merges it.

## Deviations and follow-ups

- Piece 1 (feature 037): built (#285, #286, #287); the image was built and run for real in the build session.
  Deviations: the deploy step keeps `run: bash aws-assist-ui/deploy/up.sh` with the image in `env`; the Secret stays
  base64; kubectl argument order follows the existing tests; `up.sh` validates the image reference. Ollama's review
  found three weak tests (a `git show` on the approval tag, a stdout test that could not see Docker output, a loose
  env check), fixed in #289/#290 and re-verified (issue #291); the design now says tests never read git history.
  Whole suite: 897.
- Piece 2 (feature 038), first plan (issue #293): phases 1-2 built (#294, #295), checked against a real Postgres 17
  in Docker (which found the `''::int` policy error and the cross-conversation insert, both fixed). Its phase 3 adds
  `aws-assist` to NetworkPolicy `litellm-db` while freezing `tests/test_litellm_db.py`, which pins exactly one
  `namespaceSelector` there, so it cannot pass. The design now lists those pins and the rule that a phase updates the
  tests pinning what it changes; piece 2 is re-planned (`start: plan`) keeping the built code.
- Piece 2, re-plan (issue #297): built on the first build's code (#298, #299, #300, #301); verify, security scan and
  review passed (PR #302, merged). Every phase was also checked against a real Postgres 17 in Docker, and the built
  image ran against a `db.sh`-created database. Deviations: the Secret stays a stdin heredoc (base64); `up.sh` calls
  `db.sh` from the repository root; routing through `_handle`. Review notes, accepted: the policy's `NULLIF` differs
  from the spec text (required, in the design); `db.sh create` prints the URL (`up.sh` captures and never prints it);
  each deploy rotates the `aws_assist` password, as gco dev's databases do. Whole suite: 957.
- Piece 3 (feature 039): built (#306-#309); the 8 notes written from checked cluster facts; real checks: the app on
  Postgres with a local LiteLLM stand-in, and the image's `/app/corpus` (148 chunks). Deviations: a fuller system
  prompt (the validation rules), retrieval of the top 6 chunks with a fallback, 503 text kept, search `k` capped at 20,
  titles cut to 200, whitespace-only questions 400. Review found a 500 on a malformed conversation id, fixed in #311
  and re-verified (issue #312). Not testable here: how well the `summary` model follows the JSON schema. Whole
  suite: 1007.
- Piece 4 (feature 040): built (#315-#318); store methods checked on real Postgres, the page driven in Chromium as a
  learner and as the admin. Deviations: `/api/me` and the admin add route keep piece 2's shapes (the plan guessed
  others); `canExplain` accepts both; check options from `check.options`. Review follow-up #320/#321 (quiz route
  validates before storing; the check result names the option; the check heading always shows), re-verified (issue
  #322). Whole suite: 1042.
- Piece 5 (feature 041): built (#325-#328); the scripts were checked against a real Postgres 17 (a restore recreates
  the tables owned by `aws_assist` with row-level security; a truncated dump leaves the database empty) with a fake
  S3. Deviations: retention matches the bare names `aws s3 ls` prints; the backup script's header does not name
  `restore.sh` (the path guard). The build wait timed out after a worker restart (verify issue #329). Review
  follow-ups: a failed probe exits 1, seeds dated 2000, `--single-transaction`, README wording (#331-#333); S3 errors
  in restore exit 1, retention best effort (#335, #336); re-verified (issue #337). Accepted review note: a failed
  retention listing still exits 0 (the dump is uploaded; the next backup prunes). Whole suite: 1063.
- Piece 6 (feature 042): built (#340-#342); the server was also driven over real stdio by the `mcp` client against a
  running UI. Deviation: `/api/progress` always returns the four domains, so the progress tests record a quiz and
  expect four rows (zeros when empty), not a stubbed `progress`. Accepted review notes: the empty-list progress case
  cannot come from the API; an empty `error` text falls back to the HTTP reason. Whole suite: 1083.
