<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#piece-1@17b38dc -->
## Approach
Make the smallest change: add a `secure_cookie` setting and append `; Secure` to the existing login/logout session cookie only when `ASSIST_UI_SECURE_COOKIE=1`; change `up.sh` and the two manifests so a public load balancer exists only for dev + token + valid ACM ARN, using port 443 and TLS annotations, with port-forward fallback otherwise; then pass the ARN through the deploy workflow, document the HTTPS/CNAME and fallback path, and update only the named pinned tests plus new frontend piece tests.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A dev deployment with a token and a valid ACM certificate ARN creates the public HTTPS service on port 443 and prints an `https://<host>/` URL. | 1, 2 | 2 |
| A dev deployment with a token but no certificate ARN creates no public load balancer, prints the port-forward fallback, and warns that there is no public URL without HTTPS instead of the old plain-HTTP warning. | 4, 5, 6 | 2 |
| An invalid certificate ARN is rejected with exit status 2 without echoing the value, and a production deployment never creates the public load balancer. | 7, 8 | 2 |
| The rendered public service and manifest carry the approved TLS and certificate values; the secure-cookie setting is enabled only with a certificate; and login/logout cookies are Secure only when that setting is enabled. | 2, 3, 4, 9, 10, 11 | 1, 2 |
| The deploy workflow passes the certificate ARN, the settings documentation has its row, the READMEs describe HTTPS with an ACM certificate and DNS CNAME plus the port-forward fallback, and the named existing tests are updated with new HTTPS and cookie tests. | 9, 10, 11, 12, 13, 14, 15 | 1, 2, 3 |
| The existing tests still pass. | 15 | 1–3 (final whole-suite gate) |

## Phase 1: Secure session cookie setting
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_frontend_1.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_accounts_4.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py, tests/test_settings_doc.py -->

**Goal:** Login and logout set `Secure` on `aws_assist_session` only when `ASSIST_UI_SECURE_COOKIE=1`, and `Settings` exposes `secure_cookie`.

