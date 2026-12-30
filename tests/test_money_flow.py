"""Payments, bonds, drawback and the reports that read them."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def pay(cli: Callable[..., CliResult], amount: str, *, allocate: bool = True) -> CliResult:
    """Record a payment, optionally leaving it unallocated for a later apply."""
    args = [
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
    ]
    if not allocate:
        args.append("--no-allocate")
    return cli(*args)


class TestPayments:
    def test_a_full_payment_settles_the_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = pay(cli, "889.83")
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["settled_declarations"] == ["DECL-1"]
        assert result.payload["unallocated"] == "$0.00"

    def test_a_partial_payment_reports_the_remainder(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = pay(cli, "500")
        assert result.payload is not None
        assert result.payload["unallocated"] == "$0.00"
        aging = cli("report", "aging")
        assert aging.payload is not None
        assert aging.payload["total_outstanding"] == "$389.83"

    def test_overpayment_leaves_a_credit(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = pay(cli, "1000")
        assert result.payload is not None
        assert result.payload["unallocated"] == "$110.17"
        assert result.payload["partial"] is True

    def test_payment_refuses_a_zero_amount(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert pay(cli, "0").code == 2

    def test_release_after_full_payment(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        pay(cli, "889.83")
        released = cli("declaration", "release", "--declaration", "DECL-1")
        assert released.code == 0
        assert released.first()["state"] == "released"

    def test_allocations_walk_oldest_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        for number in ("D-1", "D-2"):
            cli(
                "declaration",
                "create",
                "--number",
                number,
                "--shipment",
                "SHP-1",
                "--currency",
                "EUR",
            )
            cli(
                "declaration",
                "add-line",
                "--declaration",
                number,
                "--heading",
                "8471.30",
                "--description",
                "Laptops",
                "--quantity",
                "1",
                "--unit-price",
                "100",
                "--origin",
                "DE",
            )
            cli("declaration", "lodge", "--declaration", number)
            cli("declaration", "assess", "--declaration", number)
        # Each declaration owes $8.80 of duty, so a $10 payment settles the older
        # one first and only part of the second.
        result = pay(cli, "10")
        assert result.payload is not None
        allocations = result.payload["allocations"]
        assert len(allocations) == 2
        assert allocations[0]["declaration"] == "D-1"

    def test_apply_to_a_specific_assessment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = pay(cli, "500", allocate=False)
        assert payment.code == 0
        payment_id = str(payment.payload["payment"]["id"])
        applied = cli(
            "payment",
            "apply",
            "--payment",
            payment_id,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "500",
        )
        assert applied.code == 0

    def test_apply_refuses_more_than_the_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = pay(cli, "20000", allocate=False)
        payment_id = str(payment.payload["payment"]["id"])
        result = cli(
            "payment",
            "apply",
            "--payment",
            payment_id,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "20000",
        )
        assert result.code == 2

    def test_payment_list_shows_the_unallocated_part(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        pay(cli, "1000")
        rows = cli("payment", "list", "--trader", "ACME").rows()
        assert rows[0]["unallocated"] == "$110.17"


class TestBonds:
    def test_bond_defers_duty_within_the_limit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        result = cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "500")
        assert result.code == 0
        assert result.first()["used"] == "$500.00"

    def test_bond_refuses_more_than_its_limit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "500",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        result = cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "1000")
        assert result.code == 2

    def test_expired_bond_defers_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2025-01-01T00:00:00Z",
        )
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "100").code == 2
        )

    def test_settling_releases_room(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        # Only $889.83 is duty. Draw that amount and settle all of it.
        draw = cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "889.83")
        assert draw.code == 0
        assert draw.payload["deferred"] == "$889.83"
        result = cli("bond", "settle", "--bond", "BOND-1", "--amount", "889.83")
        assert result.first()["used"] == "$0.00"

    def test_transit_movement_round_trip(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        opened = cli(
            "bond",
            "transit-open",
            "--declaration",
            "DECL-1",
            "--bond",
            "BOND-1",
            "--destination",
            "NLRTM",
            "--days",
            "10",
        )
        assert opened.code == 0
        assert len(cli("bond", "transit-list").rows()) == 1
        transit_id = str(opened.first()["id"])
        closed = cli("bond", "transit-close", "--transit", transit_id)
        assert closed.first()["state"] == "closed"
        assert cli("bond", "transit-list").rows() == []


class TestDrawback:
    def _paid(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        pay(cli, "889.83")

    def test_claim_needs_a_paid_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("drawback", "open", "--assessment", lodged["assessment_id"])
        assert result.code == 2

    def test_claim_after_payment(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        self._paid(cli, lodged)
        cli("config", "set-drawback", "--rate", "99%", "--window-days", "90")
        result = cli(
            "drawback",
            "open",
            "--assessment",
            lodged["assessment_id"],
            "--export-reference",
            "EXP-1",
        )
        assert result.code == 0
        assert result.first()["state"] == "draft"
        assert result.first()["claim_amount"] == "$880.93"

    def test_a_second_claim_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        self._paid(cli, lodged)
        cli("config", "set-drawback", "--rate", "99%", "--window-days", "90")
        cli("drawback", "open", "--assessment", lodged["assessment_id"])
        second = cli("drawback", "open", "--assessment", lodged["assessment_id"])
        assert second.code == 2

    def test_claim_lifecycle(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        self._paid(cli, lodged)
        cli("config", "set-drawback", "--rate", "50%", "--window-days", "90")
        claim = cli("drawback", "open", "--assessment", lodged["assessment_id"]).first()
        claim_id = str(claim["id"])
        assert cli("drawback", "submit", "--claim", claim_id).first()["state"] == "submitted"
        assert cli("drawback", "approve", "--claim", claim_id).first()["state"] == "approved"
        assert cli("drawback", "pay", "--claim", claim_id).first()["state"] == "paid"

    def test_illegal_claim_transition(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        self._paid(cli, lodged)
        cli("config", "set-drawback", "--rate", "50%", "--window-days", "90")
        claim = cli("drawback", "open", "--assessment", lodged["assessment_id"]).first()
        assert cli("drawback", "pay", "--claim", str(claim["id"])).code == 2

    def test_rejected_claim_is_terminal(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        self._paid(cli, lodged)
        cli("config", "set-drawback", "--rate", "50%", "--window-days", "90")
        claim = cli("drawback", "open", "--assessment", lodged["assessment_id"]).first()
        claim_id = str(claim["id"])
        cli("drawback", "reject", "--claim", claim_id)
        assert cli("drawback", "approve", "--claim", claim_id).code == 2


class TestReports:
    def test_revenue_groups_by_month(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        rows = cli("report", "revenue").rows()
        assert len(rows) == 1
        assert rows[0]["duty"] == "$889.83"

    def test_duty_by_heading(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = cli("report", "duty-by-heading").payload
        assert payload is not None
        assert payload["duty_total"] == "$889.83"
        headings = {row["heading"] for row in payload["rows"]}
        assert headings == {"8471.30", "2202.10"}

    def test_quota_utilization_reports_percentage(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "10",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        rows = cli("report", "quota-utilization").rows()
        assert rows[0]["percent_used"] == "0.00"

    def test_aging_buckets(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = cli("report", "aging").payload
        assert payload is not None
        assert payload["buckets"][0]["bucket"] == "0-30"
        assert payload["buckets"][0]["count"] == 1

    def test_exceptions_finds_nothing_on_a_clean_day(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("report", "exceptions").payload
        assert payload is not None
        assert payload["counts"] == {}

    def test_exceptions_flags_an_expired_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-OLD",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2025-01-01T00:00:00Z",
        )
        payload = cli("report", "exceptions").payload
        assert payload is not None
        assert payload["counts"].get("bond_expired") == 1


class TestStatement:
    def test_statement_shows_charge_then_receipt(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        pay(cli, "500")
        payload = cli("report", "statement", "--trader", "ACME").payload
        assert payload is not None
        kinds = {row["kind"] for row in payload["rows"]}
        assert kinds == {"charge", "receipt"}
        assert payload["closing_balance"] == "$389.83"

    def test_a_settled_account_closes_at_zero(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        pay(cli, "889.83")
        payload = cli("report", "statement", "--trader", "ACME").payload
        assert payload is not None
        assert payload["closing_balance"] == "$0.00"

    def test_unknown_trader_is_refused(self, cli: Callable[..., CliResult]) -> None:
        assert cli("report", "statement", "--trader", "NOPE").code == 2


class TestDutyByRule:
    def test_splits_duty_by_the_rule_that_produced_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("report", "duty-by-rule").payload
        assert payload is not None
        rules = {row["rule"]: row["duty"] for row in payload["rows"]}
        assert rules["ad_valorem"] == "$802.33"
        assert rules["specific"] == "$87.50"
        assert payload["duty_total"] == "$889.83"

    def test_quota_lines_are_counted_under_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "5",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        cli("declaration", "create", "--number", "D-1", "--shipment", "SHP-1", "--currency", "EUR")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "2",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        cli("declaration", "lodge", "--declaration", "D-1")
        payload = cli("report", "duty-by-rule").payload
        assert payload is not None
        assert [row["rule"] for row in payload["rows"]] == ["quota"]
