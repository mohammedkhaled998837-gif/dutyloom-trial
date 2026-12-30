"""The local error ledger: a durable record of every crash this process saw.

A CLI that dies with a traceback on stderr loses it the moment the terminal
scrolls. The ledger writes one JSON line per unexpected failure next to the
database, so ``dutyloom errors list`` can answer "did this happen to anyone else,
and how often" without a hosted service.

Failures are grouped by a fingerprint built from the exception type, the message
with the volatile parts removed, and the innermost frame's function name. Two
crashes from the same line of the same function land on one fingerprint even when
their messages carry different ids and paths.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from dutyloom.clock import UTC

ERROR_LOG_ENV = "DUTYLOOM_ERROR_LOG"
DEFAULT_DB = "dutyloom.db"
_NUMBER = re.compile(r"\b\d+\b")
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_UUIDISH = re.compile(r"\b[0-9A-Z]{26}\b")


def ledger_path(env: dict[str, str] | None = None) -> Path:
    """Where the ledger lives: explicit override, else beside the database."""
    source = os.environ if env is None else env
    explicit = source.get(ERROR_LOG_ENV, "").strip()
    if explicit:
        return Path(explicit)
    db = Path(source.get("DUTYLOOM_DB_PATH", "").strip() or DEFAULT_DB)
    return db.with_name(f"{db.name}.errors.jsonl")


def normalise(message: str) -> str:
    """Strip the parts of a message that differ between two runs of one bug."""
    text = _UUIDISH.sub("<id>", message)
    text = _QUOTED.sub("<value>", text)
    return _NUMBER.sub("<n>", text).strip()


def fingerprint(exc_type: str, message: str, where: str) -> str:
    """A stable short id for one kind of crash."""
    seed = "|".join((exc_type, normalise(message), where))
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Crash:
    """One recorded failure."""

    fingerprint: str
    kind: str
    message: str
    where: str
    occurred_at: datetime
    argv: tuple[str, ...]
    traceback_text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "fingerprint": self.fingerprint,
            "kind": self.kind,
            "message": self.message,
            "where": self.where,
            "occurred_at": self.occurred_at.isoformat(),
            "argv": list(self.argv),
            "traceback": self.traceback_text,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Crash:
        return cls(
            fingerprint=str(payload["fingerprint"]),
            kind=str(payload["kind"]),
            message=str(payload["message"]),
            where=str(payload["where"]),
            occurred_at=datetime.fromisoformat(str(payload["occurred_at"])),
            argv=tuple(str(item) for item in payload.get("argv", [])),
            traceback_text=str(payload.get("traceback", "")),
        )


def _innermost(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return ""
    last = frames[-1]
    return f"{Path(last.filename).name}:{last.name}"


def record(
    exc: BaseException,
    *,
    argv: tuple[str, ...] | list[str] = (),
    occurred_at: datetime | None = None,
    path: Path | None = None,
) -> Crash:
    """Append one crash to the ledger and return what was written."""
    where = _innermost(exc)
    moment = occurred_at or datetime.now(tz=UTC)
    crash = Crash(
        fingerprint=fingerprint(type(exc).__name__, str(exc), where),
        kind=type(exc).__name__,
        message=str(exc),
        where=where,
        occurred_at=moment,
        argv=tuple(argv),
        traceback_text="".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    )
    target = path or ledger_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(crash.to_dict(), sort_keys=True) + "\n")
    return crash


def read(*, path: Path | None = None, limit: int | None = None) -> list[Crash]:
    """Recorded crashes, newest first. A missing ledger is an empty list.

    ``limit`` is a page for a listing. Everything that counts crashes passes None, because a
    tally of the last page is a tally of the last page (docs/lessons.md).
    """
    target = path or ledger_path()
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    crashes: list[Crash] = []
    for line in lines[-limit:] if limit is not None else lines:
        if not line.strip():
            continue
        try:
            crashes.append(Crash.from_dict(json.loads(line)))
        except (KeyError, ValueError):
            continue
    crashes.reverse()
    return crashes


def tally(*, path: Path | None = None) -> dict[str, int]:
    """How often each fingerprint has happened, most frequent first."""
    counts: dict[str, int] = {}
    for crash in read(path=path):
        counts[crash.fingerprint] = counts.get(crash.fingerprint, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: item[1], reverse=True))
