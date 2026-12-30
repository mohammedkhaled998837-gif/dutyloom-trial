"""SQL building blocks with the discipline the whole store relies on.

Three rules live here so they cannot be forgotten at a call site:

* values are always bound parameters, never interpolated;
* an IN-list is passed as one JSON array and expanded with ``json_each``;
* a SQL identifier (a table or column name) only ever comes from a closed
  allowlist, and anything else raises a typed error.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, Final

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode

_SAFE_IDENTIFIER = r"^[a-z][a-z0-9_]{0,62}$"


def require_window(start: datetime, end: datetime) -> None:
    """Refuse a reporting window that ends before it starts.

    Every in-window query in the store needs this, and five of them wrote it out with their own
    error details - two with none at all, so the reader could not see which window was wrong.
    One rule, one shape of refusal, beside the other store disciplines.
    """
    if start > end:
        raise DutyloomError(
            ErrorCode.INVALID_PERIOD,
            "the window ends before it starts",
            details={"start": format_instant(start), "end": format_instant(end)},
        )


SORTABLE_TABLES: Final = (
    "traders",
    "headings",
    "preference_programs",
    "quotas",
    "fx_rates",
    "shipments",
    "declarations",
    "declaration_lines",
    "assessments",
    "assessment_lines",
    "payments",
    "payment_allocations",
    "bonds",
    "transit_movements",
    "drawback_claims",
    "licences",
    "audit_events",
)

SORTABLE_COLUMNS: Final = (
    "created_at",
    "updated_at",
    "code",
    "name",
    "state",
    "status",
    "amount_cents",
    "duty_cents",
    "total_cents",
    "arrival_at",
    "received_at",
    "line_no",
    "version",
    "id",
)


def identifier(name: str, *, allowed: Sequence[str]) -> str:
    """Return a SQL identifier only when it is on the caller's allowlist."""
    if not re.match(_SAFE_IDENTIFIER, name) or name not in allowed:
        raise DutyloomError(
            ErrorCode.UNKNOWN_FIELD,
            "unknown SQL identifier",
            details={"name": name},
        )
    return name


def sort_clause(column: str, direction: str, *, allowed: Sequence[str] = SORTABLE_COLUMNS) -> str:
    """Build a safe ``ORDER BY`` fragment from an allowlisted column and direction."""
    safe_column = identifier(column, allowed=allowed)
    safe_direction = "DESC" if direction.strip().lower() == "desc" else "ASC"
    return f"{safe_column} {safe_direction}"


def limit_tail(limit: int | None, offset: int = 0) -> tuple[str, list[object]]:
    """The LIMIT/OFFSET tail of a listing query, and the values it binds.

    ``None`` means every matching row. A caller that adds the rows up passes ``None``:
    a figure read off a page is a smaller figure, silently, and nothing downstream can
    tell (docs/lessons.md). Keeping that rule here means a new listing cannot get it
    wrong in a way a reader has to notice.
    """
    if limit is None:
        # SQLite only accepts OFFSET behind a LIMIT, and -1 is how it spells "no limit".
        return ("LIMIT -1 OFFSET ?", [offset]) if offset else ("", [])
    return "LIMIT ? OFFSET ?", [limit, offset]


def json_array(values: Iterable[Any]) -> str:
    """Encode a list as one JSON parameter for ``json_each``."""
    return json.dumps(list(values), separators=(",", ":"))


def escape_like(text: str) -> str:
    """Escape ``%``, ``_`` and the escape character so LIKE matches literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def like_pattern(text: str) -> str:
    """A ``%…%`` pattern around escaped user text, for ``LIKE ? ESCAPE '\\'``."""
    return f"%{escape_like(text)}%"


def placeholders(count: int) -> str:
    """``?, ?, ?`` for a fixed-size parameter list."""
    if count < 1:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "placeholder count must be positive")
    return ", ".join("?" for _ in range(count))
