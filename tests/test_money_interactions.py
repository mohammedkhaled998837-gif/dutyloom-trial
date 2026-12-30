"""Money features meeting each other: charges, payments, refunds and voids.

Every test here puts two or three features in one scenario and then reads the
result through several commands at once. A feature that is right on its own and
wrong in company is what this file exists to catch: a voided charge that aging
still chases, a refunded assessment still shown as owed, a statement that counts a
superseded version alongside its replacement.

Everything goes through the CLI: the store fixture holds a transaction on the same
database, so a command run inside one would wait on its own lock.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult

MONTH = datetime.now(tz=UTC).strftime("%Y-%m")


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, reference: str) -> dict[str, Any]:
    payload = _json(
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            amount,
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
            "--reference",
            reference,
        )
    )
    return dict(payload["payment"])


def _refund(cli: Callable[..., CliResult], assessment_id: str, amount: str, reference: str) -> None:
    claim = _json(
        cli(
            "payment",
            "refund-open",
            "--assessment",
            assessment_id,
            "--amount",
            amount,
            "--reason",
            "duty assessed above the rate that applied",
        )
    )
    claim_id = str(claim["claim"])
    assert cli("payment", "refund-submit", "--claim", claim_id).code == 0
    assert cli("payment", "refund-decide", "--claim", claim_id, "--approve").code == 0
    assert cli("payment", "refund-pay", "--claim", claim_id, "--reference", reference).code == 0


def _shrink_charge(cli: Callable[..., CliResult]) -> None:
    """Amend a paid declaration down, which leaves money on account."""
    assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected").code == 0
    assert cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "10").code == 0
    assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
    assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0


def _owed(cli: Callable[..., CliResult]) -> str:
    return str(_json(cli("report", "aging"))["total_outstanding"])


class TestVoiding:
    def test_a_voided_declaration_is_chased_by_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _owed(cli) != "$0.00"
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate entry").code == 0

        assert _owed(cli) == "$0.00"
        assert _json(cli("report", "forecast"))["undated"] == "$0.00"
        assert _json(cli("report", "month-close", "--month", MONTH))["outstanding"]["total"] == "$0.00"
        listed = _json(cli("report", "actions"))["rows"]
        assert not any(row["reference"] == "DECL-1" for row in listed)

    def test_a_paid_declaration_cannot_be_voided_away(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "BANK-1")
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "changed my mind").code != 0
        assert _owed(cli) != "$0.00"


class TestRefunds:
    def test_an_overpayment_is_refunded_without_touching_what_is_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"], "BANK-OVER")
        assert _owed(cli) == "$0.00"
        _shrink_charge(cli)

        _refund(cli, lodged["assessment_id"], "5.00", "REF-1")

        assert _owed(cli) == "$0.00"
        cash_report = _json(cli("report", "cash", "--month", MONTH))
        assert cash_report["refunded"]["total"] == "$5.00"
        assert cash_report["received"]["total"] == f"${lodged['total'].lstrip('$')}"

    def test_a_refund_cannot_exceed_the_overpayment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"], "BANK-OVER")
        _shrink_charge(cli)
        opened = cli(
            "payment",
            "refund-open",
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "900.00",
            "--reason",
            "more than came in",
        )
        assert opened.code != 0

    def test_the_statement_shows_the_refund_leaving(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"], "BANK-OVER")
        _shrink_charge(cli)
        _refund(cli, lodged["assessment_id"], "5.00", "REF-3")
        rows = _json(cli("report", "statement", "--trader", "ACME"))["rows"]
        refunds = [row for row in rows if row["kind"] == "refund"]
        assert len(refunds) == 1
        assert refunds[0]["amount"] == "-$5.00"


class TestReportsAgree:
    def test_a_payment_leaves_one_number_across_three_reports(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "40.00", "BANK-9")

        owed = _owed(cli)
        assert _json(cli("report", "month-close", "--month", MONTH))["outstanding"]["total"] == owed
        assert _json(cli("report", "cash", "--month", MONTH))["outstanding"]["total"] == owed

    def test_a_reversed_payment_puts_the_charge_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = _owed(cli)
        payment = _pay(cli, "30.00", "BANK-REV")
        assert _owed(cli) != before

        reversed_result = cli(
            "payment", "reverse", "--payment", str(payment["id"]), "--reason", "cheque returned"
        )
        assert reversed_result.code == 0, reversed_result.text
        assert _owed(cli) == before

    def test_a_superseded_charge_is_not_counted_twice_on_a_statement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        def charges() -> int:
            rows = _json(cli("report", "statement", "--trader", "ACME"))["rows"]
            return len([row for row in rows if row["kind"] == "charge"])

        before = charges()
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0
        assert charges() == before


class TestDrawbackAfterRefunds:
    def test_a_refunded_assessment_does_not_pay_drawback_twice(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"], "BANK-DB")
        _shrink_charge(cli)
        _refund(cli, lodged["assessment_id"], "5.00", "REF-DB")
        cli("config", "set-drawback", "--rate", "100%", "--window-days", "90")

        opened = cli(
            "drawback", "open", "--assessment", lodged["assessment_id"], "--export-reference", "EXP-DB"
        )
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        claim = opened.payload["rows"][0]
        # The duty carried is the charge less what the refund gave back.
        assert claim["duty_paid"] == "$884.83"
        assert claim["claim_amount"] == "$884.83"
