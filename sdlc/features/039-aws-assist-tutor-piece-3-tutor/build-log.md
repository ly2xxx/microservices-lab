# Build log: 039-aws-assist-tutor-piece-3-tutor

## Phase 1: Curated notes and corpus search

- Files: `aws-assist-ui/notes/*.md` (8), `aws-assist-ui/corpus.py`, `tests/test_aws_assist_ui_corpus.py` (PR #306).
- Verify: `python -m pytest tests/test_aws_assist_ui_corpus.py -v` — passed (7). Whole suite: 964.
- Deviations: none in shape (the plan's titles, domains and headings). The notes' claims about this cluster were
  checked against the code (network, node group, IAM roles and the node role's ECR policy, ECR lifecycles, the gp3
  volume, sweeps, cost audit). Extra tests: the repository corpus loads, and a real-corpus search finds the note.

## Phase 2: Tutor models and message listing

- Files: `aws-assist-ui/models.py`, `aws-assist-ui/store.py`, `tests/test_aws_assist_ui_tutor_models.py`,
  `tests/test_aws_assist_ui_store_messages.py` (PR #307).
- Verify: the plan's block — passed (16). Whole suite: 980.
- Deviations: none. `list_messages` also checked on a real Postgres 17 (owner gets both in order, another learner `[]`).

## Phase 3: Tutor pipeline and learner API routes

- Files: `aws-assist-ui/tutor.py`, `aws-assist-ui/app.py`, `tests/test_aws_assist_ui_tutor.py`,
  `tests/test_aws_assist_ui_tutor_routes.py` (PR #308).
- Verify: the plan's block — passed (108). Whole suite: 1001.
- Deviations: the system prompt starts with the plan's sentence and adds the rules the answer is validated against
  (cite only listed chunks, only graph node ids, domains, pillars, a check question in quiz mode); no-store 503 keeps
  piece 2's `history store unavailable`; retrieval searches `<title> <question>` and falls back to the Well-Architected
  and exam-domain chunks when nothing matches. Real check: the app on a real Postgres with a local HTTP stand-in for
  LiteLLM — the request carried `Bearer`, `model=summary`, `user=learner:alice`; the answer cited
  `load-balancing.md#elastic-load-balancing` and was stored as JSONB.

## Phase 4: Deployment, image context, docs, and network policy

- Files: `.dockerignore`, `aws-assist-ui/Dockerfile`, `aws-assist-ui/deploy/aws-assist-ui.yaml`, `docs/settings.md`,
  `litellm/deploy/litellm.yaml`, `tests/test_aws_assist_ui_tutor_deploy.py`, `tests/test_aws_assist_ui_deploy.py`,
  `tests/test_aws_assist_ui_image.py`, `tests/test_litellm_gateway.py` (PR #309).
- Verify: the plan's block — passed (100). Whole suite: 1005.
- Deviations: there is no `test_settings_doc_rows_and_allowed_users` in `test_aws_assist_ui_deploy.py`; the settings
  rows are checked by `test_settings_doc_has_tutor_rows` (aws-assist-ui rows only: gco dev has its own
  `LITELLM_API_KEY`). Real check: the built image's corpus is `/app/corpus`, 148 chunks.
- Review follow-up (PR #311): a malformed 36-character conversation id raised in `uuid.UUID` (500); it is now 404
  (`test_malformed_conversation_id_returns_404`, which fails on the old code). The search cap `k <= 20` is the named
  `SEARCH_MAX` and pinned by `test_search_caps_k_at_twenty`. Whole suite: 1007.
- Not testable here: a real model answering through the cluster's LiteLLM (structured-output support of the
  `summary` model), the network policy in the cluster — closing checklist.
