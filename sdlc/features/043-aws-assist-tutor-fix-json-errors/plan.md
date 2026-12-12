<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor-fix.md#fix,docs/aws-assist-tutor-fix.md#facts-the-plan-must-not-guess@4ddafab -->
## Approach
Wrap the existing handler dispatch so every handled failure becomes the specified JSON class-name response while logging the full traceback, pass the existing `PostgresStore` connection calls a 10-second timeout, stamp the Deployment pod template with a Secret-derived SHA-256 annotation from `up.sh`, and document the resulting error/restart behaviour in the README. Existing routes, successful responses, and the no-`DATABASE_URL` 503 path stay untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A `psycopg` error from the history store produces a 503 JSON body `{"error": "history store error: <Class>"}`; the full traceback goes to the pod log; the original exception message does not appear in the response; the existing no-`DATABASE_URL` 503 stays unchanged. | 1, 2, 3 | Phase 1 |
| An unexpected exception during a handled request produces a 500 JSON body `{"error": "internal error: <Class>"}`; the traceback is logged; the exception message does not appear in the response; if a response has already started, only the traceback is logged and no second response is attempted. | 4, 5, 6 | Phase 1 |
| An unreachable Postgres database fails within 10 seconds instead of hanging the request. | 7 | Phase 2 |
| The applied Deployment's pod template has an `aws-assist-ui/secret-sha256` annotation of 64 hex characters with no `__SECRET_SHA256__` placeholder; different token/database URL inputs produce different hashes, identical runs produce the same hash, and the raw token never appears in the annotation. | 9, 10, 11, 12, 13 | Phase 3 |
| `aws-assist-ui/README.md` has a `## Troubleshooting` section explaining the 503/500 class-name errors, the `kubectl logs -n aws-assist deploy/aws-assist-ui` command, and that a redeploy restarts the pod when the Secret changes. | 14 | Phase 4 |
| The existing tests still pass. | 8, 15 | Phase 4 (final whole-suite verification) |

## Phase 1: JSON error dispatch

<!-- phase: 1 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_history.py -->

**Goal:** A handled request that raises now returns the specified JSON class-name error, logs the full traceback, and leaves the no-database 503 unchanged.

**Changes:**
- `aws-assist-ui/app.py`: add top-level `import psycopg` and `import traceback`.
- `aws-assist-ui/app.py`: in `Handler`, add class attribute `_started = False`.
- `aws-assist-ui/app.py`: change `Handler.__getattr__(self, name: str)` to return `lambda: self._dispatch(name[3:])`.
- `aws-assist-ui/app.py`: add `Handler._dispatch(self, method: str) -> None` exactly:
  ```python
  def _dispatch(self, method: str) -> None:
      try:
          self._handle(method)
      except psycopg.Error as exc:
          traceback.print_exc()
          if not self._started:
              self._send(503, {"error": f"history store error: {type(exc).__name__}"})
      except Exception as exc:
          traceback.print_exc()
          if not self._started:
              self._send(500, {"error": f"internal error: {type(exc).__name__}"})
  ```
  Do not re-raise and do not put `str(exc)` in the payload.
