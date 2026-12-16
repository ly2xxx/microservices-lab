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
import logging
import os
import re
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, urlsplit

import psycopg
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))  # models.py and store.py sit beside this file
import corpus  # noqa: E402
import mcptools  # noqa: E402
import tutor  # noqa: E402
from models import Learner, LoginRequest  # noqa: E402
from store import SESSION_SECONDS, AlreadyAnswered, DuplicateLearner, PostgresStore, Store  # noqa: E402

try:  # the image copies it to /app/jsonlog.py; from the repository it is the pod inspector's
    import jsonlog  # noqa: E402
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pod-inspector"))
    import jsonlog  # noqa: E402

LOGGER = logging.getLogger("aws-assist-ui")

MAX_BODY = 64 * 1024  # bytes of a JSON request body
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
_DISABLE_RE = re.compile(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/disable")
_TOKEN_RE = re.compile(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/token")
_CONVERSATION_RE = re.compile(r"/api/conversations/([0-9a-fA-F-]{36})(/messages)?")
_QUIZ_RE = re.compile(r"/api/messages/([0-9]{1,18})/quiz")
DOMAINS = (("secure", 30), ("resilient", 26), ("performant", 24), ("cost", 20))  # SAA-C03 domains and weights
APP_CORPUS = Path("/app/corpus")  # where the image keeps the corpus (aws-assist-ui/Dockerfile)
LLM_TIMEOUT = 120  # seconds for one LiteLLM call
QUESTION_MAX = 2000
SEARCH_K = 6
SEARCH_MAX = 20
GRAPH_RETRY_SECONDS = 30.0  # after a failed collect the tutor keeps the last good graph this long before trying again
CACHE_SECONDS = 60.0  # the graph's AWS calls are free, but there is no need to repeat them on every view
_REGION_RE = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]")  # as the pod inspector's AUDIT_REGIONS


@dataclass(frozen=True)
class Settings:
    port: int
    token: str
    regions: list
    database_url: str = ""
    litellm_url: str = ""
    litellm_api_key: str = ""
    tutor_model: str = "summary"
    tutor_daily_limit: int = 50
    assist_tools_url: str | None = None
    secure_cookie: bool = False  # ASSIST_UI_SECURE_COOKIE=1: behind the HTTPS load balancer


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
                    database_url=env.get("DATABASE_URL", ""), litellm_url=env.get("LITELLM_URL", ""),
                    litellm_api_key=env.get("LITELLM_API_KEY", ""), tutor_model=env.get("TUTOR_MODEL", "") or "summary",
                    tutor_daily_limit=int(env.get("TUTOR_DAILY_LIMIT", "") or "50"),
                    assist_tools_url=(env.get("ASSIST_TOOLS_URL") or "").strip() or None,
                    secure_cookie=env.get("ASSIST_UI_SECURE_COOKIE") == "1")


SESSION_COOKIE = "aws_assist_session"


def _session_token_from_cookie(header: str | None) -> str | None:
    """The session token in a Cookie header, or None."""
    if not header:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(header)
    except CookieError:
        return None
    morsel = cookie.get(SESSION_COOKIE)
    return morsel.value or None if morsel is not None else None


@dataclass(frozen=True)
class Auth:
    """Who a request's Basic credentials name: the admin, a learner, or nobody (valid False)."""
    learner: Learner | None
    admin: bool
    valid: bool


def _parse_basic(header: str | None) -> tuple[str, str] | None:
    """(user, password) from `Basic <base64 of user:password>`, or None when malformed."""
    if not header or not header.startswith("Basic "):
        return None
    try:
        decoded = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    user, sep, password = decoded.partition(":")
    return (user, password) if sep else None


def _check_credentials(settings: Settings, store: Store | None, name: str, password: str) -> Auth:
    """An account is its name + its token (an admin when its role is admin); ASSIST_UI_TOKEN with any name is the
    machine credential (admin, no account: aws-assist-tools and aws-assist-mcp), checked first."""
    if settings.token and hmac.compare_digest(password.encode("utf-8"), settings.token.encode("utf-8")):
        return Auth(None, True, True)
    if store is None:
        return Auth(None, False, False)
    account = store.verify_token(name, password)
    if account is None or account.disabled:
        return Auth(None, False, False)
    return Auth(account, account.role == "admin", True)


