"""The pod inspector's AWS client and cost audit (pod-inspector cost audit epic, piece 1).

AWS is a fake HTTP server on 127.0.0.1, reached through AWS_ENDPOINT_URL: no network, no real account.
"""
import json
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pod-inspector"))
import aws  # noqa: E402

KEYS = {"AWS_ACCESS_KEY_ID": "AKIDTEST", "AWS_SECRET_ACCESS_KEY": "SECRET-KEY-SENTINEL"}


# ---------------------------------------------------------------- a fake AWS (and a fake Pod Identity endpoint)

class _Handler(BaseHTTPRequestHandler):
    def _answer(self):
        fake = self.server.fake
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        request = {"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body,
                   "form": dict(urllib.parse.parse_qsl(body)) if "x-www-form-urlencoded" in
                   (self.headers.get("Content-Type") or "") else {}}
        fake.requests.append(request)
        status, payload, content_type = fake.respond(request)
        data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _answer

    def log_message(self, format, *args):
        pass


class _FakeAws:
    """respond(request) -> (status, body, content type); replace it per test."""

    def __init__(self):
        self.requests = []
        self.respond = lambda request: (200, "<ok/>", "text/xml")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.fake = self
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


@pytest.fixture
def fake():
    server = _FakeAws()
    yield server
    server.close()


def _client(fake, **extra):
    return aws.AwsClient({**KEYS, "AWS_ENDPOINT_URL": fake.url, **extra})


# ---------------------------------------------------------------- SigV4

def test_sign_get_vanilla():
    # The AWS SigV4 test suite's get-vanilla request.
    creds = aws.Credentials("AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", None, None)
    headers = aws.sign("GET", "https://example.amazonaws.com/", {}, b"", creds, "us-east-1", "service", "20150830T123600Z")
    assert headers["X-Amz-Date"] == "20150830T123600Z"
    assert headers["Authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
        "SignedHeaders=host;x-amz-date, Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31")


def test_sign_adds_the_session_token_header():
    creds = aws.Credentials("AK", "SK", "SESSION", None)
    headers = aws.sign("POST", "https://ec2.eu-west-1.amazonaws.com/", {}, b"x", creds, "eu-west-1", "ec2", "20261208T000000Z")
    assert headers["X-Amz-Security-Token"] == "SESSION"
    assert "SignedHeaders=host;x-amz-date;x-amz-security-token" in headers["Authorization"]


# ---------------------------------------------------------------- credentials

def test_load_credentials_env():
    creds = aws.load_credentials({**KEYS, "AWS_SESSION_TOKEN": "TOK"})
    assert (creds.access_key, creds.secret_key, creds.token, creds.expires) == ("AKIDTEST", "SECRET-KEY-SENTINEL", "TOK", None)
    assert aws.load_credentials(KEYS).token is None


POD_IDENTITY_ANSWER = {"AccessKeyId": "AK", "SecretAccessKey": "SK", "Token": "TK", "Expiration": "2030-01-01T00:00:00Z"}


def test_load_credentials_pod_identity_token_file(fake, tmp_path):
    fake.respond = lambda request: (200, json.dumps(POD_IDENTITY_ANSWER), "application/json")
    token_file = tmp_path / "eks-pod-identity-token"
    token_file.write_text("pod-identity-jwt\n")
    creds = aws.load_credentials({"AWS_CONTAINER_CREDENTIALS_FULL_URI": fake.url + "/v1/credentials",
                                  "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE": str(token_file), **KEYS})
    assert fake.requests[0]["path"] == "/v1/credentials"
    assert fake.requests[0]["headers"]["Authorization"] == "pod-identity-jwt"
    assert (creds.access_key, creds.secret_key, creds.token, creds.expires) == ("AK", "SK", "TK", 1893456000)


def test_load_credentials_pod_identity_token_env(fake):
    fake.respond = lambda request: (200, json.dumps(POD_IDENTITY_ANSWER), "application/json")
    aws.load_credentials({"AWS_CONTAINER_CREDENTIALS_FULL_URI": fake.url, "AWS_CONTAINER_AUTHORIZATION_TOKEN": "env-token"})
    assert fake.requests[0]["headers"]["Authorization"] == "env-token"


