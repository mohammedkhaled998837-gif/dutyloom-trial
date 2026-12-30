"""Input validation shared by every command.

Each function turns operator input into the value the store expects, or refuses
it with a typed error naming the field. Nothing here trims silently, guesses a
default, or accepts a value it cannot represent exactly.
"""

from __future__ import annotations

from datetime import date

from dutyloom.clock import parse_day
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import require_currency as require_currency_code
from dutyloom.periods import DatePeriod

CODE_MAX = 24
NAME_MAX = 160
DESCRIPTION_MAX = 400
REFERENCE_MAX = 60
NOTES_MAX = 2000


def require_code(value: str, *, field: str = "code") -> str:
    """A short identifier: letters, digits, dash, dot and underscore."""
    raw = value.strip()
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_INPUT, f"{field} is empty")
    if len(raw) > CODE_MAX:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} is longer than {CODE_MAX} characters",
            details={"value": raw},
        )
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._")
    if any(char not in allowed for char in raw):
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} may only contain letters, digits, dash, dot and underscore",
            details={"value": raw},
        )
    return raw


def require_name(value: str, *, field: str = "name") -> str:
    raw = " ".join(value.split())
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_INPUT, f"{field} is empty")
    if len(raw) > NAME_MAX:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} is longer than {NAME_MAX} characters",
            details={"length": len(raw)},
        )
    return raw


def require_description(value: str) -> str:
    raw = " ".join(value.split())
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "description is empty")
    if len(raw) > DESCRIPTION_MAX:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"description is longer than {DESCRIPTION_MAX} characters",
            details={"length": len(raw)},
        )
    return raw


def require_reason(value: str | None, *, message: str, **details: object) -> str:
    """The reason a change has to carry, or the refusal the caller words for its own action.

    Twenty-eight places asked the same question - is there something here after trimming - and
    each wrote the check out beside its own sentence. The sentence stays with the action, because
    it names what the broker was doing; the check lives here.
    """
    note = require_notes(value) or ""
    if not note:
        raise DutyloomError(ErrorCode.INVALID_INPUT, message, details=dict(details))
    return note


def require_notes(value: str | None) -> str | None:
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    if len(raw) > NOTES_MAX:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"notes are longer than {NOTES_MAX} characters",
            details={"length": len(raw)},
        )
    return raw


def require_reference(value: str, *, field: str = "reference") -> str:
    raw = value.strip()
    if not raw:
        raise DutyloomError(ErrorCode.INVALID_INPUT, f"{field} is empty")
    if len(raw) > REFERENCE_MAX:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} is longer than {REFERENCE_MAX} characters",
            details={"value": raw},
        )
    return raw


def require_country(value: str, *, field: str = "country") -> str:
    raw = value.strip()
    if len(raw) != 2 or not raw.isascii() or not raw.isalpha():
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} must be a two-letter code",
            details={"value": value},
        )
    return raw.upper()


def require_currency(value: str) -> str:
    """The currency rule, kept in :mod:`dutyloom.money` so the store can ask it too."""
    return require_currency_code(value)


def require_port(value: str) -> str:
    raw = value.strip().upper()
    if not raw or len(raw) > 12:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "port code must be 1-12 characters",
            details={"value": value},
        )
    return raw


def require_day(value: str, *, field: str = "date") -> date:
    try:
        return parse_day(value)
    except DutyloomError as exc:
        raise DutyloomError(
            ErrorCode.INVALID_DATE, f"{field} is not a valid date", details={"value": value}
        ) from exc


def require_period(start: str, end: str, *, field: str = "period") -> DatePeriod:
    try:
        return DatePeriod.parse(start, end)
    except DutyloomError as exc:
        raise DutyloomError(
            ErrorCode.INVALID_PERIOD,
            f"{field} is not a valid date range",
            details={"start": start, "end": end},
        ) from exc


def require_horizon(days: int, *, field: str = "days") -> int:
    """Refuse a look-ahead window that runs backwards.

    A licence renewal list and the licence service both ask "what stops in the next N days", and
    both wrote the same refusal. A negative window is not a shorter window: it is a question the
    caller did not mean to ask.
    """
    if days < 0:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "the window cannot be negative",
            details={field: days},
        )
    return days


def require_extension(current_end: date, requested_end: date, *, field: str, subject: str) -> None:
    """Refuse an "extension" that does not move the last day forward.

    A licence, a quota and a preference program all get extended when the authority reissues
    them, and all three wrote this rule out. An extension that shortens or keeps the same last
    day is not an extension: it is a correction, and it would silently take away days somebody is
    relying on.
    """
    if requested_end <= current_end:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "an extension has to move the last day forward",
            details={
                subject: field,
                "current": current_end.isoformat(),
                "requested": requested_end.isoformat(),
            },
        )


def require_non_negative_int(value: int, *, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"{field} must be a non-negative whole number",
            details={"value": repr(value)},
        )
    return value
