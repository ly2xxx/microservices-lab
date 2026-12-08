<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#piece-1@518c169 -->
## Approach
Implement the smallest complete slice: a standard-library AWS SigV4 client, the seven read-only inventory checks plus Cost Explorer rows and `run_audit`, the `/api/audit` route with a 3600 s cache and region validation, then the audit view in `index.html`; each phase ships with offline pytest coverage against loopback fake AWS servers. The owner’s PowerShell script copy cannot be planned because its exact bytes are not in the approved documents or facts; that portion is marked NOT COVERED and called out under Open questions rather than invented.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The pod-inspector page offers an AWS cost audit view with **Run audit** and **Refresh audit**, the Cost Explorer charge and one-hour cache note, the identity, a cost-by-service table (date columns plus total, sorted by total), yesterday by usage type (sorted by amount), and per-region check details; section errors show in place and values are written with `textContent`. | 1–10 | Phase 4 |
| Running the audit with available AWS credentials returns the approved report shape: identity, cost rows for the specified date windows, and per-region inventory for running EC2 instances, load balancers, Classic ELBs, available EBS volumes, elastic IPs, NAT gateways, and EKS clusters, with paging followed; a failing call fills that section's error and the rest of the report still renders, and no credential is logged or returned. | 21–33, 43 | Phase 2 |
| `/api/audit` and region settings behave as specified: the response includes `cached` and `age_seconds`, results cache for 3600 s, one run happens at a time, `refresh=1` forces a run and other refresh values return 400, no configured audit returns 503, login is required when a token is set, and `AUDIT_REGIONS` defaults to `eu-west-1` with the stated validation. | 34–42 | Phase 3 |
| The implementation stays read-only and standard-library-only on Python 3.9 or later, uses only the approved AWS calls, adds no dependency, image build, GitHub secret or variable, or deploy AWS keys in the pod. | 43–44 | Phases 1–4 |
| The owner's `scripts/aws-cost-audit.ps1` is copied byte-for-byte after two comment lines naming `pod-inspector/audit.py`, and pytest covers SigV4 `get-vanilla`, credentials, checks, paging, cost rows, error isolation, caching, refresh, 503, login, region parsing, page text, and the script copy. | 15–42, 45–46 | NOT COVERED |
| The existing tests still pass. | 46 | Final verification |

## Phase 1: AWS SigV4 client and credentials
<!-- phase: 1 -->
<!-- targets: pod-inspector/aws.py, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/app.py, pod-inspector/index.html, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py, scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml -->

**Goal:** An offline test proves signing, credential loading, endpoint override, timeouts, and AWS error parsing with no new dependency.

**Changes:**
- Create `pod-inspector/aws.py` using only the Python standard library: `dataclasses.dataclass`, `datetime.datetime`, `datetime.timezone`, `hashlib`, `hmac`, `http.client`, `json`, `time`, `urllib.parse`, `urllib.request`, `xml.etree.ElementTree as ET`, and `typing.Optional`.
- Define `@dataclass class Credentials` with exactly `access_key: str`, `secret_key: str`, `token: Optional[str]`, `expires: Optional[int]`.
- Define `class AwsError(Exception)` with `__init__(self, status: int, code: str, message: str) -> None`; store `status`, `code`, `message` and call `super().__init__(f"{status} {code}: {message}")`.
- Define `def load_credentials(env) -> Credentials`:
  - If `AWS_CONTAINER_CREDENTIALS_FULL_URI` is set, GET that URI with `urllib.request.urlopen(..., timeout=20)`.
  - If `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` is set, read the file as UTF-8, strip only a trailing newline, and send the result as the `Authorization` header; otherwise use `AWS_CONTAINER_AUTHORIZATION_TOKEN` when set.
  - Parse `AccessKeyId`, `SecretAccessKey`, `Token`, `Expiration` from the JSON answer; convert `Expiration` from `%Y-%m-%dT%H:%M:%SZ` to epoch seconds using `datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()`.
  - If Pod Identity is not configured, return `Credentials(env["AWS_ACCESS_KEY_ID"], env["AWS_SECRET_ACCESS_KEY"], env.get("AWS_SESSION_TOKEN"), None)` when both required env keys are present.
  - Raise `AwsError(0, "CredentialsError", "no AWS credentials")` when neither source exists; raise the same class for a malformed Pod Identity answer or incomplete env pair.
