<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#piece-1@e0b7fb6 -->
## Summary
The AWS assist UI is made public only through an ACM-backed HTTPS load balancer; without a certificate, no public load balancer is created and the UI is reached through the existing port-forward fallback. Session cookies become `Secure` only when `ASSIST_UI_SECURE_COOKIE=1`, and the deploy workflow, docs, and tests are updated for the certificate ARN and HTTPS-only rule.

## Behaviour
1. Given a dev profile with a token and a non-empty `AWS_ASSIST_UI_CERT_ARN` matching `^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$`, when `aws-assist-ui/deploy/up.sh` runs with fake `kubectl`, then it applies the rendered public manifest via `kubectl apply -f -`, substitutes the ARN for `__CERT_ARN__`, and prints `AWS assist UI: https://<host>/`.
2. Given a dev profile with a token and a valid certificate ARN, when the public Service is rendered, then Service `aws-assist-ui-public` has port name `https`, `port: 443`, `targetPort: 8080`, and the three TLS annotations `service.beta.kubernetes.io/aws-load-balancer-ssl-cert` set to the ARN, `service.beta.kubernetes.io/aws-load-balancer-ssl-ports: "443"`, and `service.beta.kubernetes.io/aws-load-balancer-ssl-negotiation-policy: ELBSecurityPolicy-TLS13-1-2-2021-06`.
3. Given a dev profile with a token and a valid certificate ARN, when `aws-assist-ui.yaml` is rendered, then Deployment `aws-assist-ui` has container env `ASSIST_UI_SECURE_COOKIE` with value `1`.
4. Given a dev profile with a token and an unset or empty certificate ARN, when `aws-assist-ui.yaml` is rendered, then Deployment `aws-assist-ui` has container env `ASSIST_UI_SECURE_COOKIE` with value `0`.
5. Given a dev profile with a token and an unset or empty certificate ARN, when `aws-assist-ui/deploy/up.sh` runs, then no public manifest is applied, Service `aws-assist-ui-public` is deleted, the port-forward fallback is printed, and the output contains `::warning title=AWS assist UI is not public::` with `no public URL without HTTPS`, while the old plain-HTTP warning is not printed.
6. Given a dev profile without a token and with a valid, unset, or empty certificate ARN, when `aws-assist-ui/deploy/up.sh` runs, then no public manifest is applied, Service `aws-assist-ui-public` is deleted, and the port-forward fallback is printed.
7. Given a production profile with a valid, unset, or empty certificate ARN, when `aws-assist-ui/deploy/up.sh` runs, then no public manifest is applied, Service `aws-assist-ui-public` is deleted, and the port-forward fallback is printed.
8. Given a non-empty `AWS_ASSIST_UI_CERT_ARN` that does not match `^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$`, when `aws-assist-ui/deploy/up.sh` runs, then it exits with status `2`, does not apply the public manifest, and neither stdout nor stderr contains the ARN value.
9. Given `ASSIST_UI_SECURE_COOKIE=1`, when login succeeds, then the `Set-Cookie` for `aws_assist_session` includes `Secure` and retains `HttpOnly`, `SameSite=Strict`, `Path=/`, and `Max-Age=43200`.
10. Given `ASSIST_UI_SECURE_COOKIE` is unset or not `1`, when login succeeds, then the `Set-Cookie` for `aws_assist_session` does not include `Secure` and retains `HttpOnly`, `SameSite=Strict`, `Path=/`, and `Max-Age=43200`.
11. Given `ASSIST_UI_SECURE_COOKIE=1`, when logout clears the session, then the clearing `Set-Cookie` for `aws_assist_session` includes `Secure`; given the setting is unset or not `1`, the clearing cookie does not include `Secure`.
12. Given `.github/workflows/deploy.yaml`, when inspected, then the Deploy AWS assist UI step passes env `AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}`.
13. Given `docs/settings.md`, when inspected, then it contains a settings row named `AWS_ASSIST_UI_CERT_ARN`.
14. Given `README.md`'s AWS assist paragraph and `aws-assist-ui/README.md`'s Plain HTTP note, when inspected, then they describe HTTPS with an ACM certificate and a DNS CNAME to the load balancer plus the port-forward fallback, and the old plain-HTTP caveat is not present.
15. Given the offline test suite, when `python -m pytest -q` runs, then all existing tests pass and `tests/test_aws_assist_frontend_1.py` covers fake-kubectl valid-ARN, no-ARN, invalid-ARN, and production runs, rendered Service/manifest TLS and cookie values, and cookie flags with and without `ASSIST_UI_SECURE_COOKIE=1`, with the named existing tests updated to the HTTPS/TLS expectations.

