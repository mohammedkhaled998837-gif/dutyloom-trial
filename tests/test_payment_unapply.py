"""Money applied to the wrong charge, and the way back."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _pay(cli: Callable[..., CliResult], amount: str) -> str:
    recorded = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-12-10T10:00:00+00:00",
        "--no-allocate",
    )
    assert recorded.code == 0, recorded.text
    assert recorded.payload is not None
    return str(recorded.payload["payment"]["id"])


def _assessment(cli: Callable[..., CliResult]) -> str:
    row = cli("declaration", "show", "--declaration", "DECL-1").first()
    return str(row["assessments"][-1]["id"])


def _apply(cli: Callable[..., CliResult], payment_id: str, amount: str) -> CliResult:
    return cli(
        "payment",
        "apply",
        "--payment",
        payment_id,
        "--assessment",
        _assessment(cli),
        "--amount",
        amount,
    )


class TestUnapply:
    def test_money_can_come_back_off_a_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00")
        assert _apply(cli, payment_id, "100.00").code == 0
        released = cli(
            "payment",
            "unapply",
            "--payment",
            payment_id,
            "--assessment",
            _assessment(cli),
            "--amount",
            "100.00",
        )
        assert released.code == 0, released.text
        assert released.first()["left"] == "$0.00"
        assert cli("report", "aging").payload["total_outstanding"] == lodged["total"]

    def test_a_partial_release_leaves_the_rest_allocated(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00")
        assert _apply(cli, payment_id, "100.00").code == 0
        released = cli(
            "payment",
            "unapply",
            "--payment",
            payment_id,
            "--assessment",
            _assessment(cli),
            "--amount",
            "40.00",
        )
        assert released.code == 0, released.text
        assert released.first()["left"] == "$60.00"

    def test_more_than_was_allocated_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00")
        assert _apply(cli, payment_id, "50.00").code == 0
        assert (
            cli(
                "payment",
                "unapply",
                "--payment",
                payment_id,
                "--assessment",
                _assessment(cli),
                "--amount",
                "80.00",
            ).code
            == 2
        )

    def test_an_allocation_that_does_not_exist_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00")
        assert (
            cli(
                "payment",
                "unapply",
                "--payment",
                payment_id,
                "--assessment",
                _assessment(cli),
                "--amount",
                "10.00",
            ).code
            == 2
        )

    def test_a_paid_declaration_points_at_the_reversal_instead(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        assert _apply(cli, payment_id, lodged["total"]).code == 0
        assert (
            cli(
                "payment",
                "unapply",
                "--payment",
                payment_id,
                "--assessment",
                _assessment(cli),
                "--amount",
                "10.00",
            ).code
            == 2
        )

    def test_the_identities_hold_after_a_release(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00")
        assert _apply(cli, payment_id, "100.00").code == 0
        assert (
            cli(
                "payment",
                "unapply",
                "--payment",
                payment_id,
                "--assessment",
                _assessment(cli),
                "--amount",
                "100.00",
            ).code
            == 0
        )
        assert cli("data", "invariants").payload["holds"] is True