def test_load_credentials_missing_raises(fake):
    with pytest.raises(aws.AwsError):
        aws.load_credentials({})
    with pytest.raises(aws.AwsError):
        aws.load_credentials({"AWS_ACCESS_KEY_ID": "only-half"})
    fake.respond = lambda request: (200, "not json", "text/plain")
    with pytest.raises(aws.AwsError):
        aws.load_credentials({"AWS_CONTAINER_CREDENTIALS_FULL_URI": fake.url})


def test_aws_client_reloads_near_expiry(monkeypatch):
    loads = []

    def fake_load(env):
        loads.append(1)
        return aws.Credentials("AK", "SK", None, int(time.time()) + env["LIFETIME"])

    monkeypatch.setattr(aws, "load_credentials", fake_load)
    client = aws.AwsClient({"LIFETIME": 100})
    client._credentials()
    client._credentials()
    assert len(loads) == 2
    loads.clear()
    client = aws.AwsClient({"LIFETIME": 1000})
    client._credentials()
    client._credentials()
    assert len(loads) == 1


# ---------------------------------------------------------------- hosts, timeouts and errors

class _RecordingConnection:
    made = []

    def __init__(self, host, timeout=None):
        self.host, self.timeout = host, timeout
        _RecordingConnection.made.append(self)

    def request(self, method, target, body=None, headers=None):
        self.method, self.target, self.headers = method, target, headers

    def getresponse(self):
        is_json = "json" in (self.headers or {}).get("Content-Type", "")

        class Response:
            status = 200

            def read(self):
                return b"{}" if is_json else b'<R xmlns="urn:x"><ok>1</ok></R>'
        return Response()

    def close(self):
        pass


def test_query_uses_standard_host(monkeypatch):
    _RecordingConnection.made.clear()
    monkeypatch.setattr(aws.http.client, "HTTPSConnection", _RecordingConnection)
    client = aws.AwsClient(KEYS)
    client.query("ec2", "eu-west-1", {"Action": "DescribeVolumes", "Version": "2016-11-15"})
    client.json("ce", "eu-west-1", "AWSInsightsIndexService.GetCostAndUsage", {})
    assert [c.host for c in _RecordingConnection.made] == ["ec2.eu-west-1.amazonaws.com", "ce.us-east-1.amazonaws.com"]
    assert "/us-east-1/ce/aws4_request" in _RecordingConnection.made[1].headers["Authorization"]


def test_endpoint_override_replaces_host(fake):
    fake.respond = lambda request: ((200, "<R/>", "text/xml") if request["method"] == "POST"
                                    else (200, '{"clusters": []}', "application/json"))
    client = _client(fake)
    client.query("ec2", "eu-west-1", {"Action": "DescribeVolumes", "Version": "2016-11-15"})
    assert client.rest("eks", "eu-west-1", "/clusters") == {"clusters": []}
    assert [r["path"] for r in fake.requests] == ["/", "/clusters"]
    assert fake.requests[0]["form"] == {"Action": "DescribeVolumes", "Version": "2016-11-15"}
    assert "/eu-west-1/ec2/aws4_request" in fake.requests[0]["headers"]["Authorization"]


def test_request_times_out_after_20_seconds(monkeypatch):
    _RecordingConnection.made.clear()
    monkeypatch.setattr(aws.http.client, "HTTPConnection", _RecordingConnection)
    aws.AwsClient({**KEYS, "AWS_ENDPOINT_URL": "http://127.0.0.1:9"}).query("sts", "us-east-1", {})
    assert _RecordingConnection.made[0].timeout == 20


def test_xml_error_becomes_aws_error(fake):
    fake.respond = lambda request: (403, "<Response><Errors><Error><Code>UnauthorizedOperation</Code>"
                                         "<Message>You are not authorized</Message></Error></Errors></Response>", "text/xml")
    with pytest.raises(aws.AwsError) as caught:
        _client(fake).query("ec2", "eu-west-1", {"Action": "DescribeInstances"})
    assert (caught.value.status, caught.value.code, caught.value.message) == (
        403, "UnauthorizedOperation", "You are not authorized")


