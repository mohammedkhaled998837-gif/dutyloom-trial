"""The SQLite store: one connection, explicit transactions, one audit path.

A multi-row write happens inside exactly one ``BEGIN IMMEDIATE`` transaction, so
the check-then-write rules (trader status, quota allocation, bond limits) re-read
inside the same lock that guards the write. Nested calls join the outer
transaction instead of opening a second one, which keeps repository composition
safe: a service can call three repositories and still get one atomic write.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from pathlib import Path
from typing import Any

from dutyloom.clock import (
    UTC,
    Clock,
    SystemClock,
    day_of,
    day_window,
    format_instant,
    month_key,
    parse_instant,
)
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.retry import DEFAULT_POLICY, RetryPolicy, is_busy, retry_call
from dutyloom.store.ids import IdAllocator

BUSY_TIMEOUT_MS = 5000


def _translate(error: sqlite3.Error, sql: str) -> DutyloomError:
    """Turn a SQLite failure into a typed error that names the statement's shape."""
    code = (
        ErrorCode.DATABASE_UNAVAILABLE
        if "locked" in str(error) or "unable to open" in str(error)
        else ErrorCode.DATABASE_CORRUPT
    )
    return DutyloomError(
        code,
        "the database rejected a statement",
        details={"error": str(error), "statement": sql.strip().splitlines()[0][:120]},
    )


@dataclass
class Session:
    """A handle on the open connection, carrying the actor every write is audited under."""

    connection: sqlite3.Connection
    actor: str
    ids: IdAllocator
    clock: Clock
    timezone: tzinfo = UTC
    depth: int = 0

    def today(self) -> date:
        """The operator's calendar day, from this session's clock and timezone."""
        return day_of(self.clock.now(), self.timezone)

    def tomorrow(self) -> datetime:
        """Exclusive end of the desk day, including days with an offset change."""
        return day_window(self.today(), self.timezone)[1]

    def require_occurred(self, instant: datetime) -> None:
        """Recorded events may be entered through today in the desk's zone."""
        when = day_of(instant, self.timezone)
        today = self.today()
        if when > today:
            raise DutyloomError(
                ErrorCode.INVALID_DATE,
                f"event date {when} is after today ({today})",
                details={"date": when.isoformat(), "today": today.isoformat()},
            )

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run one statement and return the number of rows it touched."""
        try:
            return self.connection.execute(sql, tuple(params)).rowcount
        except sqlite3.IntegrityError:
            raise
        except sqlite3.Error as exc:
            raise _translate(exc, sql) from exc

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        try:
            return list(self.connection.execute(sql, tuple(params)).fetchall())
        except sqlite3.Error as exc:
            raise _translate(exc, sql) from exc

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        try:
            row: sqlite3.Row | None = self.connection.execute(sql, tuple(params)).fetchone()
            return row
        except sqlite3.Error as exc:
            raise _translate(exc, sql) from exc

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        row = self.query_one(sql, params)
        return None if row is None else row[0]

    @contextmanager
    def savepoint(self, name: str = "dry_run") -> Iterator[None]:
        """Run a block and undo it, whatever it did.

        This is what makes a dry run exact: the caller runs the real write path and
        the savepoint discards the result, so the report describes what would have
        happened rather than what a second, simplified validator thinks would have
        happened. The name is an internal constant, never user input.
        """
        self.execute(f"SAVEPOINT {name}")
        try:
            yield
        finally:
            self.execute(f"ROLLBACK TO {name}")
            self.execute(f"RELEASE {name}")

    def count(self, sql: str, params: Sequence[Any] = ()) -> int:
        value: object = self.scalar(sql, params)
        if value is None:
            return 0
        if isinstance(value, bool) or not isinstance(value, int):
            raise DutyloomError(
                ErrorCode.DATABASE_CORRUPT,
                "count query returned a non-integer",
                details={"value": repr(value)},
            )
        return value

    def record(
        self,
        entity: str,
        entity_id: str,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> str:
        """Append one audit event; every mutation path calls this exactly once."""
        if not self.actor.strip():
            raise DutyloomError(ErrorCode.ACTOR_REQUIRED, "an audit event needs a non-blank actor")
        event_id = self.ids.new(EntityPrefix.AUDIT)
        self.connection.execute(
            """
            INSERT INTO audit_events (id, entity, entity_id, action, actor, at, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                entity,
                entity_id,
                action,
                self.actor,
                format_instant(self.clock.now()),
                json.dumps(payload or {}, sort_keys=True),
            ),
        )
        return event_id


