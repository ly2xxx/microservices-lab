"""Where the AWS assist tutor keeps learners and their history (docs/aws-assist-tutor.md).

`Store` is the interface the app uses. `MemoryStore` keeps everything in dicts (tests); `PostgresStore` uses the
database aws_assist, applies schema.sql at start, and scopes every transaction with row-level security: a learner's
calls set app.learner_id, the admin's set app.admin = 'on'. A learner token is returned once by create_learner and
only its SHA-256 hex is kept.
"""
from __future__ import annotations

import hashlib
import hmac
import itertools
import re
import secrets
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from models import Conversation, Learner, Message

LEARNER_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
MODES = ("learn", "quiz", "compare", "explain")
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SESSION_SECONDS = 43200  # a login session lasts 12 hours
CONNECT_TIMEOUT = 10  # seconds: an unreachable database fails the request instead of hanging it


class DuplicateLearner(Exception):
    """A learner with this name already exists."""


class AlreadyAnswered(Exception):
    """The message's check question already has the learner's answer."""


class LearnerNotFound(LookupError):
    """No such learner, or the conversation is not this learner's."""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _check_name(name: str) -> None:
    if not isinstance(name, str) or not LEARNER_NAME_RE.fullmatch(name):
        raise ValueError("invalid learner name")


def _check_role(role: str) -> None:
    if role not in ("learner", "admin"):
        raise ValueError("invalid role")


def _check_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError(f"invalid mode: {mode}")


class Store:
    """The history store's interface; every method is implemented by MemoryStore and PostgresStore."""

    def create_learner(self, name: str, role: str = "learner") -> tuple[Learner, str]:
        raise NotImplementedError

    def list_learners(self) -> list[Learner]:
        raise NotImplementedError

    def learner_by_name(self, name: str) -> Learner | None:
        raise NotImplementedError

    def verify_token(self, name: str, token: str) -> Learner | None:
        raise NotImplementedError

    def disable_learner(self, name: str) -> Learner | None:
        raise NotImplementedError

    def reset_token(self, name: str) -> tuple[Learner, str] | None:
        """A new token for the learner (the old one stops working), re-enabled; None for an unknown name."""
        raise NotImplementedError

    def create_session(self, learner_id: int | None, admin: bool) -> str:
        """A login session (the cookie's token, stored as SHA-256) for SESSION_SECONDS; deletes expired ones."""
        raise NotImplementedError

    def session(self, token: str) -> tuple[Learner | None, bool] | None:
        """(account, admin) for a live session; None when missing, expired, or the account is gone, disabled or no
        longer has the role the session was started with."""
        raise NotImplementedError

    def delete_session(self, token: str) -> None:
        raise NotImplementedError

    def create_conversation(self, learner_id: int, mode: str, title: str, node_id: str | None = None) -> Conversation:
        raise NotImplementedError

    def list_conversations(self, learner_id: int) -> list[Conversation]:
        raise NotImplementedError

    def get_conversation(self, learner_id: int, id: UUID) -> Conversation | None:
        raise NotImplementedError

    def add_message(self, learner_id: int, conversation_id: UUID, question: str, answer: dict, schema_version: int,
                    model: str, prompt_tokens: int, completion_tokens: int, latency_ms: int,
                    quiz_choice: str | None = None) -> Message:
        raise NotImplementedError

    def list_messages(self, learner_id: int, conversation_id: UUID) -> list[Message]:
        raise NotImplementedError

    def get_message(self, learner_id: int, message_id: int) -> Message | None:
        raise NotImplementedError

    def answer_quiz(self, learner_id: int, message_id: int, choice: int) -> Message | None:
        raise NotImplementedError

    def progress(self, learner_id: int) -> list[dict]:
        raise NotImplementedError

    def domain_counts(self, learner_id: int) -> dict[str, int]:
        raise NotImplementedError

    def questions_today(self, learner_id: int) -> int:
        raise NotImplementedError

    def record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None:
        raise NotImplementedError

    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None:
        """One more answer (and one more right answer when correct) for the learner's (domain, service), atomically."""
        raise NotImplementedError


