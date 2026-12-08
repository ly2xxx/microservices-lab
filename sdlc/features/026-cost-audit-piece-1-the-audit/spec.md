<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#piece-1@81a5028 -->
## Summary
The `pod-inspector` module gains an on-demand, read-only AWS cost audit: caller identity, Cost Explorer spend grouped by service and usage type, and per-region resource inventory checks. The app exposes it through `/api/audit` and a new audit view, caching results for 3600 s and isolating errors by section, while staying standard-library-only on Python 3.9 or later.

## Behaviour
1. Given the page source, when the header is rendered, then it contains `#view-pods` and `#view-audit`, and activating `#view-audit` shows the audit view with `#audit` in the URL hash.
2. Given the audit view, when it is rendered, then it contains `#run-audit`, `#refresh-audit`, and a note stating Cost Explorer charges $0.01 per request and results are cached for one hour.
3. Given the audit view with no report, when `#run-audit` is activated, then the page requests `/api/audit` and renders the returned report.
4. Given a cached report, when `#refresh-audit` is activated, then the page requests `/api/audit?refresh=1`.
5. Given a report identity object, when it is rendered, then its `account` and `arn` values are shown, and a non-null `error` is shown in place.
6. Given `cost_by_service` rows, when they are rendered, then the table has one row per service, one column per date, a total column equal to that service's summed amounts, and rows sorted by total in descending order.
7. Given `cost_by_usage_type` rows, when they are rendered, then the usage-type table rows are sorted by amount in descending order.
8. Given inventory entries, when they are rendered, then for each region there is one `<details>` per check, its summary shows `title` and `count`, and its content contains an items table.
9. Given any report section has a non-null `error`, when the page renders, then that error is shown in that section and the other sections still render.
10. Given report values are written to the page, when the DOM is updated, then values are written with `textContent` only and no `alert(` is used.
11. Given an AWS client with no `AWS_ENDPOINT_URL`, when it calls a service, then it uses that service's standard AWS host; given `AWS_ENDPOINT_URL` is set, then that endpoint replaces every host.
12. Given an AWS request, when it is sent, then the client times out after 20 seconds.
13. Given an AWS XML error answer with `Code` and `Message`, when parsed, then an `AwsError(status, code, message)` is raised.
14. Given an AWS JSON error answer with `__type` and `message`, when parsed, then an `AwsError(status, code, message)` is raised.
15. Given the AWS SigV4 `get-vanilla` test vector, when `sign` is called, then the `Authorization` header contains signature `5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31`.
16. Given `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and optional `AWS_SESSION_TOKEN`, when `load_credentials` runs, then it returns credentials from those values.
17. Given a Pod Identity URI and an authorization token file, when `load_credentials` runs, then it sends the file contents as the `Authorization` header and returns `AccessKeyId`, `SecretAccessKey`, `Token`, and `Expiration`.
18. Given `AWS_CONTAINER_AUTHORIZATION_TOKEN` and no token file, when `load_credentials` runs, then it uses that token as the `Authorization` header.
19. Given no credentials in Pod Identity or the environment, when `load_credentials` runs, then it raises `AwsError`.
20. Given cached credentials expire in less than 300 seconds, when `AwsClient` needs credentials, then it reloads them.
21. Given `sts:GetCallerIdentity` returns `Account` and `Arn`, when `run_audit` runs, then `identity.account` and `identity.arn` contain those values and `identity.error` is null.
22. Given `today`, when `run_audit` runs, then `generated` is a UTC ISO value, `regions` is the input region list, `cost_by_service` starts at today-8 and ends at today+1, and `cost_by_usage_type` starts at today-1 and ends at today.
23. Given Cost Explorer groups, when `cost_rows` runs, then it returns rows with `date`, `key`, and `amount`, and omits zero amounts.
24. Given EC2 `DescribeInstances` returns running and non-running instances, when `ec2_running` runs, then it returns only running instances with `id`, `type`, `name`, and `launched`.
25. Given ELBv2 `DescribeLoadBalancers` returns members, when `load_balancers` runs, then it returns `name`, `type`, `scheme`, `state`, and `created`.
26. Given Classic ELB `DescribeLoadBalancers` returns members, when `classic_elbs` runs, then it returns `name` and `created`.
27. Given EC2 `DescribeVolumes` returns available and non-available volumes, when `ebs_available` runs, then it returns only available volumes with `id`, `size_gib`, `type`, and `created`.
28. Given EC2 `DescribeAddresses` returns an address without `associationId`, when `elastic_ips` runs, then that item has `ip`, `allocation`, and `idle` equal to `"yes"`.
29. Given EC2 `DescribeNatGateways` returns gateways in multiple states, when `nat_gateways` runs, then it returns gateways in `available` or `pending` state with `id`, `state`, and `vpc`.
30. Given EKS `ListClusters` returns clusters, when `eks_clusters` runs, then it returns one item per cluster with `name`.
31. Given an inventory check's AWS answer includes the next-page token or marker shown in the AWS formats, when the check runs, then it follows that paging and includes later items.
32. Given one AWS call in `run_audit` fails, when the report is returned, then that section's `error` is set and the other sections still return their data.
33. Given an audit report, when it is logged or returned, then no AWS credential appears.
34. Given `audit` is configured and no fresh cache exists, when `GET /api/audit` is called, then it calls `audit()` and returns the report plus `cached` and `age_seconds`.
35. Given a cached report less than 3600 s old, when `GET /api/audit` is called without `refresh=1`, then `audit()` is not called and the response is the cached report with `cached` true and `age_seconds` since generation.
36. Given `refresh=1`, when `GET /api/audit` is called, then it forces a new audit run.
37. Given `refresh` is present and is not `1`, when `GET /api/audit` is called, then it returns HTTP 400.
38. Given more than one audit request arrives while a run is in progress, when the requests are handled, then only one audit run executes at a time.
39. Given `audit=None`, when `GET /api/audit` is called, then it returns HTTP 503 with `{"error": "audit not configured"}`.
40. Given a token is set, when `GET /api/audit` is called without login, then it returns HTTP 401; with correct Basic auth it returns the report.
41. Given `AUDIT_REGIONS` is unset, when `load_settings` runs, then `audit_regions` is `["eu-west-1"]`.
42. Given `AUDIT_REGIONS` is a comma list, when `load_settings` runs, then `audit_regions` is that list, and any entry not matching `^[a-z]{2}(-[a-z]+)+-[0-9]$` raises `ValueError`.
43. Given the implementation, when inspected, then it is read-only, uses only `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `elasticloadbalancing:DescribeLoadBalancers` for v2 and Classic, and `eks:ListClusters`.
44. Given the implementation, when inspected, then it is standard-library-only on Python 3.9 or later and adds no dependency, requirements file, image build, GitHub secret or variable, or deployment AWS keys in the pod.
45. Given `scripts/aws-cost-audit.ps1`, when inspected, then it is the owner's script byte-for-byte after two added comment lines at the top naming `pod-inspector/audit.py`.
46. Given the pytest suite, when it runs offline, then it covers SigV4 `get-vanilla`, credentials, checks, paging, cost rows, error isolation, caching, refresh, 503, login, region parsing, page text, and the script copy, and the existing tests still pass.