def test_json_error_becomes_aws_error(fake):
    fake.respond = lambda request: (400, '{"__type": "AccessDeniedException", "message": "no ce"}', "application/json")
    with pytest.raises(aws.AwsError) as caught:
        _client(fake).json("ce", "us-east-1", "AWSInsightsIndexService.GetCostAndUsage", {})
    assert (caught.value.status, caught.value.code, caught.value.message) == (400, "AccessDeniedException", "no ce")


def test_unreachable_endpoint_is_an_aws_error():
    with pytest.raises(aws.AwsError) as caught:
        aws.AwsClient({**KEYS, "AWS_ENDPOINT_URL": "http://127.0.0.1:9"}).rest("eks", "eu-west-1", "/clusters")
    assert caught.value.code == "ConnectionError"


def test_find_all_and_text_ignore_namespaces():
    root = aws.ET.fromstring('<A xmlns="http://ec2.amazonaws.com/doc/2016-11-15/"><b><c>one</c></b><c>two</c></A>')
    assert [e.text for e in aws.find_all(root, "c")] == ["one", "two"]
    assert aws.text(root, "c") == "one" and aws.text(root, "missing") == ""


# ---------------------------------------------------------------- the audit checks and report

import audit  # noqa: E402
from datetime import date  # noqa: E402

NS = ' xmlns="http://ec2.amazonaws.com/doc/2016-11-15/"'


def _instance(instance_id, name=None, state="running"):
    tags = f"<tagSet><item><key>Name</key><value>{name}</value></item><item><key>env</key><value>dev</value></item></tagSet>" if name else ""
    return (f"<item><instanceId>{instance_id}</instanceId><instanceType>t3.small</instanceType>"
            f"<instanceState><name>{state}</name></instanceState><launchTime>2026-12-01T00:00:00.000Z</launchTime>"
            f"<groupSet><item><groupId>sg-1</groupId></item></groupSet>{tags}</item>")


def _instances_page(instances, token=""):
    next_token = f"<nextToken>{token}</nextToken>" if token else ""
    return (f"<DescribeInstancesResponse{NS}><reservationSet><item><instancesSet>{''.join(instances)}"
            f"</instancesSet></item></reservationSet>{next_token}</DescribeInstancesResponse>")


ELBV2_NS = ' xmlns="http://elasticloadbalancing.amazonaws.com/doc/2015-12-01/"'


def _lb(name, kind="network"):
    return (f"<member><LoadBalancerName>{name}</LoadBalancerName><Type>{kind}</Type><Scheme>internet-facing</Scheme>"
            f"<State><Code>active</Code></State><CreatedTime>2026-12-07T10:00:00Z</CreatedTime></member>")


def _lb_page(members, marker=""):
    next_marker = f"<NextMarker>{marker}</NextMarker>" if marker else ""
    return (f"<DescribeLoadBalancersResponse{ELBV2_NS}><DescribeLoadBalancersResult><LoadBalancers>{''.join(members)}"
            f"</LoadBalancers>{next_marker}</DescribeLoadBalancersResult></DescribeLoadBalancersResponse>")


CLASSIC = ("<DescribeLoadBalancersResponse><DescribeLoadBalancersResult><LoadBalancerDescriptions>"
           "<member><LoadBalancerName>a1b2</LoadBalancerName><CreatedTime>2026-11-01T00:00:00Z</CreatedTime></member>"
           "</LoadBalancerDescriptions></DescribeLoadBalancersResult></DescribeLoadBalancersResponse>")


def _volumes_page(volumes, token=""):
    items = "".join(f"<item><volumeId>{v}</volumeId><size>8</size><volumeType>gp3</volumeType>"
                    f"<createTime>2026-12-02T00:00:00.000Z</createTime><status>available</status></item>" for v in volumes)
    items += "<item><volumeId>vol-in-use</volumeId><size>8</size><volumeType>gp3</volumeType><status>in-use</status></item>"
    next_token = f"<nextToken>{token}</nextToken>" if token else ""
    return f"<DescribeVolumesResponse{NS}><volumeSet>{items}</volumeSet>{next_token}</DescribeVolumesResponse>"


ADDRESSES = (f"<DescribeAddressesResponse{NS}><addressesSet>"
             "<item><publicIp>3.3.3.3</publicIp><allocationId>eipalloc-idle</allocationId></item>"
             "<item><publicIp>4.4.4.4</publicIp><allocationId>eipalloc-used</allocationId>"
             "<associationId>eipassoc-1</associationId></item></addressesSet></DescribeAddressesResponse>")
