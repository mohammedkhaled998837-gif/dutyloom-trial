"""Row helpers and small shared value objects.

The store hands back :class:`sqlite3.Row` objects; these helpers turn one
column into a validated Python value and raise a typed error naming the column
when the stored data does not have the expected shape. That keeps every spec
module free of defensive casts.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Any, Protocol, TypeVar

from dutyloom.clock import parse_day, parse_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.spec.enums import LabelledEnum

Row = sqlite3.Row
_E = TypeVar("_E", bound=LabelledEnum)


class RowLike(Protocol):
    """Anything a reader can take a column out of by name.

    A repo hands back a `sqlite3.Row`; a report that runs its own query can hand back a plain
    dict. Both answer `row[key]`, so both are readable, and a reader that insisted on the sqlite
    type would force every caller to convert.
    """

    def __getitem__(self, key: str) -> Any: ...


def _missing(key: str) -> DutyloomError:
    return DutyloomError(
        ErrorCode.DATABASE_CORRUPT,
        "row is missing a column the schema promises",
        details={"column": key},
    )


def _value(row: RowLike, key: str) -> object:
    try:
        return row[key]
    except (IndexError, KeyError) as exc:
        raise _missing(key) from exc


def text_of(row: RowLike, key: str) -> str:
    value = _value(row, key)
    if not isinstance(value, str):
        raise DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "column should hold text",
            details={"column": key, "type": type(value).__name__},
        )
    return value


def optional_text_of(row: RowLike, key: str) -> str | None:
    value = _value(row, key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "column should hold text or NULL",
            details={"column": key, "type": type(value).__name__},
        )
    return value


def int_of(row: RowLike, key: str) -> int:
    value = _value(row, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "column should hold an integer",
            details={"column": key, "type": type(value).__name__},
        )
    return value


def optional_int_of(row: RowLike, key: str) -> int | None:
    value = _value(row, key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "column should hold an integer or NULL",
            details={"column": key, "type": type(value).__name__},
        )
    return value


def bool_of(row: Row, key: str) -> bool:
    value = int_of(row, key)
    if value not in (0, 1):
        raise DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "column should hold 0 or 1",
            details={"column": key, "value": value},
        )
    return value == 1


def instant_of(row: RowLike, key: str) -> datetime:
    return parse_instant(text_of(row, key))


def optional_instant_of(row: RowLike, key: str) -> datetime | None:
    raw = optional_text_of(row, key)
    return parse_instant(raw) if raw is not None else None


def day_of(row: Row, key: str) -> date:
    return parse_day(text_of(row, key))


def optional_day_of(row: Row, key: str) -> date | None:
    raw = optional_text_of(row, key)
    return parse_day(raw) if raw is not None else None


def enum_of(row: RowLike, key: str, kind: type[_E]) -> _E:
    return kind.parse(text_of(row, key), field=key)


def as_mapping(row: Row) -> dict[str, Any]:
    """Materialise a row so it can be inspected by helpers in tests."""
    return {key: row[key] for key in row}