## Interfaces

### `pod-inspector/aws.py`
```python
@dataclass
class Credentials:
    access_key: str
    secret_key: str
    token: Optional[str]
    expires: Optional[int]  # epoch seconds, or None

class AwsError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None

def load_credentials(env) -> Credentials

def sign(
    method: str,
    url: str,
    headers: dict,
    body: bytes,
    creds: Credentials,
    region: str,
    service: str,
    amz_date: str,
) -> dict

class AwsClient:
    def __init__(self, env) -> None
    def query(self, service: str, region: str, params: dict) -> "XML root"
    def json(self, service: str, region: str, target: str, body: dict) -> dict
    def rest(self, service: str, region: str, path: str) -> dict

def find_all(element, name) -> list
def text(element, name) -> str
```
`load_credentials` reads Pod Identity first (`AWS_CONTAINER_CREDENTIALS_FULL_URI` with `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE`, or `AWS_CONTAINER_AUTHORIZATION_TOKEN` instead of the file), then `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN`, and raises `AwsError` when none exist. `AwsClient` caches credentials until 300 s before `expires`. `AWS_ENDPOINT_URL`, when set, replaces every host. Requests time out after 20 s. `find_all` and `text` ignore XML namespaces.

### `pod-inspector/audit.py`
```python
@dataclass
class Check:
    id: str
    title: str
    run: Callable[[AwsClient, str], list[dict[str, str]]]

CHECKS: list[Check]

def cost_rows(client, group_by, start, end) -> list[dict]
def run_audit(client, regions, today) -> dict
```
`CHECKS` is in this exact order and each check returns a list of dicts of strings:
- `ec2_running`: `id`, `type`, `name`, `launched`; filter `instance-state-name=running`.
- `load_balancers`: `name`, `type`, `scheme`, `state`, `created`.
- `classic_elbs`: `name`, `created`.
- `ebs_available`: `id`, `size_gib`, `type`, `created`; filter `status=available`.
- `elastic_ips`: `ip`, `allocation`, `idle` (`"yes"` without `associationId`).
- `nat_gateways`: `id`, `state`, `vpc`; filter `state=available,pending`.
- `eks_clusters`: `name`.