NATS = (f"<DescribeNatGatewaysResponse{NS}><natGatewaySet>"
        "<item><natGatewayId>nat-1</natGatewayId><state>available</state><vpcId>vpc-1</vpcId></item>"
        "<item><natGatewayId>nat-2</natGatewayId><state>pending</state><vpcId>vpc-1</vpcId></item>"
        "<item><natGatewayId>nat-gone</natGatewayId><state>deleted</state><vpcId>vpc-1</vpcId></item>"
        "</natGatewaySet></DescribeNatGatewaysResponse>")
IDENTITY = ("<GetCallerIdentityResponse xmlns=\"https://sts.amazonaws.com/doc/2011-06-15/\"><GetCallerIdentityResult>"
            "<Arn>arn:aws:sts::123456789012:assumed-role/flixtube-pod-inspector-role/eks-x</Arn>"
            "<Account>123456789012</Account></GetCallerIdentityResult></GetCallerIdentityResponse>")


def _ce_page(results, token=None):
    page = {"ResultsByTime": [{"TimePeriod": {"Start": day, "End": day}, "Groups": [
        {"Keys": [key], "Metrics": {"UnblendedCost": {"Amount": amount, "Unit": "USD"}}} for key, amount in groups]}
        for day, groups in results]}
    if token:
        page["NextPageToken"] = token
    return page


class _Account:
    """A whole fake account: answers every call the audit makes; tests change pieces of it."""

    def __init__(self):
        self.instances = [[_instance("i-1", "web"), _instance("i-2"), _instance("i-stopped", "old", "stopped")],
                          [_instance("i-3", "worker")]]
        self.lbs = [[_lb("k8s-llm-litellmu")], [_lb("k8s-podinsp-public")]]
        self.volumes = [["vol-1"], ["vol-2"]]
        self.clusters = [{"clusters": ["flixtube"], "nextToken": "page/2"}, {"clusters": ["other"]}]
        self.costs = [_ce_page([("2026-12-07", [("Amazon EC2", "1.25"), ("Tax", "0")])], token="t2"),
                      _ce_page([("2026-12-08", [("Amazon EKS", "2.40")])])]
        self.fail = {}  # action or target -> (status, body, content type)

    def __call__(self, request):
        form, headers = request["form"], request["headers"]
        key = form.get("Action") or headers.get("X-Amz-Target") or request["path"].split("?")[0]
        if key in self.fail:
            return self.fail[key]
        if form.get("Action") == "DescribeInstances":
            second = bool(form.get("NextToken"))
            return 200, _instances_page(self.instances[1 if second else 0], "" if second else "tok2"), "text/xml"
        if form.get("Action") == "DescribeLoadBalancers" and form.get("Version") == "2015-12-01":
            second = bool(form.get("Marker"))
            return 200, _lb_page(self.lbs[1 if second else 0], "" if second else "m2"), "text/xml"
        if form.get("Action") == "DescribeLoadBalancers":
            return 200, CLASSIC, "text/xml"
        if form.get("Action") == "DescribeVolumes":
            second = bool(form.get("NextToken"))
            return 200, _volumes_page(self.volumes[1 if second else 0], "" if second else "v2"), "text/xml"
        if form.get("Action") == "DescribeAddresses":
            return 200, ADDRESSES, "text/xml"
        if form.get("Action") == "DescribeNatGateways":
            return 200, NATS, "text/xml"
        if form.get("Action") == "GetCallerIdentity":
            return 200, IDENTITY, "text/xml"
        if headers.get("X-Amz-Target") == audit.CE_TARGET:
            body = json.loads(request["body"])
            return 200, json.dumps(self.costs[1 if body.get("NextPageToken") else 0]), "application/json"
        if request["path"].startswith("/clusters"):
            return 200, json.dumps(self.clusters[1 if "nextToken=" in request["path"] else 0]), "application/json"
        return 404, "<Error><Code>Unknown</Code><Message>unexpected call</Message></Error>", "text/xml"


@pytest.fixture
def account(fake):
    fake.respond = _Account()
    return fake.respond


def _forms(fake, action):
    return [r["form"] for r in fake.requests if r["form"].get("Action") == action]