**Changes:**
- `aws-assist-ui/app.py`: add `secure_cookie: bool = False` as a `Settings` field with a default so existing constructions remain valid. In `load_settings(env) -> Settings`, set `secure_cookie=env.get("ASSIST_UI_SECURE_COOKIE") == "1"` and pass it to the returned `Settings`. In both places inside `make_handler()` where `Set-Cookie` is emitted for `aws_assist_session` (login success and logout clear), preserve the existing cookie string and existing `Max-Age`, then append exactly `"; Secure"` only when `settings.secure_cookie` is true. Do not add routes or change session semantics.
- `tests/test_aws_assist_frontend_1.py`: create the new test file by copying the existing import method, `_request`, `_login`, and `server` fixture pattern from `tests/test_aws_assist_accounts_3.py`; keep the same login/logout route paths and token behavior. Add tests named with the `test_cookie_` prefix so this phase’s Verify filter selects only them.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_cookie_load_settings_reads_only_1`: call `load_settings({"ASSIST_UI_SECURE_COOKIE": "1"})` and assert `settings.secure_cookie is True`; call it with `{}`, `{"ASSIST_UI_SECURE_COOKIE": "0"}`, and `{"ASSIST_UI_SECURE_COOKIE": "true"}` and assert `settings.secure_cookie is False`.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_cookie_login_secure_only_when_setting_is_1`: parametrize `("1", True)`, `("0", False)`, `(None, False)`, `("true", False)`; start the copied `server` fixture with `AWS_ASSIST_UI_TOKEN="tok"` plus that setting; POST the successful admin login; assert status `200`, assert the `Set-Cookie` for `aws_assist_session` includes `; Secure` exactly when expected, and always retains `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age=43200`. Teardown: `server.shutdown()`, `server.server_close()`, join the daemon thread.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_cookie_logout_secure_only_when_setting_is_1`: same parametrization; log in, then POST logout with the session cookie; assert the clearing `Set-Cookie` for `aws_assist_session` includes `; Secure` exactly when expected, retains `HttpOnly`, `SameSite=Strict`, and `Path=/`, and does not raise on logout without a session. Teardown as above.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_1.py -v -k "test_cookie_"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: HTTPS-only public manifests and deploy script
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/public.yaml, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_frontend_1.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py -->
<!-- frozen: aws-assist-ui/app.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_accounts_4.py, tests/test_settings_doc.py, .github/workflows/deploy.yaml, docs/settings.md, README.md, aws-assist-ui/README.md -->

**Goal:** The public Service is applied only for dev + token + valid certificate over HTTPS port 443, and the rendered manifests carry TLS and secure-cookie values.

**Changes:**
- `aws-assist-ui/deploy/public.yaml`: keep the existing non-TLS annotations exactly as they are, then add these three annotations to Service `aws-assist-ui-public`: `service.beta.kubernetes.io/aws-load-balancer-ssl-cert: __CERT_ARN__`, `service.beta.kubernetes.io/aws-load-balancer-ssl-ports: "443"`, and `service.beta.kubernetes.io/aws-load-balancer-ssl-negotiation-policy: ELBSecurityPolicy-TLS13-1-2-2021-06`. Change the Service port entry to `name: https`, `port: 443`, and `targetPort: 8080`; preserve the existing protocol and selector.
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: in Deployment `aws-assist-ui`, container `env:`, add `- name: ASSIST_UI_SECURE_COOKIE` with `value: "__SECURE_COOKIE__"`, matching the existing env-entry indentation. Preserve all other env entries.
- `aws-assist-ui/deploy/up.sh`: preserve existing profile/token variables and port-forward fallback line. Add `CERT_ARN="${AWS_ASSIST_UI_CERT_ARN:-}"`. Before any `kubectl` call, validate a non-empty value with: `if [[ -n "$CERT_ARN" && ! "$CERT_ARN" =~ ^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$ ]]; then echo "AWS assist UI: invalid AWS_ASSIST_UI_CERT_ARN" >&2; exit 2; fi`. Never print `$CERT_ARN` or enable `set -x`. Set `SECURE_COOKIE=0`; set it to `1` when `CERT_ARN` is non-empty. Render and apply `aws-assist-ui.yaml` with `sed "s|__SECURE_COOKIE__|${SECURE_COOKIE}|g" "${SCRIPT_DIR}/aws-assist-ui.yaml" | kubectl apply -f -`, using the script directory containing `up.sh`. Apply the public Service only when the profile is dev, the token is non-empty, and `CERT_ARN` is non-empty: `sed "s|__CERT_ARN__|${CERT_ARN}|g" "${SCRIPT_DIR}/public.yaml" | kubectl apply -f -`. Keep the existing host discovery/timeout/poll behavior unchanged and print `AWS assist UI: https://${HOST}/`. Otherwise run `kubectl delete service aws-assist-ui-public --ignore-not-found`, print the unchanged existing port-forward fallback line, and only for dev + token + no certificate print exactly `::warning title=AWS assist UI is not public::AWS assist UI has no public URL without HTTPS; use port-forward instead`. Delete the old plain-HTTP warning branch entirely.
- `tests/test_aws_assist_ui_deploy.py`: update only the named tests. In `test_aws_assist_ui_public_service`, expected annotations are the existing pod-inspector annotations plus the three TLS keys, and the Service port is `https` `443` to `8080`. In `test_aws_assist_ui_up_public_prints_url`, `test_aws_assist_ui_up_public_timeout`, and `test_aws_assist_ui_up_public_poll_reads_sixty_times_without_a_last_sleep`, set `AWS_ASSIST_UI_CERT_ARN="arn:aws:acm:eu-west-1:123456789012:certificate/abc-123"` and expect `kubectl apply -f -` plus an `https://` URL. Keep the poll count/no-last-sleep assertion intact.
- `tests/test_aws_assist_ui_up_image.py`: update `test_dev_profile_with_token_applies_public_and_prints_url` to set the same valid ARN, expect public `apply -f -`, and expect `https://`.
- `tests/test_aws_assist_frontend_1.py`: extend with the fake-kubectl deploy/render tests below; do not rename or remove the phase 1 `test_cookie_` tests.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_with_valid_cert_applies_public_https_and_prints_url`: create an executable fake `kubectl` in `tmp_path/bin`, prepend it to `PATH`, and log each invocation as JSON with `args` and `stdin`. The fake prints `a1b2.elb.amazonaws.com` for Service `aws-assist-ui-public` host lookups and exits `0` otherwise. Run `up.sh` with the existing dev-profile and token environment variables and `AWS_ASSIST_UI_CERT_ARN="arn:aws:acm:eu-west-1:123456789012:certificate/abc-123"`. Assert exit `0`, a public apply record with args `["apply", "-f", "-"]` whose stdin contains `aws-assist-ui-public`, the ARN, `port: 443`, and no `__CERT_ARN__`, and stdout contains `AWS assist UI: https://a1b2.elb.amazonaws.com/`.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_without_cert_deletes_public_prints_fallback_and_warns`: run the same dev+token environment without `AWS_ASSIST_UI_CERT_ARN`. Assert exit `0`; no apply record stdin contains `aws-assist-ui-public`; a delete record includes `aws-assist-ui-public`; stdout contains `::warning title=AWS assist UI is not public::`, `no public URL without HTTPS`, and `kubectl port-forward`; lowercased stdout does not contain `plain http`.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_rejects_invalid_cert_without_echoing`: run with `AWS_ASSIST_UI_CERT_ARN="sentinel-invalid-arn-12345"`. Assert return code `2`, no public apply record, and the combined stdout/stderr does not contain `sentinel-invalid-arn-12345`.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_production_never_applies_public`: parametrize production with the valid ARN and with `AWS_ASSIST_UI_CERT_ARN=""`. Assert no public apply, a delete of `aws-assist-ui-public`, and the port-forward fallback.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_no_token_never_applies_public`: run dev without a token and with the valid ARN. Assert no public apply, a delete of `aws-assist-ui-public`, and the port-forward fallback.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_public_manifest_has_https_tls_annotations`: read `aws-assist-ui/deploy/public.yaml`; assert Service `aws-assist-ui-public`, `name: https`, `port: 443`, `targetPort: 8080`, and the exact three TLS annotation lines from the spec.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_up_renders_secure_cookie_1_with_cert_and_0_without`: inspect the base-manifest apply record whose stdin contains `ASSIST_UI_SECURE_COOKIE`; assert valid-ARN run has `value: "1"` and no `__SECURE_COOKIE__`, and the no-ARN run has `value: "0"` and no `__SECURE_COOKIE__`.
- [ ] Updated `tests/test_aws_assist_ui_deploy.py` and `tests/test_aws_assist_ui_up_image.py` pass with the HTTPS/TLS expectations above.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_1.py tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_up_image.py -v -k "not test_cookie_"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Workflow, settings, and README documentation
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, docs/settings.md, README.md, aws-assist-ui/README.md, tests/test_aws_assist_frontend_1_docs.py, tests/test_aws_assist_accounts_4.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/public.yaml, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_frontend_1.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_3.py, tests/test_settings_doc.py -->