- `aws-assist-ui/app.py`: keep `Handler._send(self, status, payload, content_type=..., extra_headers=None)` signature unchanged, and set `self._started = True` immediately before `self.send_response(status)`.
- `tests/test_aws_assist_ui_errors.py`: create the file with imports `json`, `sys`, `Path`, `psycopg`, `pytest`, add `aws-assist-ui` to `sys.path` using `Path(__file__).resolve().parents[1] / "aws-assist-ui"`, import `app` and `import store as store_module`, and import `_call`, `_create`, `_json`, `_settings`, `server` from `tests.test_aws_assist_ui_learners`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_history_store_psycopg_error_returns_503_class_only`: define `class PsycopgCreateStore(store_module.MemoryStore)` overriding `create_learner(self, name: str)` to raise `psycopg.OperationalError("boom-secret")`; start `base = server(_settings(), store=PsycopgCreateStore())`; call `result = _create(base, "alice")`; assert `result.status == 503`, `_json(result) == {"error": "history store error: OperationalError"}`, `"boom-secret" not in str(_json(result))`, and `capsys.readouterr().err` contains `"Traceback (most recent call last)"` and `"OperationalError"` and `"boom-secret"`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_history_store_no_database_503_unchanged`: start `base = server(_settings(), store=None)`; call `result = _create(base, "alice")`; assert `result.status == 503` and `_json(result) == {"error": "history store unavailable"}`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_unexpected_exception_returns_500_class_only`: define `class RuntimeCreateStore(store_module.MemoryStore)` overriding `create_learner(self, name: str)` to raise `RuntimeError("secret detail")`; start `base = server(_settings(), store=RuntimeCreateStore())`; call `result = _create(base, "alice")`; assert `result.status == 500`, `_json(result) == {"error": "internal error: RuntimeError"}`, `"secret detail" not in str(_json(result))`, and `capsys.readouterr().err` contains the traceback and `"secret detail"`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_dispatch_after_response_started_logs_only`: get `Handler = app.make_handler(_settings(), "<html>PAGE</html>")`; call `Handler._dispatch(fake, "GET")` on a fake object with `_started = True`, `_handle(self, method)` raising `RuntimeError("secret detail")`, and `_send(self, *args, **kwargs)` raising `AssertionError("second response attempted")`; assert the call does not raise, no second response is attempted, and `capsys.readouterr().err` contains the traceback and `"secret detail"`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_healthz_still_returns_ok`: start `base = server(_settings(), store=None)`; call `result = _call(base + "/healthz")`; assert `result.status == 200` and `_json(result) == {"status": "ok"}`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Postgres connect timeout

<!-- phase: 2 -->
<!-- targets: aws-assist-ui/store.py, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_store_messages.py, tests/test_aws_assist_ui_history.py -->

**Goal:** Both `PostgresStore` connection call sites pass a 10-second connect timeout.

**Changes:**
- `aws-assist-ui/store.py`: add module constant `CONNECT_TIMEOUT = 10`.
- `aws-assist-ui/store.py`: in `PostgresStore._apply_schema(self) -> None` and `PostgresStore._tx(self, learner_id: int | None, admin: bool)`, pass `connect_timeout=CONNECT_TIMEOUT` to each `psycopg.connect(...)` call. These are the only two `psycopg.connect` call sites in `PostgresStore`.
- `tests/test_aws_assist_ui_errors.py`: extend imports with `pytest` usage already present and add the following local fakes inside the new test or as module-level classes:
  ```python
  class FakeCursor:
      def execute(self, *args, **kwargs): return None
      def fetchone(self): return None
      def fetchall(self): return []
      def __enter__(self): return self
      def __exit__(self, *exc): return False

  class FakeConnection:
      def cursor(self, *args, **kwargs): return FakeCursor()
      def execute(self, *args, **kwargs): return FakeCursor()
      def commit(self): pass
      def rollback(self): pass
      def close(self): pass
      def __enter__(self): return self
      def __exit__(self, *exc): return False
  ```

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_postgres_store_connect_timeout_constant_is_ten`: assert `store_module.CONNECT_TIMEOUT == 10`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_postgres_store_connect_calls_use_ten_second_timeout(monkeypatch)`: record calls in `calls: list[tuple[str, dict]] = []`; define `def fake_connect(url, **kwargs): calls.append((url, kwargs)); return FakeConnection()`; `monkeypatch.setattr(store_module.psycopg, "connect", fake_connect)`; construct `store = store_module.PostgresStore("postgresql://example/db")`; enter `with store._tx(None, True): pass`; assert `len(calls) == 2` and every recorded `kwargs["connect_timeout"] == 10`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Secret SHA annotation and restart trigger

<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/aws-assist-ui.yaml, aws-assist-ui/deploy/up.sh, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py, tests/test_aws_assist_ui_up_restore.py -->

**Goal:** A normal `up.sh` run applies a Deployment whose pod template carries a deterministic 64-hex Secret hash and never prints that hash.

**Changes:**
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: under `spec.template.metadata`, add:
  ```yaml
      annotations:
        aws-assist-ui/secret-sha256: "__SECRET_SHA256__"
  ```
  Place it beside the existing `labels:` block under `spec.template.metadata`.
- `aws-assist-ui/deploy/up.sh`: immediately after `database_url_b64` is computed, add:
  ```bash
  secret_sha256="$(printf '%s\n%s' "$token_b64" "$database_url_b64" | sha256sum | cut -c1-64)"
  ```
- `aws-assist-ui/deploy/up.sh`: extend the existing `sed` invocation with `-e "s|__SECRET_SHA256__|${secret_sha256}|g"`.
- `aws-assist-ui/deploy/up.sh`: do not add any `echo`, `printf`, or other output containing `secret_sha256`.
- `tests/test_aws_assist_ui_errors.py`: extend imports with `os`, `re`, `shutil`, `subprocess`, and `from tests.test_aws_assist_ui_deploy import _up, _stdin_docs`.
- `tests/test_aws_assist_ui_errors.py`: add helper `_secret_sha_from_docs(text: str) -> str` that splits on `"\n---\n"`, finds the document containing `kind: Deployment` and `name: aws-assist-ui`, finds the line whose stripped form starts with `aws-assist-ui/secret-sha256:`, and returns the value with surrounding quotes stripped; raise `AssertionError` if absent.
- `tests/test_aws_assist_ui_errors.py`: add helper `_run_up_with_stub_db(tmp_path: Path, token: str, database_url: str) -> str` that copies `aws-assist-ui/deploy/up.sh` and `aws-assist-ui/deploy/aws-assist-ui.yaml` into `tmp_path/aws-assist-ui/deploy/`, writes a stub `db.sh` that prints `"$STUB_DATABASE_URL"`, writes an executable fake `kubectl` into `tmp_path/bin/kubectl` that appends stdin to `tmp_path/record` only for `apply` and exits 0 for `get namespace`, `get statefulset`, `apply`, `delete`, and `rollout status`, runs `bash aws-assist-ui/deploy/up.sh` with `cwd=tmp_path` and env `PATH=tmp_path/bin:<existing PATH>`, `AWS_ASSIST_UI_IMAGE=image:tag`, `AWS_ASSIST_UI_TOKEN=token`, `DEPLOY_PROFILE=production`, `STUB_DATABASE_URL=database_url`, asserts return code 0, and returns `(tmp_path / "record").read_text()`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_up_stamps_secret_sha256_annotation(tmp_path)`: run `proc, record = _up(tmp_path, {"AWS_ASSIST_UI_IMAGE": "image:tag", "AWS_ASSIST_UI_TOKEN": "token-one", "DEPLOY_PROFILE": "production"})`; assert `proc.returncode == 0`; compute `value = _secret_sha_from_docs("\n---\n".join(_stdin_docs(record)))`; assert `re.fullmatch(r"[0-9a-f]{64}", value)`, `"__SECRET_SHA256__" not in value`, `"token-one" not in value`, `value not in proc.stdout`, and `value not in proc.stderr`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_up_stamps_secret_sha256_with_empty_inputs(tmp_path)`: run the same `_up` call with `AWS_ASSIST_UI_TOKEN=""` and `DEPLOY_PROFILE="production"`; assert the applied Deployment annotation still matches `re.fullmatch(r"[0-9a-f]{64}", value)` and does not contain `"__SECRET_SHA256__"`.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_up_secret_sha256_is_stable_and_token_sensitive(tmp_path)`: run `_up` in three separate subdirectories; use token `"one"` for runs 1 and 3 and token `"two"` for run 2, all with the same image and `DEPLOY_PROFILE="production"`; assert hash 1 equals hash 3 and differs from hash 2.
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_up_secret_sha256_is_database_url_sensitive(tmp_path)`: call `_run_up_with_stub_db(tmp_path / "a", "same-token", "postgresql://one")` and `_run_up_with_stub_db(tmp_path / "b", "same-token", "postgresql://two")`; assert the two `_secret_sha_from_docs` values differ.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Troubleshooting documentation

<!-- phase: 4 -->
<!-- targets: aws-assist-ui/README.md, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/deploy/aws-assist-ui.yaml, aws-assist-ui/deploy/up.sh, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_deploy.py -->

**Goal:** The README tells an operator how to find the traceback and why a Secret change restarts the pod.

**Changes:**
- `aws-assist-ui/README.md`: add a `## Troubleshooting` section containing text that says a `503` with `{"error": "history store error: <Class>"}` or a `500` with `{"error": "internal error: <Class>"}` means the full traceback is in the pod log; include the exact command:
  ```bash
  kubectl logs -n aws-assist deploy/aws-assist-ui
  ```
  and state that a redeploy restarts the pod when the Secret changes.
