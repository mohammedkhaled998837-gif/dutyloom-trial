"""Money already recorded can be put on the charge the desk names.

Recording a payment applies it to the oldest duty. When a client asks for a particular declaration
to be settled first, the desk needs the door that says which charge, and it has to refuse the two
mistakes: another trader's money, and more than the charge owes.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _held(cli: Callable[..., CliResult], amount: str = "100.00") -> str:
    """Money recorded and left unapplied, so there is something to place."""
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
        "--no-allocate",
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestApply:
    def test_it_puts_the_money_on_the_named_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _held(cli)
        applied = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "1.00",
        )
        assert applied.code == 0, applied.text
        shown = cli("payment", "show", "--payment", payment).payload["rows"][0]
        assert _cents(shown["unallocated"]) == 9_900
        assert cli("report", "aging").payload["total_outstanding"] is not None

    def test_it_settles_the_charge_when_the_money_covers_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _held(cli, lodged["total"])
        assert (
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--assessment",
                lodged["assessment_id"],
                "--amount",
                lodged["total"],
            ).code
            == 0
        )
        state = cli("declaration", "show", "--declaration", lodged["declaration"]).payload["rows"][0]
        assert state["state"] == "paid"

    def test_more_than_the_charge_owes_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _held(cli, "100.00")
        assert (
            cli(
                "payment",
                "apply",
                "--payment",
                payment,
                "--assessment",
                lodged["assessment_id"],
                "--amount",
                "1000.00",
            ).code
            == 2
        )

    def test_a_planned_apply_leaves_the_money_where_it_was(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _held(cli)
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "1.00",
            "--dry-run",
        )
        assert planned.code == 0
        shown = cli("payment", "show", "--payment", payment).payload["rows"][0]
        assert _cents(shown["unallocated"]) == 10_000
        assert cli("report", "aging").payload["total_outstanding"] is not None
