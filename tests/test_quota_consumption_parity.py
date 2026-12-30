"""A quota is used when it makes the line cheaper, and both the preview and the charge agree.

The rule used to be two copies of a basis-point comparison, which is meaningless on a specific-duty
heading: the heading has no ad valorem rate, so every in-quota rate looked equal to it and the quota
was never drawn on. The rule now lives in `duty.quota_lowers_the_charge`, and the preview asks it too,
so a preview cannot promise a quota the assessment will ignore.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def _open_quota(cli: Any, heading: str, rate: str, limit: str = "5000") -> str:
    opened = cli(
        "quota",
        "open",
        "--heading",
        heading,
        "--limit",
        limit,
        "--rate",
        rate,
        "--from",
        "2026-01-01",
        "--to",
        "2026-06-30",
    )
    assert opened.code == 0, opened.text
    assert opened.payload is not None
    return str(opened.payload["quota"])


def _draft(
    cli: Any,
    number: str,
    shipment: str,
    heading: str,
    quantity: str,
    price: str,
    licence: str | None = None,
) -> None:
    created = cli(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        shipment,
        "--currency",
        "EUR",
        "--freight",
        "0",
        "--insurance",
        "0",
    )
    assert created.code == 0, created.text
    args = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        heading,
        "--description",
        "Goods under quota",
        "--quantity",
        quantity,
        "--unit-price",
        price,
        "--origin",
        "DE",
    ]
    if licence is not None:
        args += ["--licence", licence]
    added = cli(*args)
    assert added.code == 0, added.text


def test_a_free_quota_is_drawn_on_even_on_a_specific_heading(
    seeded: dict[str, str], pinned: FixedClock, cli: Callable[..., CliResult]
) -> None:
    quota = _open_quota(cli, "2202.10", "0%")
    _draft(cli, "DECL-Q1", "SHP-1", "2202.10", "18000", "0.42", licence="LIC-9")
    lodged = cli("declaration", "lodge", "--declaration", "DECL-Q1")
    assert lodged.code == 0, lodged.text
    assessed = cli("declaration", "assess", "--declaration", "DECL-Q1")
    assert assessed.code == 0, assessed.text
    usage = cli("quota", "usage", "--quota", quota)
    assert usage.payload is not None
    assert usage.payload["lines"], "the in-quota line did not consume the quota"


def test_the_preview_and_the_charge_name_the_same_quota(
    seeded: dict[str, str], pinned: FixedClock, cli: Callable[..., CliResult]
) -> None:
    quota = _open_quota(cli, "2202.10", "0%")
    _draft(cli, "DECL-Q2", "SHP-1", "2202.10", "5000", "0.42", licence="LIC-9")
    preview = cli("declaration", "lodge", "--declaration", "DECL-Q2", "--dry-run")
    assert preview.code == 0, preview.text
    assert preview.payload is not None
    shown = {row["quota"] for row in preview.payload["quota"]}
    assert quota in shown
    lodged = cli("declaration", "lodge", "--declaration", "DECL-Q2")
    assert lodged.code == 0, lodged.text
    assessed = cli("declaration", "assess", "--declaration", "DECL-Q2")
    assert assessed.code == 0, assessed.text
    usage = cli("quota", "usage", "--quota", quota)
    assert usage.payload is not None
    assert usage.payload["lines"]


def test_a_quota_that_costs_more_than_the_heading_is_ignored(
    seeded: dict[str, str], pinned: FixedClock, cli: Callable[..., CliResult]
) -> None:
    """A 12% in-quota rate on an 8% heading is not a favour, and the charge must not use it."""
    _open_quota(cli, "8471.30", "12%")
    _draft(cli, "DECL-Q3", "SHP-1", "8471.30", "10", "900")
    preview = cli("declaration", "lodge", "--declaration", "DECL-Q3", "--dry-run")
    assert preview.code == 0, preview.text
    assert preview.payload is not None
    assert preview.payload["quota"] == []
    lodged = cli("declaration", "lodge", "--declaration", "DECL-Q3")
    assert lodged.code == 0, lodged.text
    assessed = cli("declaration", "assess", "--declaration", "DECL-Q3")
    assert assessed.code == 0, assessed.text
    shown = cli("declaration", "show", "--declaration", "DECL-Q3")
    assert shown.payload is not None
    line = shown.payload["rows"][0]["assessment_lines"][0]
    assert line["quota_id"] is None
