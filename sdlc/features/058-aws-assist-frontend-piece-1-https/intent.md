<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#piece-1@6bcbc36 -->
# Intent: AWS assist UI public only over HTTPS

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Anyone using the AWS assist UI outside the cluster can currently reach it through an internet-facing load balancer over plain HTTP, behind the LiteLLM master key. That exposes session credentials and traffic to interception and allows an unsafe public deployment. Operators also lack a clear, consistent HTTPS-or-port-forward path, so the UI is either insecure or unavailable.

## Outcome
The AWS assist UI is public only over HTTPS through a certificate-backed load balancer. Without a certificate, no public load balancer exists and the UI is reached by port-forward. When exposed over HTTPS, its session cookie is Secure. The deployment, documentation, and tests in the `aws-assist-ui` area reflect this rule.

## Done when
- A dev deployment with a token and a valid ACM certificate ARN creates the public HTTPS service on port 443 and prints an `https://<host>/` URL.
- A dev deployment with a token but no certificate ARN creates no public load balancer, prints the port-forward fallback, and warns that there is no public URL without HTTPS instead of the old plain-HTTP warning.
- An invalid certificate ARN is rejected with exit status 2 without echoing the value, and a production deployment never creates the public load balancer.
- The rendered public service and manifest carry the approved TLS and certificate values; the secure-cookie setting is enabled only with a certificate; and login/logout cookies are Secure only when that setting is enabled.
- The deploy workflow passes the certificate ARN, the settings documentation has its row, the READMEs describe HTTPS with an ACM certificate and DNS CNAME plus the port-forward fallback, and the named existing tests are updated with new HTTPS and cookie tests.
- The existing tests still pass.

## Not in scope
- The pod inspector's and LiteLLM console's exposure.
- Multi-replica deploys.
- The later AWS assist frontend pieces: account roles/page sessions, the TypeScript page and build, and the survey-sheet look and feel.
- A bundler or framework, web fonts, and new Python dependencies.
- Automated ACM certificate issuance or DNS record creation.

## Open questions
- The certificate's DNS name, issuance, and CNAME to the load balancer are left to the operator; assumed they provide a valid ACM certificate and create the DNS record described in the docs.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#piece-1`