- `tests/test_aws_assist_ui_errors.py`: add a test reading `Path(__file__).resolve().parents[1] / "aws-assist-ui/README.md"`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_errors.py`, test `test_readme_has_troubleshooting_section`: read `aws-assist-ui/README.md`; assert it contains `"## Troubleshooting"`; split on that heading; assert the section contains `"history store error: <Class>"`, `"internal error: <Class>"`, `"kubectl logs -n aws-assist deploy/aws-assist-ui"`, and the phrase that a redeploy restarts the pod when the Secret changes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `_started` must be set before `send_response`; if it is set after, an exception during response start would attempt a second response. Phase 1's `test_dispatch_after_response_started_logs_only` catches this.
- `traceback.print_exc()` writes to stderr, not the response; if the implementation logs with `print(exc)` instead, Phase 1's `capsys` assertions fail.
- The fake `psycopg.connect` in Phase 2 must implement enough connection/cursor methods for `_apply_schema` and `_tx`; if `PostgresStore` uses another connection method, Phase 2's timeout test fails and the plan needs the exact method added.
- The temporary `db.sh`/fake `kubectl` copy in Phase 3 must preserve the relative path `aws-assist-ui/deploy/up.sh` and feed the same heredoc streams; if `up.sh` changes its invocation shape, Phase 3's database-URL sensitivity test catches it.
- Existing deploy tests pin `image: __IMAGE__` and region replacement; Phase 3 must not alter those replacements, and the final suite catches any regression.
- The README test is intentionally text-sensitive; Phase 4 must include the exact phrase and command, or the test fails.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/043-aws-assist-tutor-fix-json-errors/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/043-aws-assist-tutor-fix-json-errors`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

