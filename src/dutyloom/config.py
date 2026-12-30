"""Runtime configuration, read once at the edge and injected downwards.

The domain never reads the environment. :meth:`Settings.from_env` is the only
place a process environment is consulted, and it validates every value before
anything else runs, so a bad setting fails at startup with one clear error
instead of halfway through a write.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dutyloom.errors import DutyloomError, ErrorCode

VALID_LOG_LEVELS: Final = ("debug", "info", "warning", "error")
VALID_OUTPUT_FORMATS: Final = ("table", "kv", "json", "csv")
DEFAULT_PAGE_SIZE: Final = 50
MAX_PAGE_SIZE: Final = 1000


def _pinned_now(raw: str) -> datetime | None:
    """The instant the process should believe it is, when a replay or a test pins one."""
    if not raw:
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise DutyloomError(
            ErrorCode.CONFIG_INVALID,
            "the pinned instant is not an ISO-8601 timestamp",
            details={"value": raw},
        ) from exc
    if moment.tzinfo is None:
        raise DutyloomError(
            ErrorCode.CONFIG_INVALID,
            "the pinned instant needs an offset",
            details={"value": raw},
        )
    return moment


@dataclass(frozen=True)
class Settings:
    """Everything the process needs to run, resolved and validated."""

    db_path: Path
    actor: str
    log_level: str = "info"
    page_size: int = DEFAULT_PAGE_SIZE
    output_format: str = "table"
    backup_dir: Path | None = None
    json_logs: bool = False
    operator_timezone: str = "UTC"
    pinned_now: datetime | None = None

    def __post_init__(self) -> None:
        if self.log_level not in VALID_LOG_LEVELS:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "unknown log level",
                details={"level": self.log_level, "allowed": list(VALID_LOG_LEVELS)},
            )
        if self.output_format not in VALID_OUTPUT_FORMATS:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "unknown output format",
                details={"format": self.output_format, "allowed": list(VALID_OUTPUT_FORMATS)},
            )
        if not 1 <= self.page_size <= MAX_PAGE_SIZE:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                f"page size must be between 1 and {MAX_PAGE_SIZE}",
                details={"page_size": self.page_size},
            )

    def tz(self) -> tzinfo:
        """The calendar the desk works in, resolved once and validated here."""
        try:
            return ZoneInfo(self.operator_timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "unknown operator timezone",
                details={"timezone": self.operator_timezone},
            ) from exc

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        """Build settings from an environment mapping, applying defaults."""
        raw_db = env.get("DUTYLOOM_DB_PATH", "").strip()
        db_path = Path(raw_db).expanduser() if raw_db else Path("dutyloom.db")
        raw_backup = env.get("DUTYLOOM_BACKUP_DIR", "").strip()
        backup_dir = Path(raw_backup).expanduser() if raw_backup else None
        actor = env.get("DUTYLOOM_ACTOR", "").strip()
        pinned = _pinned_now(env.get("DUTYLOOM_NOW", "").strip())
        page_raw = env.get("DUTYLOOM_PAGE_SIZE", "").strip()
        try:
            page_size = int(page_raw) if page_raw else DEFAULT_PAGE_SIZE
        except ValueError as exc:
            raise DutyloomError(
                ErrorCode.CONFIG_INVALID,
                "page size is not a whole number",
                details={"value": page_raw},
            ) from exc
        return cls(
            db_path=db_path,
            actor=actor,
            log_level=env.get("DUTYLOOM_LOG_LEVEL", "info").strip() or "info",
            page_size=page_size,
            output_format=env.get("DUTYLOOM_OUTPUT", "table").strip() or "table",
            backup_dir=backup_dir,
            json_logs=env.get("DUTYLOOM_JSON_LOGS", "").strip().lower() in {"1", "true", "yes"},
            operator_timezone=env.get("DUTYLOOM_TZ", "UTC").strip() or "UTC",
            pinned_now=pinned,
        )

    def require_actor(self) -> str:
        """The name this run's writes are audited under, or a refusal.

        Asked for where a write begins, not where the program starts: reading a report or asking
        for help needs no audit name, and refusing them made ``--actor`` look like a flag that did
        nothing (defect 13). A command line that names an actor satisfies this exactly as the
        variable does.
        """
        if not self.actor.strip():
            raise DutyloomError(
                ErrorCode.ACTOR_REQUIRED,
                "an actor name is required: pass --actor or set DUTYLOOM_ACTOR",
            )
        return self.actor

    def with_overrides(
        self,
        *,
        db_path: Path | None = None,
        actor: str | None = None,
        output_format: str | None = None,
        page_size: int | None = None,
    ) -> Settings:
        """Return a copy carrying the values the command line overrides."""
        return Settings(
            db_path=db_path or self.db_path,
            actor=actor or self.actor,
            log_level=self.log_level,
            page_size=page_size or self.page_size,
            output_format=output_format or self.output_format,
            backup_dir=self.backup_dir,
            json_logs=self.json_logs,
            operator_timezone=self.operator_timezone,
            pinned_now=self.pinned_now,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "db_path": str(self.db_path),
            "actor": self.actor,
            "log_level": self.log_level,
            "page_size": self.page_size,
            "output_format": self.output_format,
            "backup_dir": str(self.backup_dir) if self.backup_dir else None,
            "json_logs": self.json_logs,
            "operator_timezone": self.operator_timezone,
        }