- Define `def sign(method: str, url: str, headers: dict, body: bytes, creds: Credentials, region: str, service: str, amz_date: str) -> dict` implementing AWS Signature Version 4:
  - Canonicalise the path with `urllib.parse.quote(path or "/", safe="/-_.~")`; sort query pairs by encoded name then value.
  - Signed headers are exactly `host;x-amz-date`, plus `x-amz-security-token` when `creds.token` is not `None`.
  - Return a copy of `headers` with `X-Amz-Date`, `Authorization`, and `X-Amz-Security-Token` when present.
  - Use `AWS4-HMAC-SHA256`, credential scope `amz_date[:8]/region/service/aws4_request`, and HMAC-SHA256 derivation.
- Define `class AwsClient`:
  - `def __init__(self, env) -> None`: store `env`, `self._endpoint = env.get("AWS_ENDPOINT_URL")`, `self._creds = None`, and no other state.
  - `def _credentials(self) -> Credentials`: reload `load_credentials(self.env)` when cached credentials are absent or when `expires is not None and expires - int(time.time()) < 300`.
  - `def _url(self, service: str, region: str, path: str) -> str`: if `self._endpoint` is set, return `self._endpoint.rstrip("/") + (path or "/")`; otherwise return `https://ce.us-east-1.amazonaws.com{path}` for service `ce`, and `https://{service}.{region}.amazonaws.com{path}` for every other service.
  - `def query(self, service: str, region: str, params: dict) -> "XML root"`: POST `urllib.parse.urlencode(params).encode()` with `Content-Type: application/x-www-form-urlencoded`, parse the answer with `ET.fromstring`.
  - `def json(self, service: str, region: str, target: str, body: dict) -> dict`: POST `json.dumps(body).encode()` with `Content-Type: application/x-amz-json-1.1` and `X-Amz-Target: target`.
  - `def rest(self, service: str, region: str, path: str) -> dict`: GET `path`, parse JSON.
  - All HTTP calls use `http.client.HTTPConnection` for `http://` and `http.client.HTTPSConnection` for `https://`, with `timeout=20`; close the connection in a `finally`.
- Define `def find_all(element, name) -> list`: return every descendant whose XML local name equals `name`, ignoring namespaces.
- Define `def text(element, name) -> str`: return the first descendant’s text with local name `name`, or `""` when absent.
- AWS error parsing: for XML answers with status >= 400, raise `AwsError(status, text(root, "Code"), text(root, "Message"))`; for JSON answers with status >= 400, raise `AwsError(status, obj.get("__type", ""), obj.get("message", ""))`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, `test_sign_get_vanilla`: proves spec 15. Calls `sign("GET", "https://example.amazonaws.com/", {}, b"", Credentials("AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", None, None), "us-east-1", "service", "20150830T123600Z")` and asserts the `Authorization` header contains `Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31`.
- [ ] `test_load_credentials_env`: proves spec 16. Sets env keys and asserts all credential fields, including optional session token.
- [ ] `test_load_credentials_pod_identity_token_file`: proves spec 17. Starts a loopback `ThreadingHTTPServer` fixture that records `Authorization` and returns `{"AccessKeyId":"AK","SecretAccessKey":"SK","Token":"TK","Expiration":"2030-01-01T00:00:00Z"}`; writes a token file; asserts the server saw the file text and the returned fields. Fixture teardown calls `server.shutdown()`, `server.server_close()`, and `thread.join(timeout=5)`.
- [ ] `test_load_credentials_pod_identity_token_env`: proves spec 18. Uses `AWS_CONTAINER_AUTHORIZATION_TOKEN` with no token file and asserts the server saw that value.
- [ ] `test_load_credentials_missing_raises`: proves spec 19. Empty env raises `AwsError`.
- [ ] `test_aws_client_reloads_near_expiry`: proves spec 20. Monkeypatches `aws.load_credentials` to return credentials with `expires = int(time.time()) + 100`; two `_credentials()` calls load twice. A second fake with `expires = int(time.time()) + 1000` loads once.
- [ ] `test_query_uses_standard_host` and `test_endpoint_override_replaces_host`: prove spec 11. The first monkeypatches `http.client.HTTPSConnection` and asserts host `ec2.eu-west-1.amazonaws.com`; the second starts a loopback server, sets `AWS_ENDPOINT_URL`, and asserts the request reaches that host for `query` and `rest`.
- [ ] `test_request_times_out_after_20_seconds`: proves spec 12. Monkeypatches `http.client.HTTPConnection` with a fake capturing `timeout` and asserts `20`.
- [ ] `test_xml_error_becomes_aws_error` and `test_json_error_becomes_aws_error`: prove specs 13–14. Assert `AwsError.status`, `.code`, and `.message` from `Code`/`Message` and `__type`/`message`.
- [ ] `test_find_all_and_text_ignore_namespaces`: proves XML helper behaviour used by later phases.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Audit checks and report assembly
<!-- phase: 2 -->
<!-- targets: pod-inspector/audit.py, tests/test_pod_inspector_aws.py -->
<!-- frozen: pod-inspector/aws.py, pod-inspector/app.py, pod-inspector/index.html, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py, scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml -->

