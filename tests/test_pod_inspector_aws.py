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