def test_checks_are_in_the_approved_order():
    assert [c.id for c in audit.CHECKS] == ["ec2_running", "load_balancers", "classic_elbs", "ebs_available",
                                            "elastic_ips", "nat_gateways", "eks_clusters"]
    assert all(c.title for c in audit.CHECKS)


def test_ec2_running_filters_and_pages(fake, account):
    items = audit.ec2_running(_client(fake), "eu-west-1")
    assert items == [
        {"id": "i-1", "type": "t3.small", "name": "web", "launched": "2026-12-01T00:00:00.000Z"},
        {"id": "i-2", "type": "t3.small", "name": "", "launched": "2026-12-01T00:00:00.000Z"},
        {"id": "i-3", "type": "t3.small", "name": "worker", "launched": "2026-12-01T00:00:00.000Z"},
    ]
    first, second = _forms(fake, "DescribeInstances")
    assert first["Filter.1.Name"] == "instance-state-name" and first["Filter.1.Value.1"] == "running"
    assert first["Version"] == "2016-11-15" and "NextToken" not in first and second["NextToken"] == "tok2"


def test_load_balancers_maps_fields_and_pages(fake, account):
    assert audit.load_balancers(_client(fake), "eu-west-1") == [
        {"name": "k8s-llm-litellmu", "type": "network", "scheme": "internet-facing", "state": "active",
         "created": "2026-12-07T10:00:00Z"},
        {"name": "k8s-podinsp-public", "type": "network", "scheme": "internet-facing", "state": "active",
         "created": "2026-12-07T10:00:00Z"},
    ]
    assert [f.get("Marker") for f in _forms(fake, "DescribeLoadBalancers")] == [None, "m2"]


def test_classic_elbs_maps_fields(fake, account):
    assert audit.classic_elbs(_client(fake), "eu-west-1") == [{"name": "a1b2", "created": "2026-11-01T00:00:00Z"}]
    assert _forms(fake, "DescribeLoadBalancers")[0]["Version"] == "2012-06-01"


def test_ebs_available_filters_and_pages(fake, account):
    items = audit.ebs_available(_client(fake), "eu-west-1")
    assert [i["id"] for i in items] == ["vol-1", "vol-2"]
    assert items[0] == {"id": "vol-1", "size_gib": "8", "type": "gp3", "created": "2026-12-02T00:00:00.000Z"}
    first = _forms(fake, "DescribeVolumes")[0]
    assert (first["Filter.1.Name"], first["Filter.1.Value.1"]) == ("status", "available")


def test_elastic_ips_marks_idle(fake, account):
    assert audit.elastic_ips(_client(fake), "eu-west-1") == [
        {"ip": "3.3.3.3", "allocation": "eipalloc-idle", "idle": "yes"},
        {"ip": "4.4.4.4", "allocation": "eipalloc-used", "idle": "no"},
    ]


def test_nat_gateways_filters_and_maps(fake, account):
    assert audit.nat_gateways(_client(fake), "eu-west-1") == [
        {"id": "nat-1", "state": "available", "vpc": "vpc-1"}, {"id": "nat-2", "state": "pending", "vpc": "vpc-1"}]
    form = _forms(fake, "DescribeNatGateways")[0]
    assert (form["Filter.1.Name"], form["Filter.1.Value.1"], form["Filter.1.Value.2"]) == ("state", "available", "pending")


def test_eks_clusters_follows_next_token(fake, account):
    assert audit.eks_clusters(_client(fake), "eu-west-1") == [{"name": "flixtube"}, {"name": "other"}]
    assert [r["path"] for r in fake.requests] == ["/clusters", "/clusters?nextToken=page%2F2"]


