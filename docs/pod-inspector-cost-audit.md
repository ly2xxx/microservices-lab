# Pod inspector: AWS cost audit

The pod inspector (`pod-inspector/`, `docs/pod-inspector.md`) gets a second view, **AWS cost audit**, that does in
the browser what the owner's `aws-cost-audit.ps1` does in PowerShell. It shows the account identity, daily cost by
service for the last 8 days, and yesterday's cost by usage type (Cost Explorer). For each audited region it shows an
inventory of what bills by the hour: running EC2, load balancers, Classic ELBs, unattached EBS volumes, Elastic IPs,
NAT gateways and EKS clusters. The script itself is kept as `scripts/aws-cost-audit.ps1`. Built in 2 pieces, in
order, in `ly2xxx/microservices-lab`; every piece merges into `epic/pod-inspector-cost-audit`. Piece 1 is the code,
runnable locally with AWS keys in the environment. Piece 2 gives the deployed pod a read-only AWS role.

## Rules for every piece

- **Still self-contained, standard library only.** New code goes in `pod-inspector/aws.py` (AWS client) and
  `pod-inspector/audit.py` (the checks); `app.py` only adds a route. No boto3, no requirements file, no image build.
  Python 3.9 or later.
- **Read-only.** The AWS calls are `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`,
  `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`,
  `elasticloadbalancing:DescribeLoadBalancers` (v2 and Classic) and `eks:ListClusters`. Nothing else, ever.
- **Expandable.** Every inventory check is one `Check` entry in `audit.CHECKS`. Adding a check means one entry plus
  its IAM action; the page renders any check generically.
- **Cost Explorer costs $0.01 per request.** The audit runs only when asked (`/api/audit`, the **Run audit**
  button), and a report is cached for 3600 s unless `refresh=1`.
- **No new GitHub secret or variable**, and never the deploy's AWS keys in the pod: in the cluster, credentials come
  from EKS Pod Identity. Never log or return a credential.
- **Errors stay local.** A failing call (no credentials, access denied, a region not enabled) fills that section's
  `error` and the rest of the report still renders.
- **Tests**: pytest, no network except `127.0.0.1`. AWS is a fake HTTP server reached through `AWS_ENDPOINT_URL`.
  Existing tests change only where a piece says so.
- **Never in scope**: changing or deleting AWS resources, Cost Explorer forecasts, budgets, alerts, charts, other
  clouds, `gco-dev.yaml`.

## Facts the plan must not guess

Read from the code on 2026-12-08. Use these exactly.

- `pod-inspector/app.py`: `Settings` (dataclass: `port`, `token`, `api_url`, `token_file`, `ca_file`),
  `load_settings(env)`, `make_handler(client, settings, page)` with routes registered by `@route(path)` and
  `handler._send(status, body, content_type)` / `handler._send_json(status, obj)`, `_BadRequest` → 400, `main()`.
  Every route but `/healthz` needs the login when `INSPECTOR_TOKEN` is set. Tests: `tests/test_pod_inspector_app.py`
  (helpers `_FakeKube`, `_run_app(client, settings, page)`, `_get(url, method, auth)`, `_settings(token)`; the module
  is loaded with `importlib` and registered in `sys.modules` first).
- `pod-inspector/index.html`: header with `#namespace`, `#reload-pods`; `#error` (`role="alert"`); `<main>` with the
  pods and logs sections; JS helpers `api(path, asText)`, `showError(error)`, `cell(row, text, className)`. Text tests
  pin ids, `localStorage.getItem("pod-inspector.namespace")`, `split("\n")`, `includes(filter`, no `alert(`, no `cdn.`.
