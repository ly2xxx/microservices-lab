"""A small, read-only AWS client for the pod inspector's cost audit: SigV4 signing, credentials, three call styles.

Standard library only. Credentials come from EKS Pod Identity in the cluster, or from AWS_ACCESS_KEY_ID /
AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN locally. AWS_ENDPOINT_URL replaces every host (tests, local fakes).
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

TIMEOUT_SECONDS = 20
REFRESH_BEFORE_EXPIRY_SECONDS = 300


@dataclass
class Credentials:
    access_key: str
    secret_key: str
    token: Optional[str]
    expires: Optional[int]  # epoch seconds; None for keys that do not expire


class AwsError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


# ---------------------------------------------------------------- credentials

def load_credentials(env) -> Credentials:
    """EKS Pod Identity first, then the usual environment keys."""
    uri = env.get("AWS_CONTAINER_CREDENTIALS_FULL_URI")
    if uri:
        request = urllib.request.Request(uri, method="GET")
        token_file = env.get("AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE")
        authorization = None
        if token_file:
            try:
                with open(token_file, encoding="utf-8") as handle:
                    authorization = handle.read().rstrip("\n")
            except OSError as exc:
                raise AwsError(0, "CredentialsError", f"cannot read the Pod Identity token file: {exc}") from None
        elif env.get("AWS_CONTAINER_AUTHORIZATION_TOKEN"):
            authorization = env["AWS_CONTAINER_AUTHORIZATION_TOKEN"]
        if authorization:
            request.add_header("Authorization", authorization)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                data = json.loads(response.read().decode("utf-8"))
            expiration = datetime.strptime(data["Expiration"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            return Credentials(data["AccessKeyId"], data["SecretAccessKey"], data.get("Token"), int(expiration.timestamp()))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AwsError(0, "CredentialsError", f"Pod Identity credentials unavailable: {exc}") from None
    if env.get("AWS_ACCESS_KEY_ID") and env.get("AWS_SECRET_ACCESS_KEY"):
        return Credentials(env["AWS_ACCESS_KEY_ID"], env["AWS_SECRET_ACCESS_KEY"], env.get("AWS_SESSION_TOKEN") or None, None)
    raise AwsError(0, "CredentialsError", "no AWS credentials")


# ---------------------------------------------------------------- SigV4

def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def sign(method: str, url: str, headers: dict, body: bytes, creds: Credentials, region: str, service: str,
         amz_date: str) -> dict:
    """AWS Signature Version 4: returns a copy of headers with X-Amz-Date, the token header and Authorization."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path or "/", safe="/-_.~")
    pairs = sorted((urllib.parse.quote(k, safe="-_.~"), urllib.parse.quote(v, safe="-_.~"))
                   for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    query = "&".join(f"{k}={v}" for k, v in pairs)
    signed = {"host": parts.netloc, "x-amz-date": amz_date}
    if creds.token is not None:
        signed["x-amz-security-token"] = creds.token
    names = sorted(signed)
    canonical = "\n".join([
        method, path, query,
        "".join(f"{name}:{signed[name].strip()}\n" for name in names),
        ";".join(names),
        hashlib.sha256(body).hexdigest(),
    ])
    scope = f"{amz_date[:8]}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    key = _hmac(_hmac(_hmac(_hmac(("AWS4" + creds.secret_key).encode("utf-8"), amz_date[:8]), region), service),
                "aws4_request")
    signature = hmac.new(key, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    result = dict(headers)
    result["X-Amz-Date"] = amz_date
    if creds.token is not None:
        result["X-Amz-Security-Token"] = creds.token
    result["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={creds.access_key}/{scope}, "
                               f"SignedHeaders={';'.join(names)}, Signature={signature}")
    return result


# ---------------------------------------------------------------- XML helpers (namespaces ignored)

def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def find_all(element, name) -> list:
    return [e for e in element.iter() if e is not element and _local(e.tag) == name]


def text(element, name) -> str:
    for found in find_all(element, name):
        return (found.text or "").strip()
    return ""


# ---------------------------------------------------------------- the client

class AwsClient:
    """query (EC2, ELB, STS: form POST, XML), json (Cost Explorer: JSON 1.1) and rest (EKS: GET JSON)."""

    def __init__(self, env) -> None:
        self.env = env
        self._endpoint = env.get("AWS_ENDPOINT_URL")
        self._creds = None

    def _credentials(self) -> Credentials:
        creds = self._creds
        if creds is None or (creds.expires is not None and creds.expires - int(time.time()) < REFRESH_BEFORE_EXPIRY_SECONDS):
            creds = self._creds = load_credentials(self.env)
        return creds

    def _url(self, service: str, region: str, path: str) -> str:
        if self._endpoint:
            return self._endpoint.rstrip("/") + (path or "/")
        if service == "ce":
            return f"https://ce.us-east-1.amazonaws.com{path}"
        return f"https://{service}.{region}.amazonaws.com{path}"

    def query(self, service: str, region: str, params: dict):
        body = urllib.parse.urlencode(params).encode("utf-8")
        status, data = self._call("POST", service, region, "/", body,
                                  {"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"})
        root = _parse_xml(status, data)
        if status >= 400:
            raise AwsError(status, text(root, "Code"), text(root, "Message"))
        return root

    def json(self, service: str, region: str, target: str, body: dict) -> dict:
        status, data = self._call("POST", service, region, "/", json.dumps(body).encode("utf-8"),
                                  {"Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": target})
        return _parse_json(status, data)

    def rest(self, service: str, region: str, path: str) -> dict:
        status, data = self._call("GET", service, region, path, b"", {})
        return _parse_json(status, data)

    def _call(self, method, service, region, path, body, headers):
        url = self._url(service, region, path)
        sign_region = "us-east-1" if service == "ce" else region
        amz_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        headers = sign(method, url, headers, body, self._credentials(), sign_region, service, amz_date)
        parts = urllib.parse.urlsplit(url)
        connection_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        connection = connection_class(parts.netloc, timeout=TIMEOUT_SECONDS)
        try:
            target = parts.path or "/"
            if parts.query:
                target += "?" + parts.query
            connection.request(method, target, body=body or None, headers=headers)
            response = connection.getresponse()
            return response.status, response.read()
        except OSError as exc:
            raise AwsError(0, "ConnectionError", f"{parts.netloc} unreachable: {exc}") from None
        finally:
            connection.close()


def _parse_xml(status, data):
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise AwsError(status, "InvalidResponse", data[:200].decode("utf-8", "replace")) from None


def _parse_json(status, data) -> dict:
    try:
        obj = json.loads(data.decode("utf-8")) if data else {}
    except ValueError:
        raise AwsError(status, "InvalidResponse", data[:200].decode("utf-8", "replace")) from None
    if status >= 400:
        obj = obj if isinstance(obj, dict) else {}
        raise AwsError(status, str(obj.get("__type", "")), str(obj.get("message") or obj.get("Message") or ""))
    return obj