**Goal:** Offline fake-AWS tests prove every inventory check, paging, Cost Explorer rows, date windows, and section-local error isolation.

**Changes:**
- Create `pod-inspector/audit.py` importing `aws` (same directory), `dataclasses.dataclass`, `datetime.date`, `datetime.datetime`, `datetime.timezone`, `datetime.timedelta`, `typing.Callable`, and `typing.Dict`.
- Define `@dataclass class Check` with exactly `id: str`, `title: str`, `run: Callable[[aws.AwsClient, str], list[dict[str, str]]]`.
- Add private helper `_children(element, name) -> list` returning only direct children whose XML local name equals `name`, ignoring namespaces. Use this instead of recursive `find_all` when selecting `item`, `member`, and `member` records.
- Add private helper `_next_token(root) -> str` returning `aws.text(root, "nextToken") or aws.text(root, "NextToken")`.
- Implement these check callables and list them in `CHECKS` in exactly this order:
  - `ec2_running`: `DescribeInstances`, `Version=2016-11-15`, filters `Filter.1.Name=instance-state-name`, `Filter.1.Value.1=running`; follow `NextToken`/`nextToken`; read `reservationSet/item/instancesSet/item`; return `id`, `type`, `name`, `launched`; `name` is the `tagSet/item` whose `key` is `Name`, else `""`.
  - `load_balancers`: `DescribeLoadBalancers`, `Version=2015-12-01`; follow `Marker`/`NextMarker`; read `LoadBalancers/member`; return `name`, `type`, `scheme`, `state`, `created` using `LoadBalancerName`, `Type`, `Scheme`, `State/Code`, `CreatedTime`.
  - `classic_elbs`: `DescribeLoadBalancers`, `Version=2012-06-01`; follow `Marker`/`NextMarker`; read `LoadBalancerDescriptions/member`; return `name`, `created`.
  - `ebs_available`: `DescribeVolumes`, `Version=2016-11-15`, filters `Filter.1.Name=status`, `Filter.1.Value.1=available`; follow `NextToken`/`nextToken`; read `volumeSet/item`; return `id`, `size_gib`, `type`, `created`.
  - `elastic_ips`: `DescribeAddresses`, `Version=2016-11-15`; read `addressesSet/item`; return `ip`, `allocation`, `idle`; `idle` is `"yes"` when `associationId` is absent, otherwise `"no"`.
  - `nat_gateways`: `DescribeNatGateways`, `Version=2016-11-15`, filters `Filter.1.Name=state`, `Filter.1.Value.1=available`, `Filter.1.Value.2=pending`; follow `NextToken`/`nextToken`; read `natGatewaySet/item`; return `id`, `state`, `vpc`.
  - `eks_clusters`: `rest("eks", region, "/clusters")`; follow a non-empty `nextToken` by calling `/clusters?nextToken=<urlencoded>`; return `{"name": name}` for every entry in `clusters`.
