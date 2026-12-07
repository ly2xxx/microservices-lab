# Build log: 023-dev-console-piece-2-settings-reference

## Phase 1: Settings reference, links, and completeness test

- Files: `docs/settings.md`, `README.md`, `docs/litellm-console.md`, `tests/test_settings_doc.py` (PR #173).
- Verify: `python -m pytest tests/test_settings_doc.py -v` — passed (13); the whole suite passes (481).
- Deviations (the code wins over the plan's row text):
  - `FREE_TIER_ONLY` is read by the setup job's node-type preflight (`scripts/preflight-node-type.sh`), not by
    LiteLLM: `Used by` is `infrastructure, deploy`.
  - `LITELLM_OLLAMA_API_KEY` is `for the LiteLLM gateway` (the script exits without it), not optional.
  - `S3_AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX` have workflow defaults (`ap-east-1`, the tfstate bucket,
    `ai-agents-on-eks/`), so they are not required. `OLLAMA_HOST` defaults to blank (calls `https://ollama.com`).
  - Service environment also lists `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS`, `S3_REQUEST_TIMEOUT_MS` and
    the AWS keys s3-storage reads from Secret `s3-storage-secrets`: the completeness test found them in
    `kubernetes/deploy.yaml` (the design's Facts had missed them).
  - The table separator is `| :-- |` as the plan says, so the separator regex accepts one or more dashes (the plan's
    `-{3,}` never matched it).
  - `docs/litellm-console.md` links to `settings.md`: it sits next to `docs/settings.md`, so `docs/settings.md` would
    be a broken link on GitHub; the test accepts either and checks the target exists.
  - Extra test: the env scanner reads only `env:` blocks.
- Not testable here: nothing runtime; the page is documentation, checked against the code by the test.
