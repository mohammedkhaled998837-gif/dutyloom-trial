"""Money leaves the tool in one shape: a currency symbol, grouped thousands, two decimals.

`$5.0` and `$5.00` are the same amount to a human and different strings to a script, and the second
is what the reports promise. Every money value in a payload is checked, wherever it is nested.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories

MONEY = re.compile(r"^\$[\d,]+\.\d{2}$")
LOOKS_LIKE_MONEY = re.compile(r"^[$€£]\d")


def _money_values(payload: Any) -> list[str]:
    found: list[str] = []
    if isinstance(payload, dict):
        for value in payload.values():
            found.extend(_money_values(value))
    elif isinstance(payload, list):
        for value in payload:
            found.extend(_money_values(value))
    elif isinstance(payload, str) and LOOKS_LIKE_MONEY.match(payload):
        found.append(payload)
    return found


def test_every_money_string_has_two_decimals(
    lodged: dict[str, str], make: Factories, cli: Callable[..., CliResult]
) -> None:
    make.bond()
    make.payment(amount="25.00", allocate=True)
    payloads = [
        cli("report", "trial-balance").payload,
        cli("report", "balance", "--declaration", lodged["declaration"]).payload,
        cli("report", "aging").payload,
        cli("report", "credit").payload,
        cli("report", "exposure").payload,
        cli("trader", "duty", "ACME").payload,
        cli("payment", "list", "--trader", "ACME").payload,
    ]
    found = [value for payload in payloads for value in _money_values(payload)]
    # A report that printed no money at all would pass the shape check while checking nothing, so
    # the guard says how much it looked at before it says the shapes are good.
    assert found, "no money values in any payload: the reports under test printed nothing to check"
    bad = [value for value in found if not MONEY.match(value)]
    assert bad == []