- Set the check titles to: `Running EC2 instances`, `Load balancers`, `Classic ELBs`, `Available EBS volumes`, `Elastic IPs`, `NAT gateways`, `EKS clusters`.
- Define `def cost_rows(client, group_by, start, end) -> list[dict]`:
  - Accept `start` and `end` as `date` or ISO date strings; normalise with `value.isoformat() if hasattr(value, "isoformat") else str(value)`.
  - Call `client.json("ce", "us-east-1", "AWSInsightsIndexService.GetCostAndUsage", body)` with `TimePeriod{Start,End}`, `Granularity: "DAILY"`, `Metrics: ["UnblendedCost"]`, `GroupBy: [{"Type": "DIMENSION", "Key": group_by}]`.
  - Follow `NextPageToken` by adding it to the body.
  - Emit `{"date": result["TimePeriod"]["Start"], "key": group["Keys"][0], "amount": group["Metrics"]["UnblendedCost"]["Amount"]}` only when `float(amount) != 0.0`.
- Define `def run_audit(client, regions, today) -> dict`:
  - Return exactly the approved shape: `generated`, `regions`, `identity`, `cost_by_service`, `cost_by_usage_type`, `inventory`.
  - `generated` is `datetime.now(timezone.utc).isoformat()`.
  - `identity` calls `client.query("sts", "us-east-1", {"Action": "GetCallerIdentity", "Version": "2011-06-15"})` and fills `account` from `Account`, `arn` from `Arn`, `error: None`; on exception fills `{"account": "", "arn": "", "error": str(exc)}`.
  - `cost_by_service` uses `start = today - timedelta(days=8)`, `end = today + timedelta(days=1)`, `group_by = "SERVICE"`; `cost_by_usage_type` uses `start = today - timedelta(days=1)`, `end = today`, `group_by = "USAGE_TYPE"`. On any exception set `rows: []` and `error: str(exc)` for that section only.
  - For every region and every `Check`, call `check.run(client, region)` inside its own `try`; on success set `{"id", "title", "count": len(items), "items", "error": None}`; on exception set `{"id", "title", "count": 0, "items": [], "error": str(exc)}`.
  - Never log and never include `Credentials`, `AWS_SECRET_ACCESS_KEY`, session tokens, or request headers in the report.

**Definition of done:**
- [ ] `tests/test_pod_inspector_aws.py`, `test_checks_are_in_the_approved_order`: proves spec 43 and the `CHECKS` order; asserts ids exactly `ec2_running`, `load_balancers`, `classic_elbs`, `ebs_available`, `elastic_ips`, `nat_gateways`, `eks_clusters`.
- [ ] `test_ec2_running_filters_and_pages`: proves specs 24 and 31. Fake AWS returns two pages, first with running and stopped instances plus a `Name` tag, second with a later running instance; assert only running instances, all fields, and both pages included.
- [ ] `test_load_balancers_maps_fields_and_pages`: proves specs 25 and 31. Fake ELBv2 response uses `LoadBalancers/member` and `NextMarker`; assert `name`, `type`, `scheme`, `state`, `created` and both pages.
- [ ] `test_classic_elbs_maps_fields`: proves spec 26. Fake Classic response uses `LoadBalancerDescriptions/member`; assert `name` and `created`.
- [ ] `test_ebs_available_filters_and_pages`: proves specs 27 and 31. Fake returns available and in-use volumes, plus a second page; assert only available and all fields.
- [ ] `test_elastic_ips_marks_idle`: proves spec 28. Fake returns one address without `associationId` and one with it; assert `idle` is `"yes"` and `"no"`, and `ip`/`allocation` are mapped.
- [ ] `test_nat_gateways_filters_and_maps`: proves spec 29. Fake returns available, pending, and deleted gateways; assert available/pending only, with `id`, `state`, `vpc`.
- [ ] `test_eks_clusters_follows_next_token`: proves specs 30 and 31. Fake `/clusters` returns a `nextToken` and a second page; assert both cluster names.
- [ ] `test_cost_rows_pages_and_omits_zero`: proves spec 23. Fake CE returns two pages with a zero amount and nonzero amounts; assert exact `date`, `key`, `amount` rows and no zero row.
- [ ] `test_run_audit_report_shape_and_dates`: proves specs 21–22. Fake STS, CE, and all inventory checks succeed; assert identity account/arn, `generated` UTC ISO, regions, service window `today-8` to `today+1`, usage window `today-1` to `today`, and inventory region/check structure.
- [ ] `test_run_audit_isolates_section_errors`: proves spec 32. Fake AWS returns 403 XML for `DescribeInstances` and valid answers elsewhere; assert the EC2 check has `error` set, `count` 0, and other checks and cost sections still have data.
- [ ] `test_run_audit_does_not_return_credentials`: proves spec 33. Run with fake env credentials and a session token; assert `json.dumps(report)` does not contain the secret key or token.
- [ ] Fake AWS fixture starts `ThreadingHTTPServer(("127.0.0.1", 0), Handler)` in a daemon thread, uses `AWS_ENDPOINT_URL`, and tears down with `server.shutdown()`, `server.server_close()`, `thread.join(timeout=5)`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: `/api/audit`, cache, refresh, login, and regions
<!-- phase: 3 -->
<!-- targets: pod-inspector/app.py, tests/test_pod_inspector_app.py -->
<!-- frozen: pod-inspector/aws.py, pod-inspector/audit.py, pod-inspector/index.html, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml -->