def test_cost_rows_pages_and_omits_zero(fake, account):
    rows = audit.cost_rows(_client(fake), "SERVICE", date(2026, 11, 30), date(2026, 12, 9))
    assert rows == [{"date": "2026-12-07", "key": "Amazon EC2", "amount": "1.25"},
                    {"date": "2026-12-08", "key": "Amazon EKS", "amount": "2.40"}]
    first, second = (json.loads(r["body"]) for r in fake.requests)
    assert first == {"TimePeriod": {"Start": "2026-11-30", "End": "2026-12-09"}, "Granularity": "DAILY",
                     "Metrics": ["UnblendedCost"], "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}]}
    assert "Filter" not in first and second["NextPageToken"] == "t2"
    assert all(r["headers"]["X-Amz-Target"] == "AWSInsightsIndexService.GetCostAndUsage" for r in fake.requests)
    # With the usage-only filter, every page carries it.
    fake.requests.clear()
    assert audit.cost_rows(_client(fake), "SERVICE", date(2026, 11, 30), date(2026, 12, 9), audit.USAGE_ONLY) == rows
    first, second = (json.loads(r["body"]) for r in fake.requests)
    assert first["Filter"] == second["Filter"] == audit.USAGE_ONLY
    assert audit.USAGE_ONLY == {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
    assert second["NextPageToken"] == "t2"


def test_run_audit_report_shape_and_dates(fake, account):
    report = audit.run_audit(_client(fake), ["eu-west-1", "ap-east-1"], date(2026, 12, 8))
    assert set(report) == {"generated", "regions", "identity", "cost_by_service", "cost_by_usage_type",
                           "credit_summary", "inventory", "today"}
    assert report["today"] == "2026-12-08"
    assert report["cost_by_service"]["days"] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04",
                                                 "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]
    assert report["cost_by_usage_type"]["days"] == ["2026-12-07", "2026-12-08"]
    summary = report["credit_summary"]
    assert (summary["start"], summary["end"], summary["error"]) == ("2026-11-30", "2026-12-09", None)
    assert all(isinstance(summary[key], float) for key in ("usage", "credits", "refunds", "net"))
    assert report["generated"].endswith("+00:00") and report["regions"] == ["eu-west-1", "ap-east-1"]
    assert report["identity"] == {"account": "123456789012",
                                  "arn": "arn:aws:sts::123456789012:assumed-role/flixtube-pod-inspector-role/eks-x",
                                  "error": None}
    assert (report["cost_by_service"]["start"], report["cost_by_service"]["end"]) == ("2026-11-30", "2026-12-09")
    assert (report["cost_by_usage_type"]["start"], report["cost_by_usage_type"]["end"]) == ("2026-12-07", "2026-12-09")
    assert report["cost_by_service"]["error"] is None and len(report["cost_by_service"]["rows"]) == 2
    assert [r["region"] for r in report["inventory"]] == ["eu-west-1", "ap-east-1"]
    checks = report["inventory"][0]["checks"]
    assert [c["id"] for c in checks] == [c.id for c in audit.CHECKS]
    assert {c["id"]: c["count"] for c in checks} == {"ec2_running": 3, "load_balancers": 2, "classic_elbs": 1,
                                                     "ebs_available": 2, "elastic_ips": 2, "nat_gateways": 2,
                                                     "eks_clusters": 2}
    assert all(set(c) == {"id", "title", "count", "items", "error"} and c["error"] is None for c in checks)
    json.dumps(report)  # the route sends it as JSON


def test_run_audit_isolates_section_errors(fake, account):
    denied = (403, "<Response><Errors><Error><Code>UnauthorizedOperation</Code><Message>denied</Message></Error>"
                   "</Errors></Response>", "text/xml")
    account.fail = {"DescribeInstances": denied, "GetCallerIdentity": denied,
                    audit.CE_TARGET: (400, '{"__type": "AccessDeniedException", "message": "no ce"}', "application/json")}
    report = audit.run_audit(_client(fake), ["eu-west-1"], date(2026, 12, 8))
    checks = {c["id"]: c for c in report["inventory"][0]["checks"]}
    assert checks["ec2_running"]["count"] == 0 and "UnauthorizedOperation" in checks["ec2_running"]["error"]
    assert checks["ebs_available"]["count"] == 2 and checks["ebs_available"]["error"] is None
    assert "UnauthorizedOperation" in report["identity"]["error"]
    assert "AccessDeniedException" in report["cost_by_service"]["error"] and report["cost_by_service"]["rows"] == []


def test_run_audit_with_no_credentials_still_returns_a_report(fake, account):
    report = audit.run_audit(aws.AwsClient({"AWS_ENDPOINT_URL": fake.url}), ["eu-west-1"], date(2026, 12, 8))
    assert "no AWS credentials" in report["identity"]["error"]
    assert all("no AWS credentials" in c["error"] for c in report["inventory"][0]["checks"])
    assert fake.requests == []


def test_run_audit_does_not_return_credentials(fake, account):
    client = _client(fake, AWS_SESSION_TOKEN="SESSION-TOKEN-SENTINEL")
    report = json.dumps(audit.run_audit(client, ["eu-west-1"], date(2026, 12, 8)))
    assert "SECRET-KEY-SENTINEL" not in report and "SESSION-TOKEN-SENTINEL" not in report


def test_script_copy_is_the_owners_script_after_two_comment_lines():
    lines = (ROOT / "scripts" / "aws-cost-audit.ps1").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# ") and lines[1].startswith("# ") and "pod-inspector/audit.py" in lines[0]
    assert lines[2] == "# aws-cost-audit.ps1 - final: JSON output + compact parsing, no wide tables, no pager"
    body = "\n".join(lines[2:])
    for command in ("aws sts get-caller-identity", "aws ce get-cost-and-usage", "--group-by \"Type=DIMENSION,Key=$groupKey\"",
                    'foreach ($r in @("eu-west-1","ap-east-1"))', "aws ec2 describe-instances", "aws elbv2 describe-load-balancers",
                    "aws elb describe-load-balancers", "aws ec2 describe-volumes", "aws ec2 describe-addresses",
                    "aws ec2 describe-nat-gateways", "aws eks list-clusters"):
        assert command in body, command
    raw = (ROOT / "scripts" / "aws-cost-audit.ps1").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")  # CRLF only, as the owner's file
    text = raw.decode("utf-8")
    assert '{"Not":{"Dimensions":{"Key":"RECORD_TYPE","Values":["Credit","Refund"]}}}' in text
    assert "$env:TEMP\\ce-filter.json" in text and "Out-File -FilePath $filterFile -Encoding ascii" in text
    assert '--filter "file://$filterFile"' in text


def test_script_has_usage_only_filter_and_summary_commands():
    text = (ROOT / "scripts" / "aws-cost-audit.ps1").read_text(encoding="utf-8")
    for call in ('Show-CostBy "SERVICE"    $start $end  "[1] Daily usage by service (before credits)" $true',
                 'Show-CostBy "USAGE_TYPE" $y     $end  "[2] Yesterday and today so far by usage type (before credits)" $true',
                 'Show-CostBy "RECORD_TYPE" $start $end "[3] Usage, credits and refunds" $false',
                 "function Show-CostBy($groupKey, $from, $to, $title, $usageOnly)"):
        assert call in text, call
    # The script's filter is the app's.
    assert json.dumps(audit.USAGE_ONLY, separators=(",", ":")) in text


# ---------------------------------------------------------------- usage before credits

class _CeClient:
    """Answers Cost Explorer calls from a list of pages and records each body; anything else goes to `other`."""

    def __init__(self, pages, other=None, fail_on=None):
        self.pages, self.bodies, self.other, self.fail_on = list(pages), [], other, fail_on

    def json(self, service, region, target, body):
        self.bodies.append(body)
        if self.fail_on == len(self.bodies):
            raise RuntimeError("denied")
        return self.pages.pop(0) if self.pages else {"ResultsByTime": []}

    def query(self, *args):
        return self.other.query(*args)

    def rest(self, *args):
        return self.other.rest(*args)


def test_credit_summary_sums_rounds_and_groups():
    client = _CeClient([_ce_page([("2026-12-07", [("Usage", "1.23456"), ("Tax", "0.5"), ("Credit", "-0.3"),
                                                  ("Refund", "-0.2")])])])
    summary = audit.credit_summary(client, date(2026, 11, 30), date(2026, 12, 9))
    assert summary == {"usage": 1.7346, "credits": -0.3, "refunds": -0.2, "net": 1.2346}
    [body] = client.bodies
    assert "Filter" not in body and body["GroupBy"] == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]


def test_credit_summary_missing_credit_and_refund():
    client = _CeClient([_ce_page([("2026-12-07", [("Usage", "1.0"), ("Tax", "0.5")])])])
    assert audit.credit_summary(client, date(2026, 11, 30), date(2026, 12, 9)) == {
        "usage": 1.5, "credits": 0.0, "refunds": 0.0, "net": 1.5}


def test_credit_summary_on_a_free_plan_account_nets_to_about_zero():
    # What the owner's account showed: each service's usage cancelled by an equal credit.
    client = _CeClient([_ce_page([("2026-12-07", [("Usage", "2.9123"), ("Credit", "-2.9123")])])])
    assert audit.credit_summary(client, date(2026, 11, 30), date(2026, 12, 9)) == {
        "usage": 2.9123, "credits": -2.9123, "refunds": 0.0, "net": 0.0}


def test_run_audit_cost_sections_send_usage_only(fake, account):
    client = _CeClient([], other=_client(fake))
    audit.run_audit(client, ["eu-west-1"], date(2026, 12, 8))
    service, usage, summary = client.bodies
    assert service["Filter"] == audit.USAGE_ONLY and service["GroupBy"][0]["Key"] == "SERVICE"
    assert usage["Filter"] == audit.USAGE_ONLY and usage["GroupBy"][0]["Key"] == "USAGE_TYPE"
    assert "Filter" not in summary and summary["GroupBy"] == [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}]
    assert summary["TimePeriod"] == service["TimePeriod"] == {"Start": "2026-11-30", "End": "2026-12-09"}