- AWS wire formats. SigV4 (`AWS4-HMAC-SHA256`, headers `host;x-amz-date`, plus `x-amz-security-token` with a session
  token). Query APIs: POST `application/x-www-form-urlencoded` with `Action`, `Version`; XML answers with a namespace.
  EC2 `2016-11-15` (`DescribeInstances` → `reservationSet/item/instancesSet/item`, `instanceId`, `instanceType`,
  `launchTime`, `tagSet/item` `key`/`value`; paging `NextToken`/`nextToken`), `DescribeVolumes` → `volumeSet/item`
  (`volumeId`, `size`, `volumeType`, `createTime`), `DescribeAddresses` → `addressesSet/item` (`publicIp`,
  `allocationId`, `associationId`), `DescribeNatGateways` → `natGatewaySet/item` (`natGatewayId`, `state`, `vpcId`);
  `elasticloadbalancing` `2015-12-01` (`LoadBalancers/member`: `LoadBalancerName`, `Type`, `Scheme`, `State/Code`,
  `CreatedTime`; paging `Marker`/`NextMarker`) and `2012-06-01` for Classic (`LoadBalancerDescriptions/member`:
  `LoadBalancerName`, `CreatedTime`); STS `2011-06-15` (`GetCallerIdentityResult/Account`, `Arn`). Cost Explorer:
  POST `https://ce.us-east-1.amazonaws.com/`, `X-Amz-Target: AWSInsightsIndexService.GetCostAndUsage`,
  `application/x-amz-json-1.1`, body `TimePeriod{Start,End}`, `Granularity: DAILY`, `Metrics: ["UnblendedCost"]`,
  `GroupBy: [{Type: DIMENSION, Key}]`; answer `ResultsByTime[].TimePeriod.Start`, `.Groups[].Keys[0]`,
  `.Groups[].Metrics.UnblendedCost.Amount` (string), `NextPageToken`. EKS: GET `/clusters` → `{"clusters": [...]}`.
  Signing names: `ec2`, `elasticloadbalancing`, `sts`, `ce` (region `us-east-1`), `eks`. Hosts:
  `<name>.<region>.amazonaws.com`, except `ce.us-east-1.amazonaws.com`.
- EKS Pod Identity puts `AWS_CONTAINER_CREDENTIALS_FULL_URI` and `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` in the
  pod. A GET to the URI, with the file's contents as the `Authorization` header, returns JSON `AccessKeyId`,
  `SecretAccessKey`, `Token` and `Expiration`. The addon is `aws_eks_addon.pod_identity` (`terraform/kubernetes-cluster.tf`).
  The pattern to copy is `terraform/iam.tf` `aws_iam_role.cluster_autoscaler` (trust `pods.eks.amazonaws.com`,
  `sts:AssumeRole` and `sts:TagSession`), `aws_iam_role_policy.cluster_autoscaler`, and
  `aws_eks_pod_identity_association.cluster_autoscaler` (`depends_on = [aws_eks_addon.pod_identity]`). They are tested
  as text in `tests/test_cluster_autoscaler.py`.
- `scripts/pod-inspector-up.sh` puts `pod-inspector/app.py` and `index.html` into ConfigMap `pod-inspector-app`
  (`indent` with `awk`). The checksum covers the same files and replaces `__APP_CHECKSUM__` in
  `kubernetes/pod-inspector.yaml` (Deployment env today: `INSPECTOR_TOKEN` only). Tests that pin it, in
  `tests/test_pod_inspector_deploy.py`: `test_up_configmap_holds_the_code_exactly` (loops over `app.py` and
  `index.html`), `test_up_configmap_survives_a_last_line_without_newline` (copies only `app.py`, `index.html`, the
  script and both manifests into a temporary repo), `test_up_dev_with_token_applies_in_order`,
  `test_pod_inspector_deployment_spec` (exact `env` list), and
  `test_manifests_as_text_read_only_rbac_pinned_image_and_internet_facing_nlb`.
- `.github/workflows/deploy.yaml` workflow env: `AWS_REGION` (default `eu-west-1`) and `S3_AWS_REGION` (default
  `ap-east-1`). The step `Deploy pod inspector` has env `POD_INSPECTOR_TOKEN` and `DEPLOY_PROFILE`.

## Done