class MemoryStore(Store):
    """Everything in dicts, for tests. Same rules as PostgresStore: names checked, tokens hashed, rows per learner."""

    def __init__(self) -> None:
        self._learners: dict[int, Learner] = {}
        self._token_hashes: dict[int, str] = {}
        self._conversations: dict[UUID, Conversation] = {}
        self._messages: list[Message] = []
        self._progress: dict[tuple[int, str, str], dict] = {}
        self._quiz_lock = threading.Lock()
        self._ids = itertools.count(1)
        self._message_ids = itertools.count(1)
        self._sessions: dict[str, tuple[int | None, bool, float]] = {}  # token hash -> (learner id, admin, expires)

    def create_learner(self, name: str, role: str = "learner") -> tuple[Learner, str]:
        _check_name(name)
        _check_role(role)
        if self.learner_by_name(name) is not None:
            raise DuplicateLearner(name)
        token = secrets.token_urlsafe(24)
        learner = Learner(id=next(self._ids), name=name, disabled=False, created_at=datetime.now(timezone.utc),
                          role=role)
        self._learners[learner.id] = learner
        self._token_hashes[learner.id] = _hash(token)
        return learner, token

    def list_learners(self) -> list[Learner]:
        return sorted(self._learners.values(), key=lambda learner: learner.name)

    def learner_by_name(self, name: str) -> Learner | None:
        return next((learner for learner in self._learners.values() if learner.name == name), None)

    def verify_token(self, name: str, token: str) -> Learner | None:
        learner = self.learner_by_name(name)
        if learner is None or learner.disabled:
            return None
        return learner if hmac.compare_digest(self._token_hashes[learner.id], _hash(token)) else None

    def disable_learner(self, name: str) -> Learner | None:
        learner = self.learner_by_name(name)
        if learner is None:
            return None
        self._learners[learner.id] = learner.model_copy(update={"disabled": True})
        self._end_sessions(learner.id)
        return self._learners[learner.id]

    def reset_token(self, name: str) -> tuple[Learner, str] | None:
        for learner_id, learner in self._learners.items():
            if learner.name == name:
                token = secrets.token_urlsafe(24)
                self._token_hashes[learner_id] = _hash(token)
                self._learners[learner_id] = learner.model_copy(update={"disabled": False})
                self._end_sessions(learner_id)
                return self._learners[learner_id], token
        return None

    def _end_sessions(self, learner_id: int) -> None:
        for key in [k for k, (owner, _, _) in self._sessions.items() if owner == learner_id]:
            del self._sessions[key]

    def create_session(self, learner_id: int | None, admin: bool) -> str:
        token = secrets.token_urlsafe(24)
        now = time.time()
        for key in [k for k, (_, _, expires) in self._sessions.items() if expires <= now]:
            del self._sessions[key]
        self._sessions[_hash(token)] = (learner_id, admin, now + SESSION_SECONDS)
        return token

    def session(self, token: str) -> tuple[Learner | None, bool] | None:
        key = _hash(token)
        found = self._sessions.get(key)
        if found is None:
            return None
        learner_id, admin, expires = found
        if expires <= time.time():
            del self._sessions[key]
            return None
        # Re-read the account each time: a session ends when its account is gone, disabled or changed role.
        learner = self._learners.get(learner_id) if learner_id is not None else None
        if learner is None or learner.disabled or (learner.role == "admin") != admin:
            del self._sessions[key]
            return None
        return learner, admin

    def delete_session(self, token: str) -> None:
        self._sessions.pop(_hash(token), None)

    def create_conversation(self, learner_id: int, mode: str, title: str, node_id: str | None = None) -> Conversation:
        _check_mode(mode)
        conversation = Conversation(id=uuid.uuid4(), learner_id=learner_id, mode=mode, title=title, node_id=node_id,
                                    created_at=datetime.now(timezone.utc))
        self._conversations[conversation.id] = conversation
        return conversation

    def list_conversations(self, learner_id: int) -> list[Conversation]:
        mine = [c for c in self._conversations.values() if c.learner_id == learner_id]
        return sorted(mine, key=lambda c: c.created_at, reverse=True)

    def get_conversation(self, learner_id: int, id: UUID) -> Conversation | None:
        conversation = self._conversations.get(id)
        return conversation if conversation is not None and conversation.learner_id == learner_id else None

    def add_message(self, learner_id: int, conversation_id: UUID, question: str, answer: dict, schema_version: int,
                    model: str, prompt_tokens: int, completion_tokens: int, latency_ms: int,
                    quiz_choice: str | None = None) -> Message:
        if self.get_conversation(learner_id, conversation_id) is None:
            raise LearnerNotFound("no such conversation for this learner")
        message = Message(id=next(self._message_ids), conversation_id=conversation_id, learner_id=learner_id,
                          question=question, answer=answer, schema_version=schema_version, model=model,
                          prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, latency_ms=latency_ms,
                          quiz_choice=quiz_choice, created_at=datetime.now(timezone.utc))
        self._messages.append(message)
        return message

    def list_messages(self, learner_id: int, conversation_id: UUID) -> list[Message]:
        if self.get_conversation(learner_id, conversation_id) is None:
            return []
        return [m for m in self._messages if m.conversation_id == conversation_id]  # insertion order: oldest first

    def get_message(self, learner_id: int, message_id: int) -> Message | None:
        return next((m for m in self._messages if m.id == message_id and m.learner_id == learner_id), None)

    def answer_quiz(self, learner_id: int, message_id: int, choice: int) -> Message | None:
        message = self.get_message(learner_id, message_id)
        if message is None:
            return None
        if message.quiz_choice is not None:
            raise AlreadyAnswered(message_id)
        answered = message.model_copy(update={"quiz_choice": str(choice)})
        self._messages[self._messages.index(message)] = answered
        return answered

    def progress(self, learner_id: int) -> list[dict]:
        return [{"domain": domain, "service": service, "quiz_correct": row["quiz_correct"], "quiz_total": row["quiz_total"]}
                for (owner, domain, service), row in sorted(self._progress.items()) if owner == learner_id]

    def domain_counts(self, learner_id: int) -> dict[str, int]:
        counts: dict[str, int] = {}
        for message in self._messages:
            domain = message.answer.get("exam_domain") if isinstance(message.answer, dict) else None
            if message.learner_id == learner_id and domain is not None:
                counts[domain] = counts.get(domain, 0) + 1
        return counts

    def questions_today(self, learner_id: int) -> int:
        today = datetime.now(timezone.utc).date()
        return sum(1 for m in self._messages if m.learner_id == learner_id and m.created_at.astimezone(timezone.utc).date() == today)

    def record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None:
        self._progress[(learner_id, domain, service)] = {
            "quiz_correct": quiz_correct, "quiz_total": quiz_total, "last_seen": datetime.now(timezone.utc)}

    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None:
        with self._quiz_lock:
            row = next((r for r in self.progress(learner_id) if (r["domain"], r["service"]) == (domain, service)),
                       {"quiz_correct": 0, "quiz_total": 0})
            self.record_quiz(learner_id, domain, service, row["quiz_correct"] + (1 if correct else 0),
                             row["quiz_total"] + 1)