**Goal:** Offline tests prove the audit route’s cache, refresh, 503, login, single-run lock, and `AUDIT_REGIONS` validation.

**Changes:**
- In `pod-inspector/app.py`, add `audit_regions: list = field(default_factory=lambda: ["eu-west-1"])` as the last field of `Settings`; add `field` to the `dataclasses` import if absent.
- In `load_settings(env) -> Settings`:
  - Read `AUDIT_REGIONS`; when unset or empty after stripping, use `["eu-west-1"]`.
  - Otherwise split on `,`, strip each entry, discard empty entries, and validate each with `re.fullmatch(r"[a-z]{2}(-[a-z]+)+-[0-9]", entry)`.
  - Raise `ValueError(f"invalid AUDIT_REGIONS entry: {entry}")` for the first invalid entry.
  - Include `audit_regions=audit_regions` in the returned `Settings`.
- Change `make_handler(client, settings, page, audit=None)`:
  - Keep all existing routes and auth behaviour unchanged.
  - Create `audit_lock = threading.Lock()` and `audit_cache = {"report": None, "generated_at": None}` inside `make_handler`.
  - Register `@route("/api/audit")` with `def audit_route(handler, params):`.
  - In `audit_route`, first return `handler._send_json(503, {"error": "audit not configured"})` when `audit is None`.
  - Read `refresh_values = params.get("refresh", [])`; if any value is not `"1"`, raise `_BadRequest("refresh must be 1")` so the existing handler returns 400.
  - The request forces a run when `"refresh" in params`; otherwise it uses the cache when `report is not None` and `time.time() - generated_at < 3600`.
  - Hold `audit_lock` around the cache check and the `audit()` call so only one run executes at a time.
  - On a forced run or stale cache, call `report = audit()`, store `audit_cache["report"] = report`, `audit_cache["generated_at"] = time.time()`, set `cached = False`.
  - On a fresh cache, use the stored report, set `cached = True`, and compute `age_seconds = max(0, int(time.time() - generated_at))`; on a new run use `age_seconds = 0`.
  - Return `handler._send_json(200, {**report, "cached": cached, "age_seconds": age_seconds})`.
- In `main()`, keep module imports lazy inside the audit callable so `app.py` remains importable by existing tests and still starts if the deployment ConfigMap has not yet been extended:
  - Define `def audit_callable(): from datetime import datetime, timezone; from aws import AwsClient; from audit import run_audit; return run_audit(AwsClient(os.environ), settings.audit_regions, datetime.now(timezone.utc).date())`.
  - Pass `audit_callable` as the fourth argument to `make_handler`.
