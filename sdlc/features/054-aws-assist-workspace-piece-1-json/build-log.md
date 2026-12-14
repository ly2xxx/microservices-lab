# Build log: 054-aws-assist-workspace-piece-1-json

## Phase 1: Shared JSON logging and image context

- Status: built. Files: `pod-inspector/jsonlog.py`, `aws-assist-ui/Dockerfile`, `.dockerignore`, `tests/test_aws_assist_ui_image.py`, `tests/test_aws_assist_workspace_1.py`.
- `jsonlog.setup(service)` puts one stdout handler with `JsonFormatter` on the root logger at INFO; `JsonFormatter` writes `ts`, `level`, `service`, `logger`, `msg` and any request/error fields; `new_request_id()`; `REQUEST_ID_RE`. The UI image copies it to `/app/jsonlog.py`; `.dockerignore` allows exactly that file.
- Verify: `python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context -v`: passed (the whole image test file: 14 passed with the new tests).
- Deviations: none.