class PostgresStore(Store):
    """The database aws_assist. Each call is one transaction, scoped by row-level security (schema.sql)."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._apply_schema()

    def _apply_schema(self) -> None:
        with psycopg.connect(self.url, autocommit=True, connect_timeout=CONNECT_TIMEOUT) as conn, conn.cursor() as cur:
            cur.execute(SCHEMA_PATH.read_text(encoding="utf-8"))

    @contextmanager
    def _tx(self, learner_id: int | None, admin: bool):
        with psycopg.connect(self.url, row_factory=dict_row, connect_timeout=CONNECT_TIMEOUT) as conn, conn.cursor() as cur:
            cur.execute("SELECT set_config('app.learner_id', %s, true)", ("" if learner_id is None else str(learner_id),))
            cur.execute("SELECT set_config('app.admin', %s, true)", ("on" if admin else "off",))
            yield cur

    def create_learner(self, name: str, role: str = "learner") -> tuple[Learner, str]:
        _check_name(name)
        _check_role(role)
        token = secrets.token_urlsafe(24)
        try:
            with self._tx(None, True) as cur:
                cur.execute("INSERT INTO learners (name, token_sha256, role) VALUES (%s, %s, %s) "
                            "RETURNING id, name, disabled, created_at, role", (name, _hash(token), role))
                row = cur.fetchone()
        except psycopg.errors.UniqueViolation as exc:
            raise DuplicateLearner(name) from exc
        return Learner(**row), token

    def list_learners(self) -> list[Learner]:
        with self._tx(None, True) as cur:
            cur.execute("SELECT id, name, disabled, created_at, role FROM learners ORDER BY name")
            return [Learner(**row) for row in cur.fetchall()]

    def learner_by_name(self, name: str) -> Learner | None:
        with self._tx(None, True) as cur:
            cur.execute("SELECT id, name, disabled, created_at, role FROM learners WHERE name = %s", (name,))
            row = cur.fetchone()
        return Learner(**row) if row else None

    def verify_token(self, name: str, token: str) -> Learner | None:
        with self._tx(None, True) as cur:
            cur.execute("SELECT id, name, disabled, created_at, role, token_sha256 FROM learners WHERE name = %s", (name,))
            row = cur.fetchone()
        if row is None or row["disabled"] or not hmac.compare_digest(row["token_sha256"], _hash(token)):
            return None
        return Learner(**{k: v for k, v in row.items() if k != "token_sha256"})

    def disable_learner(self, name: str) -> Learner | None:
        with self._tx(None, True) as cur:
            # One statement: disabling also ends the learner's sessions.
            cur.execute("WITH updated AS (UPDATE learners SET disabled = true WHERE name = %s "
                        "RETURNING id, name, disabled, created_at, role), "
                        "ended AS (DELETE FROM sessions WHERE learner_id IN (SELECT id FROM updated)) "
                        "SELECT id, name, disabled, created_at, role FROM updated", (name,))
            row = cur.fetchone()
        return Learner(**row) if row else None

    def reset_token(self, name: str) -> tuple[Learner, str] | None:
        token = secrets.token_urlsafe(24)
        with self._tx(None, True) as cur:
            # One statement: a new token also ends the learner's sessions.
            cur.execute("WITH updated AS (UPDATE learners SET token_sha256 = %s, disabled = false WHERE name = %s "
                        "RETURNING id, name, disabled, created_at, role), "
                        "ended AS (DELETE FROM sessions WHERE learner_id IN (SELECT id FROM updated)) "
                        "SELECT id, name, disabled, created_at, role FROM updated", (_hash(token), name))
            row = cur.fetchone()
        return (Learner(**row), token) if row else None

    def create_session(self, learner_id: int | None, admin: bool) -> str:
        token = secrets.token_urlsafe(24)
        with self._tx(learner_id, admin) as cur:
            cur.execute("DELETE FROM sessions WHERE expires_at <= now()")
            cur.execute("INSERT INTO sessions (token_sha256, learner_id, admin, expires_at) "
                        "VALUES (%s, %s, %s, now() + (%s * interval '1 second'))",
                        (_hash(token), learner_id, admin, SESSION_SECONDS))
        return token

    def session(self, token: str) -> tuple[Learner | None, bool] | None:
        with self._tx(None, True) as cur:
            cur.execute("SELECT learner_id, admin, expires_at FROM sessions WHERE token_sha256 = %s", (_hash(token),))
            row = cur.fetchone()
            if row is None:
                return None
            if row["expires_at"] <= datetime.now(timezone.utc):
                cur.execute("DELETE FROM sessions WHERE token_sha256 = %s", (_hash(token),))
                return None
            # Re-read the account each time: a session ends when its account is gone, disabled or changed role.
            cur.execute("SELECT id, name, disabled, created_at, role FROM learners WHERE id = %s", (row["learner_id"],))
            learner = cur.fetchone()
            if learner is None or learner["disabled"] or (learner["role"] == "admin") != row["admin"]:
                cur.execute("DELETE FROM sessions WHERE token_sha256 = %s", (_hash(token),))
                return None
        return Learner(**learner), row["admin"]

    def delete_session(self, token: str) -> None:
        with self._tx(None, True) as cur:
            cur.execute("DELETE FROM sessions WHERE token_sha256 = %s", (_hash(token),))

    def create_conversation(self, learner_id: int, mode: str, title: str, node_id: str | None = None) -> Conversation:
        _check_mode(mode)
        with self._tx(learner_id, False) as cur:
            cur.execute("INSERT INTO conversations (learner_id, mode, title, node_id) VALUES (%s, %s, %s, %s) "
                        "RETURNING id, learner_id, mode, title, node_id, created_at", (learner_id, mode, title, node_id))
            return Conversation(**cur.fetchone())

    def list_conversations(self, learner_id: int) -> list[Conversation]:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT id, learner_id, mode, title, node_id, created_at FROM conversations "
                        "WHERE learner_id = %s ORDER BY created_at DESC", (learner_id,))
            return [Conversation(**row) for row in cur.fetchall()]

    def get_conversation(self, learner_id: int, id: UUID) -> Conversation | None:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT id, learner_id, mode, title, node_id, created_at FROM conversations "
                        "WHERE id = %s AND learner_id = %s", (id, learner_id))
            row = cur.fetchone()
        return Conversation(**row) if row else None

    def add_message(self, learner_id: int, conversation_id: UUID, question: str, answer: dict, schema_version: int,
                    model: str, prompt_tokens: int, completion_tokens: int, latency_ms: int,
                    quiz_choice: str | None = None) -> Message:
        with self._tx(learner_id, False) as cur:
            # Only into the learner's own conversation: the foreign key alone would accept anyone's (it ignores
            # row-level security), and the conversation row is invisible here unless it is theirs.
            cur.execute(
                "INSERT INTO messages (conversation_id, learner_id, question, answer, schema_version, model, "
                "prompt_tokens, completion_tokens, latency_ms, quiz_choice) "
                "SELECT c.id, %s, %s, %s, %s, %s, %s, %s, %s, %s FROM conversations c "
                "WHERE c.id = %s AND c.learner_id = %s RETURNING *",
                (learner_id, question, Jsonb(answer), schema_version, model, prompt_tokens, completion_tokens,
                 latency_ms, quiz_choice, conversation_id, learner_id))
            row = cur.fetchone()
        if row is None:
            raise LearnerNotFound("no such conversation for this learner")
        return Message(**row)

    def list_messages(self, learner_id: int, conversation_id: UUID) -> list[Message]:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT m.* FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                        "WHERE c.id = %s AND c.learner_id = %s ORDER BY m.created_at ASC, m.id ASC",
                        (conversation_id, learner_id))
            return [Message(**row) for row in cur.fetchall()]

    def get_message(self, learner_id: int, message_id: int) -> Message | None:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT * FROM messages WHERE id = %s AND learner_id = %s", (message_id, learner_id))
            row = cur.fetchone()
        return Message(**row) if row else None

    def answer_quiz(self, learner_id: int, message_id: int, choice: int) -> Message | None:
        with self._tx(learner_id, False) as cur:
            cur.execute("UPDATE messages SET quiz_choice = %s WHERE id = %s AND learner_id = %s AND quiz_choice IS NULL "
                        "RETURNING *", (str(choice), message_id, learner_id))
            row = cur.fetchone()
            if row is None:
                cur.execute("SELECT quiz_choice FROM messages WHERE id = %s AND learner_id = %s", (message_id, learner_id))
                existing = cur.fetchone()
                if existing is not None and existing["quiz_choice"] is not None:
                    raise AlreadyAnswered(message_id)
                return None
        return Message(**row)

    def progress(self, learner_id: int) -> list[dict]:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT domain, service, SUM(quiz_correct)::int AS quiz_correct, SUM(quiz_total)::int AS quiz_total "
                        "FROM progress WHERE learner_id = %s GROUP BY domain, service ORDER BY domain, service", (learner_id,))
            return [dict(row) for row in cur.fetchall()]

    def domain_counts(self, learner_id: int) -> dict[str, int]:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT answer->>'exam_domain' AS domain, COUNT(*)::int AS n FROM messages WHERE learner_id = %s "
                        "AND answer ? 'exam_domain' AND answer->>'exam_domain' IS NOT NULL GROUP BY 1", (learner_id,))
            return {row["domain"]: row["n"] for row in cur.fetchall()}

    def questions_today(self, learner_id: int) -> int:
        with self._tx(learner_id, False) as cur:
            cur.execute("SELECT count(*) AS n FROM messages WHERE learner_id = %s "
                        "AND created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'", (learner_id,))
            return cur.fetchone()["n"]

    def record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None:
        with self._tx(learner_id, False) as cur:
            cur.execute(
                "INSERT INTO progress (learner_id, domain, service, quiz_correct, quiz_total, last_seen) "
                "VALUES (%s, %s, %s, %s, %s, now()) ON CONFLICT (learner_id, domain, service) DO UPDATE SET "
                "quiz_correct = EXCLUDED.quiz_correct, quiz_total = EXCLUDED.quiz_total, last_seen = now()",
                (learner_id, domain, service, quiz_correct, quiz_total))

    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None:
        with self._tx(learner_id, False) as cur:
            cur.execute(  # one statement: parallel answers each add one, none overwrites another
                "INSERT INTO progress (learner_id, domain, service, quiz_correct, quiz_total, last_seen) "
                "VALUES (%s, %s, %s, %s, 1, now()) "
                "ON CONFLICT (learner_id, domain, service) "
                "DO UPDATE SET quiz_correct = progress.quiz_correct + EXCLUDED.quiz_correct, "
                "quiz_total = progress.quiz_total + 1, "
                "last_seen = now()",
                (learner_id, domain, service, 1 if correct else 0))