- Import `threading`, `time`, and `re` at the top of `app.py` if not already present.
- Extend `_run_app(client, settings, page="<html>PAGE-BODY</html>", audit=None)` in `tests/test_pod_inspector_app.py` to pass `audit=audit` to `make_handler`; existing callers stay valid.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_load_settings_audit_regions_default`: proves spec 41. Unset `AUDIT_REGIONS` gives `["eu-west-1"]`.
- [ ] `test_load_settings_audit_regions_list_and_invalid`: proves spec 42. `AUDIT_REGIONS="eu-west-1,us-east-1"` gives that list; `AUDIT_REGIONS="eu-west-1,bad"` raises `ValueError`.
- [ ] `test_audit_not_configured_returns_503`: proves spec 39. `_run_app(..., audit=None)` and `GET /api/audit` return 503 with exactly `{"error": "audit not configured"}`.
- [ ] `test_audit_response_contains_cached_and_age_seconds`: proves spec 34. Fake audit returns a report; assert response keys `cached` false and `age_seconds` 0 or non-negative.
- [ ] `test_audit_caches_for_3600_seconds`: proves spec 35. Fake audit increments a counter; two `GET /api/audit` calls without refresh call `audit()` once, second response has `cached: True`.
- [ ] `test_audit_refresh_forces_run_and_rejects_other_values`: proves specs 36–37. First call, then `?refresh=1` runs again with `cached: False`; `?refresh=0` returns 400.
- [ ] `test_audit_requires_login_when_token_set`: proves spec 40. With `token="secret"`, no auth gives 401; Basic auth with any username and `secret` gives 200.
- [ ] `test_audit_runs_one_at_a_time`: proves spec 38. Fake audit tracks active count with a lock and sleeps 0.1 s; two concurrent `GET /api/audit` calls have max active count 1. Use `concurrent.futures.ThreadPoolExecutor(max_workers=2)` and the existing `_run_app` server fixture teardown.
- [ ] `tests/test_pod_inspector_deploy.py` existing tests pass unchanged, proving the app.py change did not alter deployment text expectations.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Audit view in `index.html`
<!-- phase: 4 -->
<!-- targets: pod-inspector/index.html, tests/test_pod_inspector_app.py -->
<!-- frozen: pod-inspector/aws.py, pod-inspector/audit.py, pod-inspector/app.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml -->

**Goal:** Static page-text tests prove the audit view exists, requests `/api/audit` and `/api/audit?refresh=1`, renders every report section generically, and writes values only with `textContent`.

**Changes:**
- In `pod-inspector/index.html`, add header buttons `#view-pods` and `#view-audit`; keep existing pods/logs markup unchanged.
- Add `<section id="audit" hidden>` containing:
  - `<button id="run-audit" type="button">Run audit</button>` and `<button id="refresh-audit" type="button">Refresh audit</button>`.
  - `<p id="audit-note">Cost Explorer charges $0.01 per request. Results are cached for one hour.</p>`.
  - `<p id="audit-error" role="alert" hidden></p>`.
  - Identity elements `#audit-identity-account`, `#audit-identity-arn`, and `#audit-identity-error`.
  - Cost-by-service table `#audit-cost-service` with `thead` and `tbody`, and error element `#audit-cost-service-error`.
  - Usage-type table `#audit-cost-usage` with `thead` and `tbody`, and error element `#audit-cost-usage-error`.
  - Inventory container `#audit-inventory`.
  - `<template id="audit-check-template"><details><summary></summary><div class="audit-check-body"></div></details></template>` so the page source contains literal `<details>`.
- Add JS:
  - `#view-audit` click sets `location.hash = "audit"` and removes `hidden` from `#audit`; `#view-pods` click clears the hash and sets `#audit.hidden = true`; on load, `if (location.hash === "#audit")` show the audit view.
  - `#run-audit` click calls the existing `api("/api/audit", false)` helper; `#refresh-audit` click calls `api("/api/audit?refresh=1", false)`.
  - `renderAudit(report)` renders identity, cost-by-service, usage-type, and inventory exactly as follows, using only `document.createElement`, `textContent`, and `appendChild`:
    - Identity: if `report.identity.error !== null`, set `#audit-identity-error.textContent`; otherwise set account and arn elements and clear the identity error.
    - Cost-by-service: group rows by `key`, collect sorted unique `date` values, sum `Number(row.amount)` per service and date, sort services by total descending, render header `Service`, one column per date, and `Total`.
    - Usage-type: copy rows, sort by `Number(b.amount) - Number(a.amount)`, render usage type, date, and amount.
    - Inventory: for each region, create a heading with `textContent = region.region`; for each check, clone `#audit-check-template`, set `summary.textContent = check.title + " (" + check.count + ")"`, set the body to either `check.error` text or a generic items table built from the union of keys in `check.items`.
  - Use the existing `cell(row, text, className)` helper for table cells; never use `innerHTML`, `insertAdjacentHTML`, or `alert(` for report values.