`cost_rows` returns `[{"date", "key", "amount"}]` and omits zero amounts. `run_audit(client, regions, today)` returns:
```json
{
  "generated": "<UTC ISO>",
  "regions": ["eu-west-1"],
  "identity": {"account": "", "arn": "", "error": null},
  "cost_by_service": {"start": "<today-8>", "end": "<today+1>", "rows": [], "error": null},
  "cost_by_usage_type": {"start": "<today-1>", "end": "<today>", "rows": [], "error": null},
  "inventory": [
    {
      "region": "eu-west-1",
      "checks": [
        {"id": "", "title": "", "count": 0, "items": [], "error": null}
      ]
    }
  ]
}
```

### `pod-inspector/app.py`
```python
@dataclass
class Settings:
    port: ...
    token: ...
    api_url: ...
    token_file: ...
    ca_file: ...
    audit_regions: list

def load_settings(env) -> Settings

def make_handler(client, settings, page, audit=None)

def main() -> None
```
`Settings.audit_regions` is read from `AUDIT_REGIONS`: comma list, default `["eu-west-1"]`; each entry must match `^[a-z]{2}(-[a-z]+)+-[0-9]$`, otherwise `load_settings` raises `ValueError`.

`make_handler(client, settings, page, audit=None)` registers `/api/audit`; the route calls the `audit` callable with no arguments and returns the report plus `cached` (bool) and `age_seconds`. It caches for 3600 s, runs one audit at a time, treats `refresh=1` as a forced run, returns HTTP 400 for any other `refresh` value, and returns HTTP 503 `{"error": "audit not configured"}` when `audit` is `None`. When `INSPECTOR_TOKEN` is set, `/api/audit` requires login like every route except `/healthz`.

`main()` passes `run_audit(AwsClient(os.environ), settings.audit_regions, <UTC date today>)`.

### `pod-inspector/index.html`
Add header buttons `#view-pods` and `#view-audit`; switching to `#view-audit` selects the audit view with URL hash `#audit`. The audit view contains `#run-audit`, `#refresh-audit`, the Cost Explorer charge and one-hour cache note, the identity, a cost-by-service table, a yesterday-by-usage-type table, and per-region `<details>` per check with an items table. Section errors render in place; values are written with `textContent`.

### `scripts/aws-cost-audit.ps1`
Add the owner's script byte-for-byte after two leading comment lines naming `pod-inspector/audit.py`.

## Out of scope
- Changing or deleting AWS resources.
- Cost Explorer forecasts, budgets, alerts, or charts.
- Other clouds.
- `gco-dev.yaml`.
- Provisioning or changing the EKS Pod Identity association, IAM, Terraform, workflow, or deployment manifests for the audit.
- Any new GitHub secret or variable, or using the deploy's AWS keys in the pod.
- Any AWS call beyond the approved read-only calls.
- Any new dependency, requirements file, image build, or boto3.

## Open questions
None
