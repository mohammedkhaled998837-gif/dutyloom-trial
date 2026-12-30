"""Typed errors with stable codes and the exit-status contract.

Every failure is a :class:`DutyloomError`. The code appears in JSON output, in
the audit trail and in the documentation, so it never changes without a
migration note.

Exit statuses are fixed for the whole CLI:

* ``0`` the request was answered in full,
* ``1`` the request produced a negative or partial answer,
* ``2`` the input or environment could not be used at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any, NoReturn


class ExitCode(IntEnum):
    """Process exit statuses, shared by every command."""

    OK = 0
    PARTIAL = 1
    INVALID = 2


class ErrorCode(str, Enum):
    """Stable machine-readable failure codes."""

    INVALID_INPUT = "invalid_input"
    INVALID_MONEY = "invalid_money"
    INVALID_DATE = "invalid_date"
    INVALID_PERIOD = "invalid_period"
    INVALID_IDENTIFIER = "invalid_identifier"
    INVALID_QUANTITY = "invalid_quantity"
    INVALID_RATE = "invalid_rate"
    UNKNOWN_FIELD = "unknown_field"
    UNSUPPORTED_FORMAT = "unsupported_format"

    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    DUPLICATE_CODE = "duplicate_code"
    DUPLICATE_REFERENCE = "duplicate_reference"

    INVALID_TRANSITION = "invalid_transition"
    TRADER_BLOCKED = "trader_blocked"
    CREDIT_LIMIT_EXCEEDED = "credit_limit_exceeded"
    LODGEMENT_WINDOW_CLOSED = "lodgement_window_closed"
    HEADING_RESTRICTED = "heading_restricted"
    LICENCE_REQUIRED = "licence_required"
    LICENCE_EXPIRED = "licence_expired"
    PREFERENCE_INELIGIBLE = "preference_ineligible"
    CERTIFICATE_REQUIRED = "certificate_required"
    QUOTA_EXHAUSTED = "quota_exhausted"
    QUOTA_PERIOD_MISMATCH = "quota_period_mismatch"
    FX_RATE_MISSING = "fx_rate_missing"
    DECLARATION_NOT_OPEN = "declaration_not_open"
    DECLARATION_EMPTY = "declaration_empty"
    ASSESSMENT_STALE = "assessment_stale"
    PAYMENT_EXCEEDS_BALANCE = "payment_exceeds_balance"
    BOND_LIMIT_EXCEEDED = "bond_limit_exceeded"
    BOND_EXPIRED = "bond_expired"
    DRAWBACK_WINDOW_CLOSED = "drawback_window_closed"
    DRAWBACK_INELIGIBLE = "drawback_ineligible"
    ACTOR_REQUIRED = "actor_required"
    EMPTY_RESULT = "empty_result"

    DATABASE_UNAVAILABLE = "database_unavailable"
    DATABASE_BUSY = "database_busy"
    PAYMENT_REVERSED = "payment_reversed"
    DATABASE_CORRUPT = "database_corrupt"
    MIGRATION_FAILED = "migration_failed"
    MIGRATION_GAP = "migration_gap"
    BACKUP_FAILED = "backup_failed"
    RESTORE_FAILED = "restore_failed"
    FILE_UNREADABLE = "file_unreadable"
    FILE_WRITE_FAILED = "file_write_failed"
    CONFIG_INVALID = "config_invalid"

    IMPORT_ROW_INVALID = "import_row_invalid"
    IMPORT_ABORTED = "import_aborted"


class DutyloomError(Exception):
    """A failure with a stable code, a human message and an exit status."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        exit_code: ExitCode = ExitCode.INVALID,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
        self.details: dict[str, Any] = dict(details or {})

    def with_detail(self, key: str, value: Any) -> DutyloomError:
        """Add one detail entry and return self, so construction can be chained."""
        self.details[key] = value
        return self

    def to_dict(self) -> dict[str, Any]:
        """Render the error as the JSON envelope the CLI prints on failure."""
        return {
            "ok": False,
            "error": {"code": self.code.value, "message": self.message, "details": self.details},
        }

    def __str__(self) -> str:
        return f"{self.code.value}: {self.message}"


def fail(
    code: ErrorCode,
    message: str,
    *,
    exit_code: ExitCode = ExitCode.INVALID,
    **details: Any,
) -> NoReturn:
    """Raise a :class:`DutyloomError`; keeps call sites to one line."""
    raise DutyloomError(code, message, exit_code=exit_code, details=details)


@dataclass(frozen=True)
class Notice:
    """A non-fatal observation attached to an otherwise successful result."""

    code: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class Answer:
    """A result that may have answered only part of the question."""

    payload: dict[str, Any]
    notices: list[Notice] = field(default_factory=list)

    @property
    def exit_code(self) -> ExitCode:
        return ExitCode.PARTIAL if self.notices else ExitCode.OK

    def add_notice(self, code: str, message: str, **context: Any) -> None:
        self.notices.append(Notice(code=code, message=message, context=dict(context)))