## Interfaces
- **`aws-assist-ui/app.py`** — add `Settings.secure_cookie: bool = False`; `load_settings(env) -> Settings` reads `ASSIST_UI_SECURE_COOKIE` and sets `secure_cookie` to `True` only when the value is `"1"`, otherwise `False`. No new route or handler is added.
- **`aws-assist-ui/deploy/up.sh`** — add optional environment variable `AWS_ASSIST_UI_CERT_ARN` validated against `^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$`; substitute `__CERT_ARN__` in `public.yaml`; substitute `__SECURE_COOKIE__` in `aws-assist-ui.yaml` with `1` when the certificate ARN is present, otherwise `0`; print `AWS assist UI: https://<host>/` on the HTTPS path, and print `::warning title=AWS assist UI is not public::` for dev with a token but no certificate ARN.
- **`aws-assist-ui/deploy/public.yaml`** — Service `aws-assist-ui-public` gets port name `https`, `port: 443`, `targetPort: 8080`, and annotations `service.beta.kubernetes.io/aws-load-balancer-ssl-cert: __CERT_ARN__`, `service.beta.kubernetes.io/aws-load-balancer-ssl-ports: "443"`, `service.beta.kubernetes.io/aws-load-balancer-ssl-negotiation-policy: ELBSecurityPolicy-TLS13-1-2-2021-06`.
- **`aws-assist-ui/deploy/aws-assist-ui.yaml`** — Deployment `aws-assist-ui` container env adds `ASSIST_UI_SECURE_COOKIE` with value `__SECURE_COOKIE__`.
- **`.github/workflows/deploy.yaml`** — Deploy AWS assist UI step env adds `AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}`.
- **`docs/settings.md`** — add a settings row named `AWS_ASSIST_UI_CERT_ARN`.
- **`README.md`** — update the AWS assist paragraph to describe HTTPS with an ACM certificate and DNS CNAME to the load balancer plus the port-forward fallback.
- **`aws-assist-ui/README.md`** — replace the Plain HTTP note with the HTTPS-with-ACM-certificate, DNS-CNAME, and port-forward-fallback description.

## Out of scope
- The pod inspector's and LiteLLM console's exposure.
- Multi-replica deploys.
- Later AWS assist frontend pieces: account roles/page sessions, the TypeScript page and build, and the survey-sheet look and feel.
- A bundler or framework, web fonts, and new Python dependencies.
- Automated ACM certificate issuance or DNS record creation.
- Changes to `/api/me`, account roles, or login/session semantics beyond adding `Secure` to the session cookie when `ASSIST_UI_SECURE_COOKIE=1`.

## Open questions
- The certificate's DNS name, issuance, and CNAME to the load balancer are operator-managed; assumed the operator supplies a valid ACM certificate ARN and creates the DNS record described in the docs.
- The full warning text after `::warning title=AWS assist UI is not public::` and the exact port-forward line are not quoted; assumed the warning contains `no public URL without HTTPS` and the existing port-forward fallback line is retained.
- Whether a non-empty invalid certificate ARN must also exit `2` in production/no-token profiles; assumed validation applies whenever the value is non-empty, before any public Service apply, while valid or empty production still creates no public Service.