def test_run_audit_summary_error_is_local(fake, account):
    page = _ce_page([("2026-12-07", [("Amazon EC2", "1.25")])])
    client = _CeClient([page, page], other=_client(fake), fail_on=3)
    report = audit.run_audit(client, ["eu-west-1"], date(2026, 12, 8))
    assert report["credit_summary"] == {"start": "2026-11-30", "end": "2026-12-09", "usage": 0.0, "credits": 0.0,
                                        "refunds": 0.0, "net": 0.0, "error": "denied"}
    for section in ("cost_by_service", "cost_by_usage_type"):
        assert report[section]["error"] is None and report[section]["rows"], section


def test_an_error_without_a_message_still_reads_as_an_error(fake, account):
    class Silent(_CeClient):
        def json(self, service, region, target, body):
            raise RuntimeError()
    report = audit.run_audit(Silent([], other=_client(fake)), ["eu-west-1"], date(2026, 12, 8))
    assert report["credit_summary"]["error"] == "RuntimeError"
    assert report["cost_by_service"]["error"] == "RuntimeError"


# ---------------------------------------------------------------- today so far, and inclusive days

def test_costs_days_are_inclusive_and_empty_when_not_increasing(monkeypatch):
    monkeypatch.setattr(audit, "cost_rows", lambda *args, **kwargs: [])
    section = audit._costs(object(), "SERVICE", date(2026, 11, 30), date(2026, 12, 9), None)
    assert section["days"] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05",
                               "2026-12-06", "2026-12-07", "2026-12-08"]
    assert audit._costs(object(), "SERVICE", date(2026, 12, 9), date(2026, 12, 9), None)["days"] == []


