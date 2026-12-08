"""AWS assist UI: a read-only page that draws the cluster's AWS resources and their real connections.

Standard library only. Locally, with read-only AWS keys in the environment:

    AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... python3 aws-assist-ui/app.py   # http://127.0.0.1:8080/

In the cluster, AWS credentials come from EKS Pod Identity. graph.py collects; aws.py (the pod inspector's) signs.
"""
from __future__ import annotations

import base64
import hmac
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CACHE_SECONDS = 60.0  # the graph's AWS calls are free, but there is no need to repeat them on every view
_REGION_RE = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]")  # as the pod inspector's AUDIT_REGIONS


@dataclass(frozen=True)
class Settings:
    port: int
    token: str
    regions: list


def _parse_regions(value) -> list:
    regions = [entry.strip() for entry in (value or "").split(",") if entry.strip()]
    for entry in regions:
        if not _REGION_RE.fullmatch(entry):
            raise ValueError(f"invalid REGIONS entry: {entry}")
    return regions or ["eu-west-1"]


def load_settings(env) -> Settings:
    port = int(env.get("PORT", "8080"))
    if not 0 <= port <= 65535:
        raise ValueError(f"PORT out of range: {port}")
    return Settings(port=port, token=env.get("ASSIST_UI_TOKEN", ""), regions=_parse_regions(env.get("REGIONS", "eu-west-1")))


ROUTES = ("/healthz", "/", "/api/graph")


def make_handler(settings: Settings, page: str, collect=None):
    lock = threading.Lock()
    cache = {"value": None, "at": 0.0}

    class Handler(BaseHTTPRequestHandler):
        server_version = "aws-assist-ui"
        sys_version = ""

        def __getattr__(self, name):
            # BaseHTTPRequestHandler looks up do_<METHOD>; every method goes through _handle (non-GET -> 405).
            if name.startswith("do_"):
                return lambda: self._handle(name[3:])
            raise AttributeError(name)

        def _handle(self, method):
            path = urlsplit(self.path).path
            if method != "GET":
                return self._send(405, {"error": "method not allowed"})
            if path not in ROUTES:
                return self._send(404, {"error": "not found"})
            if path == "/healthz":
                return self._send(200, {"status": "ok"})
            if settings.token and not self._authorized():
                return self._send(401, {"error": "unauthorized"}, extra_headers={"WWW-Authenticate": 'Basic realm="aws-assist-ui"'})
            if path == "/":
                return self._send(200, page, "text/html; charset=utf-8")
            if collect is None:
                return self._send(503, {"error": "collection unavailable"})
            refresh = parse_qs(urlsplit(self.path).query).get("refresh", [""])[0] == "1"
            asked = time.monotonic()
            with lock:  # one collection at a time; a request that waited gets the result that just arrived
                fresh = cache["value"] is not None and time.monotonic() - cache["at"] < CACHE_SECONDS
                collected_while_waiting = cache["value"] is not None and cache["at"] >= asked
                if (refresh and not collected_while_waiting) or not fresh:
                    try:
                        cache["value"], cache["at"] = collect(), time.monotonic()
                    except Exception:  # noqa: BLE001 - graph.collect keeps AWS errors per region; this is a last resort
                        return self._send(502, {"error": "collection failed"})
                value = cache["value"]
            return self._send(200, value)

        def _authorized(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Basic "):
                return False
            try:
                decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return False
            _, sep, password = decoded.partition(":")
            return bool(sep) and hmac.compare_digest(password.encode("utf-8"), settings.token.encode("utf-8"))

        def _send(self, status, payload, content_type="application/json; charset=utf-8", extra_headers=None):
            body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self._access_log(urlsplit(self.path).path, status)  # before the body, so a reader of the reply sees it
            if self.command != "HEAD":
                self.wfile.write(body)

        def _access_log(self, path, status):
            line = f"{self.command} {path} {status}"  # never the query or a header
            log = getattr(self.server, "access_log", None)
            if isinstance(log, list):
                log.append(line)
            else:
                sys.stderr.write(line + "\n")

        def log_message(self, format, *args):
            pass

    return Handler


def main() -> None:
    settings = load_settings(os.environ)
    here = Path(__file__).resolve().parent
    try:
        import aws
    except ModuleNotFoundError:  # run from the repository: the AWS client is the pod inspector's
        sys.path.insert(0, str(here.parent / "pod-inspector"))
        import aws
    sys.path.insert(0, str(here))
    import graph

    client = aws.AwsClient(os.environ)
    page = (here / "index.html").read_text(encoding="utf-8")
    handler = make_handler(settings, page, lambda: graph.collect(client, settings.regions))
    server = ThreadingHTTPServer(("0.0.0.0", settings.port), handler)
    print(f"aws-assist-ui listening on port {settings.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