- Piece 1 (#201, follow-up #202): `pod-inspector/aws.py` (`Credentials`, `AwsError`, `load_credentials`, `sign`,
  `AwsClient.query/json/rest`, `find_all`, `text`), `pod-inspector/audit.py` (`Check`, `CHECKS`, `cost_rows`,
  `run_audit`, `CE_TARGET`), `app.py` (`Settings.audit_regions`, `AUDIT_CACHE_SECONDS`, route `/api/audit`,
  `make_handler(..., audit=None)`; `main()` imports `audit` and `aws` lazily from the app's directory), the audit view
  in `index.html`, `scripts/aws-cost-audit.ps1`. Tests: `tests/test_pod_inspector_aws.py` (fake AWS through
  `AWS_ENDPOINT_URL`), audit cases in `tests/test_pod_inspector_app.py`. Whole suite: 633.
- Piece 2 (#207, follow-up #208): `terraform/iam.tf` `aws_iam_role.pod_inspector`, `aws_iam_role_policy.pod_inspector`
  (exactly the Rules' actions), `aws_eks_pod_identity_association.pod_inspector`; `scripts/pod-inspector-up.sh` ships
  every `pod-inspector/*.py` and `index.html` (`APP_FILES`; `|-` for a file with no final newline), checks and
  renders `AUDIT_REGIONS` (exit 2 otherwise); the Deployment env `AUDIT_REGIONS`; `Deploy pod inspector` passes
  `AWS_REGION`,`S3_AWS_REGION`; README, `docs/settings.md` and `pod-inspector/README.md` document the audit.
  `test_audit_actions_match_what_the_audit_calls` keeps the role's actions equal to the calls `audit.py` makes.
  Whole suite: 653.

## Piece 1: The cost audit in the app

A person runs the app locally with AWS keys in the environment and clicks **AWS cost audit → Run audit**.

**`pod-inspector/aws.py`**: `Credentials` (dataclass `access_key`, `secret_key`, `token`, `expires`: epoch seconds
or `None`). `load_credentials(env)` reads Pod Identity first (above; `AWS_CONTAINER_AUTHORIZATION_TOKEN` is accepted
instead of the file), then `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`/`AWS_SESSION_TOKEN`, and raises `AwsError`
when there are none. `sign(method, url, headers, body, creds, region, service, amz_date)` returns the headers with
`X-Amz-Date`, the token header if any, and `Authorization`. `AwsError(status, code, message)`. `AwsClient(env)` caches
credentials until 300 s before `expires`, and has `query(service, region, params)` → XML root, `json(service, region,
target, body)` → dict, and `rest(service, region, path)` → dict. `AWS_ENDPOINT_URL`, when set, replaces every host.
Timeout 20 s. An AWS error answer (XML `Code`/`Message`, or JSON `__type`/`message`) becomes `AwsError`. Helpers:
`find_all(element, name)` and `text(element, name)` ignore XML namespaces.

**`pod-inspector/audit.py`**: `Check(id, title, run)`, where `run(client, region)` returns a list of dicts of
strings. `CHECKS`, in order: `ec2_running` (`id`, `type`, `name`, `launched`; filter `instance-state-name=running`),
`load_balancers` (`name`, `type`, `scheme`, `state`, `created`), `classic_elbs` (`name`, `created`), `ebs_available`
(`id`, `size_gib`, `type`, `created`; filter `status=available`), `elastic_ips` (`ip`, `allocation`, `idle`:
`"yes"` without `associationId`), `nat_gateways` (`id`, `state`, `vpc`; filter `state=available,pending`),
`eks_clusters` (`name`). Every check follows the paging. `cost_rows(client, group_by, start, end)` returns
`[{"date", "key", "amount"}]` without zero amounts. `run_audit(client, regions, today)` (`today` is a `date`) returns:

```json
{"generated": "<UTC ISO>", "regions": ["eu-west-1"],
 "identity": {"account": "", "arn": "", "error": null},
 "cost_by_service": {"start": "today-8", "end": "today+1", "rows": [], "error": null},
 "cost_by_usage_type": {"start": "today-1", "end": "today", "rows": [], "error": null},
 "inventory": [{"region": "eu-west-1", "checks": [{"id": "", "title": "", "count": 0, "items": [], "error": null}]}]}
```

**`app.py`**: `Settings.audit_regions` (list) from `AUDIT_REGIONS` (comma list, default `eu-west-1`; each entry must
match `^[a-z]{2}(-[a-z]+)+-[0-9]$`, otherwise `load_settings` raises `ValueError`). `make_handler(client, settings,
page, audit=None)`: route `/api/audit` calls `audit()` (no argument) and returns the report plus `cached` (bool) and
`age_seconds`. It is cached for 3600 s, one run at a time (a lock); `refresh=1` forces a new run, other values → 400;
`audit=None` → 503 `{"error": "audit not configured"}`. `main()` passes `run_audit(AwsClient(os.environ),
settings.audit_regions, <UTC date today>)`.

**`index.html`**: header buttons `#view-pods` and `#view-audit` switch views (`#audit` in the URL hash). The audit
view has `#run-audit` and `#refresh-audit`, a note that Cost Explorer charges $0.01 per request and results are
cached for an hour, the identity, a cost-by-service table (one row per service, one column per date and a total,
sorted by total), yesterday by usage type (sorted by amount), and per region one `<details>` per check whose summary
shows the title and count, plus an items table. Section errors show in place. Values are written with `textContent`
only.

**`scripts/aws-cost-audit.ps1`**: the owner's script, byte for byte after two added comment lines at the top naming
`pod-inspector/audit.py`.

**Tests**: `tests/test_pod_inspector_aws.py`: SigV4 against the AWS test suite's `get-vanilla` vector (signature
`5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31`); credentials from env, from a fake Pod Identity
URI (token file sent as `Authorization`), refresh near expiry, and none; every check, paging, `cost_rows`, and
`run_audit` against a fake AWS (an error in one section leaves the others). In `tests/test_pod_inspector_app.py`:
`/api/audit` caching, refresh, 503, login, and `AUDIT_REGIONS` parsing; page text (ids, `<details>`, no `alert(`); the
script copy.

## Piece 2: The deployed pod can read AWS

The deployed inspector's audit works, with a read-only role and no keys in the cluster.

**Terraform** (`terraform/iam.tf`): `aws_iam_role.pod_inspector` (`${var.app_name}-pod-inspector-role`, trusted as
the autoscaler's), `aws_iam_role_policy.pod_inspector` with exactly the actions in the Rules (`Resource = "*"`), and
`aws_eks_pod_identity_association.pod_inspector` (namespace `pod-inspector`, service account `pod-inspector`,
`depends_on = [aws_eks_addon.pod_identity]`).

**`kubernetes/pod-inspector.yaml`**: the Deployment's env adds `AUDIT_REGIONS` with the value `"__AUDIT_REGIONS__"`.
**`scripts/pod-inspector-up.sh`**: the ConfigMap holds every `pod-inspector/*.py` plus `index.html` (keys are the
file names), and the checksum covers the same files. `AUDIT_REGIONS` (env, default `eu-west-1`) must match
`^[a-z0-9-]+(,[a-z0-9-]+)*$`, otherwise exit 2 before any kubectl call. It replaces `__AUDIT_REGIONS__`.
**`deploy.yaml`**: `Deploy pod inspector` adds env `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.

**Docs**: README `## Pod inspector` gets a paragraph on the audit (Run audit, the $0.01, the role, the script copy).
`docs/settings.md` `Service environment` gets rows for `AUDIT_REGIONS` and `AWS_ENDPOINT_URL` (`pod-inspector`).
`pod-inspector/README.md` documents the audit, its routes and local run (`AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=…
python3 pod-inspector/app.py`), and lists the IAM actions.

**Tests** in `tests/test_pod_inspector_deploy.py`: the three Terraform blocks as text (trust, exact action list,
association); the ConfigMap holds `aws.py` and `audit.py` exactly (update `test_up_configmap_holds_the_code_exactly`);
the regions marker is rendered, and a bad `AUDIT_REGIONS` exits 2 with no kubectl call; the Deployment env (update
`test_pod_inspector_deployment_spec`); the workflow step's env; the docs rows.
