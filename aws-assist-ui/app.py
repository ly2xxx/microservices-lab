"""AWS assist UI: a read-only page that draws the cluster's AWS resources and their real connections, and the tutor's
learners and their history (docs/aws-assist-tutor.md). http.server, plus pydantic and psycopg (requirements.txt) for
models.py and store.py. Locally, with read-only AWS keys in the environment:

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
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))  # models.py and store.py sit beside this file
from models import Learner  # noqa: E402
from store import DuplicateLearner, PostgresStore, Store  # noqa: E402

MAX_BODY = 64 * 1024  # bytes of a JSON request body
LEARNER_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
_DISABLE_RE = re.compile(r"^/api/admin/learners/([^/]+)/disable$")
CACHE_SECONDS = 60.0  # the graph's AWS calls are free, but there is no need to repeat them on every view
_REGION_RE = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]")  # as the pod inspector's AUDIT_REGIONS


@dataclass(frozen=True)
class Settings:
    port: int
    token: str
    regions: list
    database_url: str = ""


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
    return Settings(port=port, token=env.get("ASSIST_UI_TOKEN", ""), regions=_parse_regions(env.get("REGIONS", "eu-west-1")),
                    database_url=env.get("DATABASE_URL", ""))


ROUTES = ("/healthz", "/", "/api/graph")


def make_handler(settings: Settings, page: str, collect=None, store: Store | None = None):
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
            if method == "GET" and path in ("/api/me", "/api/admin/learners"):
                return self._learner_get(path)
            if method == "POST" and (path == "/api/admin/learners" or _DISABLE_RE.match(path)):
                return self._learner_post(path)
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

        # ------------------------------------------------ learners (the history store; admin = ASSIST_UI_TOKEN)

        def _basic_credentials(self):
            """(user, password) from a Basic Authorization header, or None."""
            header = self.headers.get("Authorization", "")
            if not header.startswith("Basic "):
                return None
            try:
                decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return None
            user, sep, password = decoded.partition(":")
            return (user, password) if sep else None

        def _is_admin(self) -> bool:
            credentials = self._basic_credentials()
            return bool(settings.token) and credentials is not None and hmac.compare_digest(
                credentials[1].encode("utf-8"), settings.token.encode("utf-8"))

        def _current_learner(self) -> Learner | None:
            credentials = self._basic_credentials()
            if store is None or credentials is None:
                return None
            return store.verify_token(*credentials)

        def _history_unavailable(self) -> bool:
            if store is None:
                self._send(503, {"error": "history store unavailable"})
                return True
            return False

        def _require_admin(self) -> bool:
            """True for the admin; otherwise sends 403 (a learner) or 401 (anyone else) and returns False."""
            if self._is_admin():
                return True
            if self._current_learner() is not None:
                self._send(403, {"error": "forbidden"})
            else:
                self._send(401, {"error": "unauthorized"}, extra_headers={"WWW-Authenticate": 'Basic realm="aws-assist-ui"'})
            return False

        def _json_body(self):
            """The request's JSON object, or None after sending 413 or 400."""
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = -1
            if length < 0:
                self._send(400, {"error": "invalid json"})
                return None
            if length > MAX_BODY:
                self._send(413, {"error": "request body too large"})
                return None
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = None
            if not isinstance(body, dict):
                self._send(400, {"error": "invalid json"})
                return None
            return body

        def _learner_get(self, path):
            if self._history_unavailable():
                return None
            if path == "/api/me":
                if self._is_admin():
                    return self._send(200, {"name": None, "admin": True})
                learner = self._current_learner()
                if learner is not None:
                    return self._send(200, {"name": learner.name, "admin": False})
                if self.headers.get("Authorization"):
                    return self._send(401, {"error": "invalid credentials"})
                return self._send(200, {"name": None, "admin": False})
            if self._require_admin():
                return self._send(200, [{"name": learner.name, "disabled": learner.disabled} for learner in store.list_learners()])
            return None

        def _learner_post(self, path):
            if self._history_unavailable() or not self._require_admin():
                return None
            match = _DISABLE_RE.match(path)
            if match:
                name = unquote(match.group(1))
                if not LEARNER_NAME_RE.fullmatch(name):
                    return self._send(400, {"error": "invalid name"})
                if store.disable_learner(name) is None:
                    return self._send(404, {"error": "learner not found"})
                return self._send(200, {})
            body = self._json_body()
            if body is None:
                return None
            name = body.get("name")
            if not isinstance(name, str) or not LEARNER_NAME_RE.fullmatch(name):
                return self._send(400, {"error": "invalid name"})
            try:
                learner, token = store.create_learner(name)
            except DuplicateLearner:
                return self._send(409, {"error": "learner exists"})
            except ValueError:
                return self._send(400, {"error": "invalid name"})
            return self._send(201, {"name": learner.name, "token": token})  # the only time the token is shown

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
    history = PostgresStore(settings.database_url) if settings.database_url else None  # applies schema.sql
    handler = make_handler(settings, page, lambda: graph.collect(client, settings.regions), store=history)
    server = ThreadingHTTPServer(("0.0.0.0", settings.port), handler)
    print(f"aws-assist-ui listening on port {settings.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