- Add tests in `tests/test_pod_inspector_app.py`:
  - `test_index_has_audit_view_controls_and_note`: read `_index()`, assert ids `view-pods`, `view-audit`, `audit`, `run-audit`, `refresh-audit`, `audit-note`, `audit-identity-account`, `audit-identity-arn`, `audit-cost-service`, `audit-cost-usage`, `audit-inventory`; assert note contains `$0.01` and `cached for one hour`.
  - `test_index_audit_requests_api_and_refresh`: assert the page text contains `"/api/audit"` and `"/api/audit?refresh=1"`, and `location.hash = "audit"`.
  - `test_index_audit_rendering_uses_textcontent_details_and_tables`: assert `"<details>"` and `"textContent"` are present, and the audit rendering references `cost_by_service`, `cost_by_usage_type`, and `inventory`.
  - `test_index_audit_has_no_alert`: assert `"alert("` is not in `_index()`.
- Do not change `scripts/pod-inspector-up.sh`, `kubernetes/pod-inspector.yaml`, or the missing `scripts/aws-cost-audit.ps1`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_index_has_audit_view_controls_and_note`: proves spec 1–2. Static assertions on all audit ids and the exact charge/cache note.
- [ ] `test_index_audit_requests_api_and_refresh`: proves spec 3–4. Static assertions on both API strings and the `#audit` hash behaviour.
- [ ] `test_index_audit_rendering_uses_textcontent_details_and_tables`: proves specs 5–9. Static assertions that the rendering code creates `<details>` from the template, uses `textContent`, builds tables, and handles section errors.
- [ ] `test_index_audit_has_no_alert`: proves spec 10. Assert `"alert("` is absent and `"textContent"` is present.
- [ ] `tests/test_pod_inspector_deploy.py` existing tests pass unchanged, including `test_up_configmap_holds_the_code_exactly` and `test_pod_inspector_deployment_spec`, proving the updated `index.html` still fits the deploy ConfigMap checksum path.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- SigV4 canonicalisation or header ordering mistakes would fail Phase 1’s exact `get-vanilla` signature and Phase 2’s fake-AWS endpoint tests.
- XML namespace handling and accidental recursive `item` selection would include tag or nested items; Phase 2’s per-check tests and paging tests catch that.
- Cost Explorer zero-amount filtering and pagination could produce duplicate or zero rows; Phase 2’s `test_cost_rows_pages_and_omits_zero` catches it.
- Error isolation could accidentally turn one failed AWS call into a whole-report failure; Phase 2’s `test_run_audit_isolates_section_errors` catches it.
- The route lock could deadlock or allow two runs; Phase 3’s `test_audit_runs_one_at_a_time` catches it.
- Adding `Settings.audit_regions` could break existing test helpers; Phase 3 runs both app and deploy tests.
- The page could use `innerHTML` or `alert(` for report values; Phase 4’s static text tests catch it.
- The deploy ConfigMap still ships only `app.py` and `index.html`; Phase 3 uses lazy imports so the app starts, but the deployed pod will not have `aws.py`/`audit.py` until a later deployment piece. This is intentionally out of scope and is not caught by the current deploy tests.
- The owner’s PowerShell script is not in the repository or approved facts, so its byte-for-byte copy cannot be built or tested here.

## Open questions
- The exact bytes of `scripts/aws-cost-audit.ps1` are not present in the approved documents or the repository facts. Assumption: the owner supplies that file; until then the script-copy portion of the fifth Done-when item is NOT COVERED. The rest of that item’s pytest coverage is covered by Phases 1–4.
- The spec does not fix human-readable `Check.title` strings. Phase 2 assumes the titles listed in that phase; page tests do not pin exact title text.
- Deployment of `aws.py` and `audit.py` into the pod’s ConfigMap is outside this feature’s approved scope. Phase 3 keeps imports lazy so `app.py` still starts, but the deployed pod cannot run a real audit until a later deployment piece adds those files.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/026-cost-audit-piece-1-the-audit/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/026-cost-audit-piece-1-the-audit`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