**Goal:** The deploy workflow passes the certificate ARN, settings and READMEs document HTTPS-only exposure with ACM/DNS CNAME and port-forward fallback, and the named README test pins the new text.

**Changes:**
- `.github/workflows/deploy.yaml`: in the existing `Deploy AWS assist UI` step’s `env:` block, keep `AWS_ASSIST_UI_TOKEN` and add exactly `AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}`.
- `docs/settings.md`: add one table row whose first cell is exactly `AWS_ASSIST_UI_CERT_ARN`; describe it as the ACM certificate ARN for the AWS assist UI public HTTPS load balancer, with empty/unset meaning no public service and port-forward fallback. Match the existing table column count and formatting.
- `README.md`: replace the AWS assist paragraph’s plain-HTTP description with text stating the AWS assist UI is public only over HTTPS, operators set `AWS_ASSIST_UI_CERT_ARN` to an ACM certificate ARN, the deploy script creates an internet-facing NLB on port 443 with that certificate and prints `https://<host>/`, the operator creates a DNS CNAME to the NLB hostname, and without a certificate no public load balancer is created so the UI is reached with `kubectl port-forward`.
- `aws-assist-ui/README.md`: remove the old `Plain HTTP` note and replace it with an `HTTPS (ACM certificate)` section containing the same HTTPS, ACM certificate, DNS CNAME, and port-forward fallback description.
- `tests/test_aws_assist_frontend_1_docs.py`: create this new test file for workflow/settings/README assertions.
- `tests/test_aws_assist_accounts_4.py`: update only `test_readme_documents_login_logout_basic_auth_and_plain_http_caveat`. Keep its login/logout/basic-auth assertions, remove the plain-HTTP-caveat assertion, and assert the root README AWS assist text contains `HTTPS`, `ACM certificate`, `CNAME`, and `port-forward`.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_1_docs.py`, `test_deploy_workflow_passes_cert_arn`: read `.github/workflows/deploy.yaml`; isolate the `Deploy AWS assist UI` step and assert it contains `AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}`.
- [ ] `tests/test_aws_assist_frontend_1_docs.py`, `test_settings_docs_has_cert_arn_row`: read `docs/settings.md`; assert a table row contains `AWS_ASSIST_UI_CERT_ARN`.
- [ ] `tests/test_aws_assist_frontend_1_docs.py`, `test_readmes_document_https_acm_cname_and_port_forward`: read `README.md` and `aws-assist-ui/README.md`; assert case-insensitively that both contain `https`, `acm`, `cname`, and `port-forward`; assert `aws-assist-ui/README.md` no longer contains `plain http`.
- [ ] Updated `tests/test_aws_assist_accounts_4.py::test_readme_documents_login_logout_basic_auth_and_plain_http_caveat` passes with the HTTPS assertions and without the removed plain-HTTP caveat.
- [ ] Existing `tests/test_settings_doc.py` passes unchanged with the new settings row.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_1_docs.py tests/test_aws_assist_accounts_4.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Cookie regressions: appending `Secure` in the wrong branch or changing existing flags could break login/logout. Phase 1’s new cookie tests plus the frozen account/app tests catch this.
- ARN leakage or wrong validation order: printing the ARN, enabling shell tracing, or validating after apply would violate the invalid-ARN contract. Phase 2’s invalid-ARN fake-kubectl test checks stdout/stderr and absence of a public apply.
- Public Service drift: changing existing non-TLS annotations, port name, or target port would break existing deploy expectations. Phase 2’s updated `test_aws_assist_ui_public_service` and new manifest test catch this.
- Fallback/warning drift: deleting the public Service only on some branches, or leaving the old plain-HTTP warning, would fail phase 2’s no-cert, production, and no-token fake-kubectl tests.
- Stale documentation pins: leaving the old README caveat or omitting settings/workflow values fails phase 3’s docs tests and the updated `test_readme_documents_login_logout_basic_auth_and_plain_http_caveat`.
- Final whole-suite regression: any named existing test not updated, or any new test collecting no tests, is caught by the final whole-suite gate.

## Open questions
- The spec does not quote the exact existing port-forward fallback line; the plan keeps it verbatim and tests only require it to contain `kubectl port-forward` and `aws-assist-ui`.
- The spec does not quote the full warning text; the plan uses `::warning title=AWS assist UI is not public::AWS assist UI has no public URL without HTTPS; use port-forward instead`, satisfying the required title and `no public URL without HTTPS` substring.
- Per the approved assumption, a non-empty invalid certificate ARN is rejected in every profile before any `kubectl` call; valid or empty production/no-token runs still delete the public Service and print the fallback.
- The ACM certificate and DNS CNAME remain operator-managed; no automated issuance or DNS creation is planned.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/058-aws-assist-frontend-piece-1-https/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/058-aws-assist-frontend-piece-1-https`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