class Store:
    """Owns the connection and the transaction depth."""

    def __init__(
        self,
        path: Path,
        *,
        clock: Clock | None = None,
        timezone: tzinfo = UTC,
        random_bytes: Callable[[int], bytes] | None = None,
        timeout: float = BUSY_TIMEOUT_MS / 1000,
        read_only: bool = False,
        retry_policy: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.path = Path(path)
        self.clock: Clock = clock or SystemClock()
        self.timezone: tzinfo = timezone
        self._timeout = timeout
        self._read_only = read_only
        self._connection: sqlite3.Connection | None = None
        self._depth = 0
        self._ids = IdAllocator(self.clock, random_bytes) if random_bytes else IdAllocator(self.clock)
        self._retry_policy = retry_policy or DEFAULT_POLICY
        self._sleep = sleep

    def connect(self) -> sqlite3.Connection:
        """Open a read snapshot or prepare a private, writable database."""
        if self._connection is not None:
            return self._connection
        if self._read_only:
            target = self.path.resolve().as_uri() + "?mode=ro"
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            target = str(self.path)
        try:
            connection = sqlite3.connect(
                target, uri=self._read_only, timeout=self._timeout, isolation_level=None
            )
        except sqlite3.Error as exc:
            raise DutyloomError(
                ErrorCode.DATABASE_UNAVAILABLE,
                "could not open the database",
                details={"path": str(self.path), "error": str(exc)},
            ) from exc
        try:
            connection.row_factory = sqlite3.Row
            tz = self.timezone
            connection.create_function(
                "desk_month", 1, lambda stamp: month_key(parse_instant(stamp), tz), deterministic=True
            )
            if not self._read_only:
                connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
            if self._read_only:
                # All checks see one snapshot, including commits still in the WAL.
                connection.execute("BEGIN")
            else:
                connection.execute("PRAGMA synchronous = NORMAL")
                self.path.chmod(0o600)
        except BaseException:
            connection.close()
            raise
        self._connection = connection
        return connection

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
            self._depth = 0

    def __enter__(self) -> Store:
        self.connect()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def session(self, actor: str) -> Session:
        """A session on the open connection; writes belong inside :meth:`transaction`."""
        if not actor.strip():
            raise DutyloomError(ErrorCode.ACTOR_REQUIRED, "every session needs an actor for the audit trail")
        return Session(
            connection=self.connect(),
            actor=actor,
            ids=self._ids,
            clock=self.clock,
            timezone=self.timezone,
        )

    @contextmanager
    def transaction(self, actor: str) -> Iterator[Session]:
        """One write transaction; a nested call joins the transaction already open."""
        connection = self.connect()
        session = Session(
            connection=connection,
            actor=actor,
            ids=self._ids,
            clock=self.clock,
            timezone=self.timezone,
        )
        outermost = self._depth == 0
        if outermost:
            retry_call(
                lambda: connection.execute("BEGIN IMMEDIATE"),
                policy=self._retry_policy,
                retry_on=(sqlite3.OperationalError,),
                should_retry=is_busy,
                sleep=self._sleep,
                describe="begin transaction",
            )
        self._depth += 1
        session.depth = self._depth
        try:
            yield session
        except BaseException:
            self._depth -= 1
            if outermost:
                connection.execute("ROLLBACK")
            raise
        else:
            self._depth -= 1
            if outermost:
                connection.execute("COMMIT")

    def read(self, actor: str) -> Session:
        """A session for reads that need no transaction of their own."""
        return self.session(actor)

    def integrity_check(self) -> list[str]:
        """Run SQLite's integrity check and return only the problems it reports."""
        rows = self.session("system").query("PRAGMA integrity_check")
        return [str(row[0]) for row in rows if str(row[0]).lower() != "ok"]