def authenticate(settings: Settings, store: Store | None, authorization: str | None, cookie: str | None = None) -> Auth:
    """A live session cookie (POST /api/login) first, then Basic credentials."""
    if store is not None:
        token = _session_token_from_cookie(cookie)
        found = store.session(token) if token is not None else None
        if found is not None:
            learner, admin = found
            return Auth(learner, admin, True)
    credentials = _parse_basic(authorization)
    if credentials is None:
        return Auth(None, False, False)
    return _check_credentials(settings, store, *credentials)


def _corpus_root() -> Path:
    """The image's /app/corpus, or the repository when run from a checkout."""
    return APP_CORPUS if APP_CORPUS.is_dir() else Path(__file__).resolve().parent.parent


class TutorUnavailable(Exception):
    """LiteLLM is not configured, or could not be reached or understood."""


def _litellm_post(settings: Settings, learner_name: str, body: dict) -> dict:
    """POST a chat-completions body to LiteLLM as the tutor's model, recording the learner as the end user."""
    if not settings.litellm_url:
        raise TutorUnavailable("LITELLM_URL is not set")
    request_body = {**body, "model": settings.tutor_model, "user": f"learner:{learner_name}"}
    request = urllib.request.Request(
        settings.litellm_url.rstrip("/") + "/v1/chat/completions", data=json.dumps(request_body).encode("utf-8"),
        method="POST", headers={"Content-Type": "application/json",
                                "Authorization": f"Bearer {settings.litellm_api_key}"})
    try:
        with urllib.request.urlopen(request, timeout=LLM_TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise TutorUnavailable(type(exc).__name__) from exc


ROUTES = ("/healthz", "/", "/api/graph")


def make_handler(settings: Settings, page: str, collect=None, store: Store | None = None):
    lock = threading.Lock()
    cache = {"value": None, "at": 0.0, "failed_at": None}
    chunks = corpus.load(_corpus_root())  # the corpus is in the image: load it once
    by_id = {chunk.chunk_id: chunk for chunk in chunks}
    # One lock per learner, held from the daily-limit check to the stored message, so parallel asks can't pass the
    # limit (the UI runs one replica).
    learner_locks: dict[int, threading.Lock] = {}
    learner_locks_guard = threading.Lock()

    def _learner_lock(learner_id: int) -> threading.Lock:
        with learner_locks_guard:
            return learner_locks.setdefault(learner_id, threading.Lock())

    def get_graph() -> dict:
        """The cached graph for the tutor's context (collected when stale); no graph without a collector."""
        if collect is None:
            return {"graphs": []}

        def last_good() -> dict:
            return cache["value"] if cache["value"] is not None else {"graphs": []}

        def fresh() -> bool:
            return cache["value"] is not None and time.monotonic() - cache["at"] < CACHE_SECONDS

        def failed_recently() -> bool:
            return cache["failed_at"] is not None and time.monotonic() - cache["failed_at"] < GRAPH_RETRY_SECONDS

        if fresh():
            return cache["value"]
        if failed_recently():  # a collect just failed: don't make every question wait for AWS again
            return last_good()
        if not lock.acquire(blocking=False):  # a collect is running (one at a time): answer now, don't wait for it
            return last_good()
        try:
            if fresh() or failed_recently():  # it changed while we took the lock
                return last_good()
            try:
                value = collect()
            except Exception:  # noqa: BLE001 - the tutor still answers from the notes and the last good graph
                cache["failed_at"] = time.monotonic()
                return last_good()
            cache["value"], cache["at"], cache["failed_at"] = value, time.monotonic(), None
            return value
        finally:
            lock.release()

    class Handler(BaseHTTPRequestHandler):
        server_version = "aws-assist-ui"
        sys_version = ""
        _started = False  # set by _send: after that, an error can only be logged

        def __getattr__(self, name):
            # BaseHTTPRequestHandler looks up do_<METHOD>; every method goes through _handle (non-GET -> 405).
            if name.startswith("do_"):
                return lambda: self._dispatch(name[3:])
            raise AttributeError(name)

        def _dispatch(self, method: str) -> None:
            """Every request gets a JSON answer: an escaped exception would close the socket with no response (the
            browser's "Failed to fetch"). The traceback goes to the pod log; the reply names only the class."""
            self._started = False  # per request, should a connection ever carry several
            self._t0 = time.monotonic()
            self._method = method
            self._log_error = None
            self._log_traceback = None
            headers = getattr(self, "headers", {})
            incoming = headers.get("X-Request-Id") if headers else None
            self.request_id = (incoming if incoming and jsonlog.REQUEST_ID_RE.fullmatch(incoming)
                               else jsonlog.new_request_id())
            try:
                self._handle(method)
            except Exception as exc:  # noqa: BLE001 - the last resort for any route
                # The access line carries the class and the traceback; the body names only the class.
                self._log_error = type(exc).__name__
                self._log_traceback = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                if isinstance(exc, psycopg.Error):
                    status, error = 503, f"history store error: {type(exc).__name__}"
                else:
                    status, error = 500, f"internal error: {type(exc).__name__}"
                if not self._started:
                    self._send(status, {"error": error})
                else:  # the response had started: only the log line is left to write
                    # Its access line went out with the response's status, so this second line names the same
                    # request (id, method, path, duration) and carries the error.
                    LOGGER.error("request failed after the response started",
                                 extra={"request_id": self.request_id, "method": method,
                                        "path": urlsplit(getattr(self, "path", "") or "").path,
                                        "duration_ms": round((time.monotonic() - self._t0) * 1000, 3),
                                        "error": self._log_error, "traceback": self._log_traceback})

        def _handle(self, method):
            path = urlsplit(self.path).path
            # A cross-site form can send the cookie but not this header (CSRF); Basic-auth callers are unaffected.
            if method not in ("GET", "HEAD") and self._session_auth() is not None \
                    and self.headers.get("X-Requested-With") != "aws-assist-ui":
                return self._send(403, {"error": "missing X-Requested-With"})
            if method == "POST" and path == "/api/login":
                return self._login()
            if method == "POST" and path == "/api/logout":
                return self._logout()
            if method == "GET" and path in ("/api/me", "/api/admin/learners"):
                return self._learner_get(path)
            if method == "POST" and (path == "/api/admin/learners" or _DISABLE_RE.fullmatch(path)
                                     or _TOKEN_RE.fullmatch(path)):
                return self._learner_post(path)
            if path == "/api/search" and method == "GET":
                return self._search()
            if path == "/api/progress" and method == "GET":
                return self._progress()
            quiz = _QUIZ_RE.fullmatch(path)
            if quiz and method == "POST":
                return self._quiz(int(quiz.group(1)))
            conversation = _CONVERSATION_RE.fullmatch(path)
            if (path == "/api/conversations" and method in ("GET", "POST")) or (
                    conversation and method == ("POST" if conversation.group(2) else "GET")):
                return self._conversations(method, path, conversation)
            if method != "GET":
                return self._send(405, {"error": "method not allowed"})
            if path not in ROUTES:
                return self._send(404, {"error": "not found"})
            if path == "/healthz":
                return self._send(200, {"status": "ok"})
            if path == "/":  # the page holds no data: it shows its own login form when a read answers 401
                return self._send(200, page, "text/html; charset=utf-8")
            if settings.token and not self._authorized():
                return self._send(401, {"error": "unauthorized"}, extra_headers=self._challenge_headers())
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

        # ------------------------------------------------ the tutor (learners only; the admin gets 403)

        def _learner_only(self):
            """The calling learner, or None after sending 503 (no store), 401 or 403 (the admin)."""
            if self._history_unavailable():
                return None
            auth = self._auth()
            if not auth.valid:
                self._send(401, {"error": "unauthorized"}, extra_headers=self._challenge_headers())
                return None
            if auth.admin:
                self._send(403, {"error": "admin cannot use learner routes"})
                return None
            return auth.learner

        def _quiz(self, message_id):
            learner = self._learner_only()
            if learner is None:
                return None
            body = self._read_json_body()
            if body is None:
                return None
            choice = body.get("choice")
            if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice <= 3:
                return self._send(400, {"error": "choice must be 0, 1, 2 or 3"})
            message = store.get_message(learner.id, message_id)
            check = message.answer.get("check") if message is not None else None
            services = message.answer.get("services") if message is not None else None
            if not isinstance(check, dict) or "answer_index" not in check or not message.answer.get("exam_domain") \
                    or not isinstance(services, list) or not services:
                return self._send(404, {"error": "no check question here"})  # checked before the choice is stored
            if message.quiz_choice is not None:
                return self._send(409, {"error": "already answered"})
            try:
                if store.answer_quiz(learner.id, message_id, choice) is None:
                    return self._send(404, {"error": "no check question here"})
            except AlreadyAnswered:
                return self._send(409, {"error": "already answered"})
            correct = choice == check["answer_index"]
            domain, service = message.answer["exam_domain"], message.answer["services"][0]
            store.add_quiz_result(learner.id, domain, service, correct)  # one atomic increment in the store
            return self._send(200, {"correct": correct, "answer_index": check["answer_index"],
                                    "explanation": check.get("explanation", "")})

        def _reader(self) -> Learner | None:
            """Whose rows a read shows: a learner's own (their ?learner= is ignored), or, for the admin, the learner
            ?learner=<name> names (read-only view-as). None after sending 503, 401, 400 or 404."""
            if self._history_unavailable():
                return None
            auth = self._auth()
            if not auth.valid:
                self._send(401, {"error": "unauthorized"}, extra_headers=self._challenge_headers())
                return None
            if not auth.admin:
                return auth.learner
            name = (parse_qs(urlsplit(self.path).query).get("learner") or [""])[0]
            if not name:
                self._send(400, {"error": "learner is required"})
                return None
            learner = store.learner_by_name(name)
            if learner is None:
                self._send(404, {"error": "learner not found"})
                return None
            return learner

        def _progress(self):
            learner = self._reader()
            if learner is None:
                return None
            rows, seen = store.progress(learner.id), store.domain_counts(learner.id)
            domains = [{"domain": domain, "weight": weight,
                        "quiz_correct": sum(r["quiz_correct"] for r in rows if r["domain"] == domain),
                        "quiz_total": sum(r["quiz_total"] for r in rows if r["domain"] == domain),
                        "topics_seen": seen.get(domain, 0)} for domain, weight in DOMAINS]
            return self._send(200, {"domains": domains})

        def _search(self):
            auth = self._auth()
            if not auth.valid:
                return self._send(401, {"error": "unauthorized"}, extra_headers=self._challenge_headers())
            query = parse_qs(urlsplit(self.path).query)
            try:
                k = int(query.get("k", [str(SEARCH_K)])[0])
            except ValueError:
                return self._send(400, {"error": "k must be an integer"})
            k = max(0, min(k, SEARCH_MAX))  # bounded: every result carries its whole chunk text
            return self._send(200, {"results": corpus.search(chunks, query.get("q", [""])[0], k=k)})

        def _conversations(self, method, path, match):
            # Reads may be the admin's view-as; writes stay the learner's own (the admin gets 403).
            learner = self._reader() if method == "GET" else self._learner_only()
            if learner is None:
                return None
            if path == "/api/conversations":
                if method == "GET":
                    return self._send(200, [c.model_dump(mode="json") for c in store.list_conversations(learner.id)])
                return self._create_conversation(learner)
            try:
                conversation_id = uuid.UUID(match.group(1))
            except ValueError:  # 36 characters of [0-9a-f-] that are not a UUID
                return self._send(404, {"error": "conversation not found"})
            conversation = store.get_conversation(learner.id, conversation_id)
            if conversation is None:
                return self._send(404, {"error": "conversation not found"})
            if method == "GET":
                return self._send(200, {"conversation": conversation.model_dump(mode="json"),
                                        "messages": [m.model_dump(mode="json") for m in store.list_messages(learner.id, conversation.id)]})
            return self._ask(learner, conversation)

        def _create_conversation(self, learner):
            body = self._read_json_body()
            if body is None:
                return None
            mode, title, node_id = body.get("mode"), body.get("title", ""), body.get("node_id")
            if not isinstance(mode, str) or not isinstance(title, str) or not (node_id is None or isinstance(node_id, str)):
                return self._send(400, {"error": "mode and title must be strings"})
            try:
                conversation = store.create_conversation(learner.id, mode, title[:200], node_id)
            except ValueError:
                return self._send(400, {"error": "mode must be learn, quiz, compare or explain"})
            return self._send(201, conversation.model_dump(mode="json"))

        def _ask(self, learner, conversation):
            body = self._read_json_body()
            if body is None:
                return None
            question = body.get("question")
            if not isinstance(question, str) or not 1 <= len(question) <= QUESTION_MAX or not question.strip():
                return self._send(400, {"error": f"question must be 1 to {QUESTION_MAX} characters"})
            lock = _learner_lock(learner.id)
            with lock:
                return self._ask_locked(learner, conversation, question)

        def _ask_locked(self, learner, conversation, question):
            if store.questions_today(learner.id) >= settings.tutor_daily_limit:
                return self._send(429, {"error": "daily question limit reached"})
            history = store.list_messages(learner.id, conversation.id)
            graph = get_graph()
            focus = tutor.focus_node(graph, conversation.node_id)  # the box the learner opened this conversation from
            toolbox = None
            if settings.assist_tools_url and conversation.mode != "quiz":
                tools_url = settings.assist_tools_url
                toolbox = lambda name, args: mcptools.call_tool(  # noqa: E731 - a one-use closure
                    tools_url, name, args, request_id=self.request_id)
            query = (f"{conversation.title} {focus['label']} {focus['kind']} {question}" if focus is not None
                     else f"{conversation.title} {question}")
            hits = corpus.search(chunks, query, k=SEARCH_K) or corpus.search(
                chunks, "SAA-C03 exam domains Well-Architected", k=SEARCH_K)  # never ask with nothing to cite
            retrieved = [by_id[hit["chunk_id"]] for hit in hits]
            started = time.monotonic()
            try:
                answer, usage = tutor.ask(question, conversation.mode, history, retrieved, graph,
                                          lambda request_body: _litellm_post(settings, learner.name, request_body),
                                          focus=focus, toolbox=toolbox)
            except tutor.TutorInvalid:
                return self._send(502, {"error": "the tutor's answer did not validate"})
            except TutorUnavailable:
                return self._send(502, {"error": "the tutor is unavailable"})
            latency_ms = int((time.monotonic() - started) * 1000)
            message = store.add_message(learner.id, conversation.id, question, answer.model_dump(mode="json"),
                                        int(answer.schema_version), settings.tutor_model,
                                        int(usage.get("prompt_tokens", 0) or 0), int(usage.get("completion_tokens", 0) or 0),
                                        latency_ms)
            return self._send(201, {"message": message.model_dump(mode="json")})

        # ------------------------------------------------ learners (the history store; admin = ASSIST_UI_TOKEN)

        def _auth(self) -> Auth:
            return authenticate(settings, store, self.headers.get("Authorization"), self.headers.get("Cookie"))

        def _session_auth(self) -> Auth | None:
            """The live session in the request's cookie, or None."""
            if store is None:
                return None
            auth = authenticate(settings, store, None, self.headers.get("Cookie"))
            return auth if auth.valid else None

        def _challenge_headers(self) -> dict[str, str] | None:
            """The Basic challenge, except on the page's own requests (no browser prompt over its login form)."""
            if self.headers.get("X-Requested-With") == "aws-assist-ui":
                return None
            return {"WWW-Authenticate": 'Basic realm="aws-assist-ui"'}

        def _history_unavailable(self) -> bool:
            if store is None:
                self._send(503, {"error": "history store unavailable"})
                return True
            return False

        def _require_admin(self) -> bool:
            """True for the admin; otherwise sends 401 (no valid login) or 403 (a learner) and returns False."""
            auth = self._auth()
            if not auth.valid:
                self._send(401, {"error": "unauthorized"}, extra_headers=self._challenge_headers())
                return False
            if not auth.admin:
                self._send(403, {"error": "forbidden"})
                return False
            return True

        def _read_json_body(self):
            """The request's JSON object, or None after sending 413 or 400."""
            try:
                length = int(self.headers.get("Content-Length") or "")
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
                if not self.headers.get("Authorization") and _session_token_from_cookie(self.headers.get("Cookie")) is None:
                    return self._send(200, {"name": None, "admin": False})
                auth = self._auth()
                if not auth.valid:
                    return self._send(401, {"error": "invalid credentials"})
                return self._send(200, {"name": auth.learner.name if auth.learner else None, "admin": auth.admin})
            if self._require_admin():
                return self._send(200, [{"name": learner.name, "disabled": learner.disabled, "role": learner.role}
                                        for learner in store.list_learners()])
            return None

        def _learner_post(self, path):
            if self._history_unavailable() or not self._require_admin():
                return None
            caller = self._auth().learner  # None for the machine credential
            target = _TOKEN_RE.fullmatch(path) or _DISABLE_RE.fullmatch(path)
            if target and caller is not None and target.group(1) == caller.name:
                return self._send(409, {"error": "cannot change your own account"})
            reset = _TOKEN_RE.fullmatch(path)
            if reset:  # a new token, shown once; the old one stops working and the learner is enabled again
                result = store.reset_token(reset.group(1))
                if result is None:
                    return self._send(404, {"error": "learner not found"})
                learner, token = result
                return self._send(200, {"name": learner.name, "token": token, "disabled": False})
            match = _DISABLE_RE.fullmatch(path)
            if match:
                name = match.group(1)
                if store.disable_learner(name) is None:
                    return self._send(404, {"error": "learner not found"})
                return self._send(200, {"name": name, "disabled": True})
            body = self._read_json_body()
            if body is None:
                return None
            name = body.get("name")
            if not isinstance(name, str) or not NAME_RE.fullmatch(name):
                return self._send(400, {"error": "invalid name"})
            role = body.get("role", "learner")  # optional; present means exactly "learner" or "admin"
            if role not in ("learner", "admin"):
                return self._send(400, {"error": "invalid role"})
            try:
                learner, token = store.create_learner(name, role)
            except DuplicateLearner:
                return self._send(409, {"error": "learner exists"})
            except ValueError:
                return self._send(400, {"error": "invalid name"})
            return self._send(201, {"name": learner.name, "token": token})  # the only time the token is shown

        def _login(self):
            """A Basic-auth check of {"name", "password"}; valid: a session cookie (HttpOnly, SameSite=Strict)."""
            if self._history_unavailable():
                return None
            body = self._read_json_body()
            if body is None:
                return None
            try:
                login = LoginRequest.model_validate(body)
            except ValidationError:  # its message would echo the input, password included
                return self._send(400, {"error": "invalid request body"})
            auth = _check_credentials(settings, store, login.name, login.password)
            if not auth.valid:
                return self._send(401, {"error": "invalid credentials"}, extra_headers=self._challenge_headers())
            if auth.learner is None:  # the machine credential never starts a page session
                return self._send(401, {"error": "invalid credentials"}, extra_headers=self._challenge_headers())
            token = store.create_session(auth.learner.id, auth.admin)
            payload = {"name": auth.learner.name, "admin": auth.admin}
            cookie = f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}"
            if settings.secure_cookie:
                cookie += "; Secure"
            return self._send(200, payload, extra_headers={"Set-Cookie": cookie})

        def _logout(self):
            token = _session_token_from_cookie(self.headers.get("Cookie"))
            if token is not None and store is not None:
                store.delete_session(token)
            cleared = f"{SESSION_COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
            if settings.secure_cookie:
                cleared += "; Secure"
            return self._send(200, {"ok": True}, extra_headers={"Set-Cookie": cleared})

        def _authorized(self) -> bool:
            """The page and the graph: the admin or an enabled learner (authenticate checks both)."""
            return self._auth().valid

        def _send(self, status, payload, content_type="application/json; charset=utf-8", extra_headers=None):
            body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
            self._started = True
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if not getattr(self, "request_id", None):
                self.request_id = jsonlog.new_request_id()
            headers = dict(extra_headers or {})
            headers["X-Request-Id"] = self.request_id  # every response: the page shows it beside an error
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self._access_log(urlsplit(self.path).path, status)  # before the body, so a reader of the reply sees it
            if self.command != "HEAD":
                self.wfile.write(body)

        def _access_log(self, path, status):
            """One JSON line per request (path only: never the query, a header or the body)."""
            method = getattr(self, "_method", None) or getattr(self, "command", "")
            log = getattr(self.server, "access_log", None)
            if isinstance(log, list):  # the tests' servers keep the plain lines too
                log.append(f"{method} {path} {status}")
            level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
            extra = {"request_id": self.request_id, "method": method, "path": path, "status": status,
                     "duration_ms": round((time.monotonic() - getattr(self, "_t0", time.monotonic())) * 1000, 3)}
            if getattr(self, "_log_error", None) and getattr(self, "_log_traceback", None):
                extra["error"], extra["traceback"] = self._log_error, self._log_traceback
            LOGGER.log(level, "request", extra=extra)

        def log_message(self, format, *args):
            pass

    Handler._learner_lock = staticmethod(_learner_lock)  # for offline tests
    Handler.get_graph = staticmethod(get_graph)
    return Handler


def main() -> None:
    jsonlog.setup("aws-assist-ui")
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
    LOGGER.info("aws-assist-ui listening on port %s", settings.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
