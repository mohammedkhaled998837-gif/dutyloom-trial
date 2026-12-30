"""Output formatting for the supported shapes: table, key/value, JSON and CSV.

A command produces one payload dictionary. ``table`` prints the human view,
``kv`` prints one record as a column of field and value, ``json`` prints the
payload exactly as the domain produced it, and ``csv`` prints the payload's
``rows`` list so it can be piped into a spreadsheet. The renderer never computes a
value: every number it prints already exists in the payload.

A nested object is not printed inside a cell: the table expands it into columns
named after its path (``received.count``), because a cell holding a JSON document
wraps into unreadable shards in a terminal. A detail view uses ``kv`` for the same
reason - one record of twenty-six fields is a column of twenty-six lines, not a
row twenty-six columns wide.
"""

from __future__ import annotations

import csv
import json
import sys
from collections.abc import Mapping, Sequence
from typing import Any, TextIO

from rich.console import Console
from rich.table import Table

MAX_COLUMN_WIDTH = 48


def write_json(payload: Mapping[str, Any], stream: TextIO | None = None) -> None:
    target = stream or sys.stdout
    json.dump(payload, target, indent=2, sort_keys=True, default=str)
    target.write("\n")


def write_csv(rows: Sequence[Mapping[str, Any]], stream: TextIO | None = None) -> None:
    target = stream or sys.stdout
    if not rows:
        return
    columns = list(rows[0].keys())
    writer = csv.DictWriter(target, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({column: _flatten(row.get(column)) for column in columns})


def write_table(
    rows: Sequence[Mapping[str, Any]], title: str | None = None, stream: TextIO | None = None
) -> None:
    console = Console(file=stream or sys.stdout, width=120, soft_wrap=False)
    if not rows:
        console.print("[dim]no rows[/dim]")
        return
    table = Table(title=title, header_style="bold", show_lines=False)
    columns = list(rows[0].keys())
    for column in columns:
        table.add_column(column.replace("_", " "), overflow="fold", max_width=MAX_COLUMN_WIDTH)
    for row in rows:
        table.add_row(*[_flatten(row.get(column)) for column in columns])
    console.print(table)


def emit(
    payload: Mapping[str, Any],
    *,
    fmt: str,
    title: str | None = None,
    rows_key: str = "rows",
    stream: TextIO | None = None,
) -> None:
    """Print a payload in the requested shape."""
    if fmt == "json":
        write_json(payload, stream)
        return
    raw_rows = payload.get(rows_key, [])
    rows: list[Mapping[str, Any]] = (
        [row for row in raw_rows if isinstance(row, Mapping)] if isinstance(raw_rows, list) else []
    )
    # A reconciliation needs a full column of figures for each month or trader.
    figures = {"opening", "closing", "charges"}
    if not rows and figures <= payload.keys():
        rows = [{k: v for k, v in payload.items() if not isinstance(v, list)}]
    if fmt in ("table", "kv") and rows and figures <= rows[0].keys():
        for row in rows:
            write_key_value({}, [row], title=title, stream=stream)
        if len(rows) > 1 or "opening" not in payload:
            _print_summary(payload, stream)
        return
    if fmt == "kv":
        write_key_value(payload, rows, title=title, stream=stream)
        return
    if fmt == "csv":
        write_csv(_expanded(rows), stream)
        return
    if _has_nested(rows):
        # A record whose fields are themselves records is not a table row: printing it as one
        # gives sixteen columns in an eighty-column terminal, each wrapping to a shard. The
        # record reads as a column of field and value instead.
        write_key_value(payload, rows, title=title, stream=stream)
        return
    write_table(rows, title=title, stream=stream)
    _print_summary(payload, stream)


def write_key_value(
    payload: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    *,
    title: str | None = None,
    stream: TextIO | None = None,
) -> None:
    """One record as a column of field and value, for a view that is not a list.

    A declaration carries twenty-six fields. Printed as one table row they wrap to a character
    per line in a terminal, which is not a reading of the record at all.
    """
    target = stream or sys.stdout
    if title:
        target.write(f"{title}\n")
    scalars: list[tuple[str, object]] = [
        (key, value) for key, value in payload.items() if not isinstance(value, (list, dict))
    ]
    seen = {key for key, _ in scalars}
    if rows:
        # The payload's own scalars come first, then the record's, without repeating a field the
        # payload already printed: the reader should not meet the month twice.
        scalars.extend((key, value) for key, value in rows[0].items() if key not in seen)
    width = max((len(key) for key, _ in scalars), default=0)
    for key, value in scalars:
        target.write(f"{key.replace('_', ' '):<{width}}  {_flatten(value)}\n")
    for key, value in payload.items():
        if isinstance(value, list):
            target.write(f"{key.replace('_', ' '):<{width}}  {len(value)} row(s)\n")


def _print_summary(payload: Mapping[str, Any], stream: TextIO | None) -> None:
    """Print the scalar fields of a payload as a short trailing block."""
    scalars = {
        key: value
        for key, value in payload.items()
        if not isinstance(value, (list, dict)) and value is not None
    }
    if not scalars:
        return
    target = stream or sys.stdout
    target.write("\n")
    for key, value in scalars.items():
        target.write(f"{key.replace('_', ' ')}: {value}\n")


def _flatten(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(_flatten(item) for item in value)
    if isinstance(value, dict):
        return "; ".join(f"{key}={_flatten(item)}" for key, item in value.items())
    return str(value)


def _has_nested(rows: Sequence[Mapping[str, Any]]) -> bool:
    """Whether any row carries an object or a list as one of its fields."""
    return any(isinstance(value, (dict, list)) for row in rows for value in row.values())


def _expanded(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rows with their nested objects lifted into columns named after their path.

    A cash report printed ``received {"count": 1, "total": "$500.00"}`` in one cell, which wraps
    into three broken lines in an eighty-column terminal. The count and the total are two
    columns, and the table can size them.
    """
    if not rows:
        return []
    expanded: list[dict[str, Any]] = []
    for row in rows:
        flat: dict[str, Any] = {}
        for key, value in row.items():
            if isinstance(value, dict):
                for inner_key, inner_value in value.items():
                    flat[f"{key}.{inner_key}"] = inner_value
            else:
                flat[key] = value
        expanded.append(flat)
    return expanded


def notice_line(notices: Sequence[str]) -> str:
    """A single readable line for non-fatal notices."""
    if not notices:
        return ""
    return "; ".join(notices)