def test_costs_error_path_still_has_days(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("denied")
    monkeypatch.setattr(audit, "cost_rows", boom)
    section = audit._costs(object(), "USAGE_TYPE", date(2026, 12, 7), date(2026, 12, 9), None)
    assert section["days"] == ["2026-12-07", "2026-12-08"] and section["error"] == "denied" and section["rows"] == []


def test_run_audit_asks_for_yesterday_and_today_in_three_requests(fake, account):
    client = _CeClient([], other=_client(fake))
    report = audit.run_audit(client, ["eu-west-1"], date(2026, 12, 8))
    assert len(client.bodies) == 3  # still three Cost Explorer requests a run
    [usage] = [b for b in client.bodies if b["GroupBy"][0]["Key"] == "USAGE_TYPE"]
    assert usage["TimePeriod"] == {"Start": "2026-12-07", "End": "2026-12-09"}
    assert report["cost_by_usage_type"]["days"] == ["2026-12-07", "2026-12-08"] and report["today"] == "2026-12-08"


def test_script_usage_type_call_covers_yesterday_and_today():
    raw = (ROOT / "scripts" / "aws-cost-audit.ps1").read_bytes()
    text = raw.decode("utf-8")
    assert "[2] Yesterday usage by usage type (before credits)" not in text
    assert '$end   = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")' in text
    assert '$y     = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")' in text
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
