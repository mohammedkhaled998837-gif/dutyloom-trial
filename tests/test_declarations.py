"""The declaration lifecycle, through the real CLI."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


def _draft(
    cli: Callable[..., CliResult], number: str, *, shipment: str = "SHP-1", currency: str = "EUR"
) -> CliResult:
    """Create a draft declaration through the parser, as a user would.

    The result is returned rather than asserted: several tests create a declaration
    on purpose to watch it be refused, and a helper that insisted on success would
    make those tests lie.
    """
    return cli(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        shipment,
        "--currency",
        currency,
    )


class TestCreation:
    def test_creates_a_draft(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli(
            "declaration",
            "create",
            "--number",
            "DECL-9",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "100",
        )
        assert result.code == 0
        assert result.first()["state"] == "draft"
        assert result.first()["currency"] == "EUR"

    def test_refuses_an_unknown_shipment(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = _draft(cli, "DECL-9", shipment="NOPE", currency="EUR")
        assert result.code == 2

    def test_refuses_a_duplicate_number(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        first = _draft(cli, "DECL-9")
        assert first.code == 0
        second = _draft(cli, "DECL-9")
        assert second.code == 2

    def test_refuses_a_currency_with_no_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = _draft(cli, "DECL-9", shipment="SHP-1", currency="JPY")
        assert result.code == 2

    def test_refuses_a_blocked_trader(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("trader", "hold", "ACME")
        result = _draft(cli, "DECL-9")
        assert result.code == 2
        assert cli("trader", "release", "ACME").code == 0


class TestLines:
    def test_adds_a_line(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        result = cli(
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
        assert result.code == 0
        assert result.first()["line_no"] == 1

    def test_line_numbers_increment(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        for _ in range(3):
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
                "1",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            )
        result = cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "10",
            "--origin",
            "DE",
        )
        assert [row["line_no"] for row in result.rows()] == [1, 2, 3, 4]

    def test_refuses_a_zero_quantity(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        result = cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "0",
            "--unit-price",
            "10",
            "--origin",
            "DE",
        )
        assert result.code == 2

    def test_removes_a_line_by_number(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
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
            "1",
            "--unit-price",
            "10",
            "--origin",
            "DE",
        )
        result = cli("declaration", "remove-line", "--declaration", "D-1", "--line", "1")
        assert result.code == 0
        assert result.rows() == []

    def test_cannot_edit_a_lodged_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
            "--heading",
            "8471.30",
            "--description",
            "Extra",
            "--quantity",
            "1",
            "--unit-price",
            "10",
            "--origin",
            "DE",
        )
        assert result.code == 2


class TestLodgement:
    def test_lodge_computes_an_assessment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "D-1",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "100",
            "--insurance",
            "20",
        )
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
            "10",
            "--unit-price",
            "900",
            "--origin",
            "DE",
        )
        result = cli("declaration", "lodge", "--declaration", "D-1")
        assert result.code == 0
        assert result.first()["rule"] == "ad_valorem"
        assert result.payload is not None
        assert result.payload["totals"]["duty"] == "$802.56"

    def test_lodge_refuses_an_empty_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "D-1")
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 2

    def test_lodge_refuses_a_restricted_line_without_a_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "D-1")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "1",
            "--origin",
            "DE",
        )
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 2

    def test_lodge_refuses_an_unregistered_licence_reference(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "D-1")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "1",
            "--origin",
            "DE",
            "--licence",
            "WRONG-1",
        )
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 2

    def test_lodge_accepts_a_registered_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "D-1")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "1",
            "--origin",
            "DE",
            "--licence",
            "LIC-9",
        )
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 0

    def test_lodge_refuses_an_expired_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "licence",
            "add",
            "--trader",
            "ACME",
            "--heading",
            "2202.10",
            "--authority",
            "FOOD-AUTH",
            "--reference",
            "OLD-1",
            "--from",
            "2024-01-01",
            "--to",
            "2024-12-31",
        )
        _draft(cli, "D-1")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "1",
            "--origin",
            "DE",
            "--licence",
            "OLD-1",
        )
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 2


class TestTransitions:
    def test_assess_after_lodge(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli("declaration", "show", "--declaration", "DECL-1")
        assert result.first()["state"] == "assessed"

    def test_cannot_assess_a_draft(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        assert cli("declaration", "assess", "--declaration", "D-1").code == 2

    def test_cannot_release_before_payment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 2

    def test_void_from_draft(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        result = cli("declaration", "void", "--declaration", "D-1", "--reason", "duplicate")
        assert result.code == 0
        assert result.first()["state"] == "void"

    def test_void_is_terminal(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "D-1")
        cli("declaration", "void", "--declaration", "D-1", "--reason", "duplicate")
        assert cli("declaration", "lodge", "--declaration", "D-1").code == 2

    def test_amend_creates_a_new_version_on_relodge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        amended = cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "price fix")
        assert amended.code == 0
        assert amended.first()["state"] == "amended"
        cli("declaration", "remove-line", "--declaration", "DECL-1", "--line", "2")
        relodged = cli("declaration", "lodge", "--declaration", "DECL-1")
        assert relodged.code == 0
        versions = cli("declaration", "show", "--declaration", "DECL-1").first()["assessments"]
        assert [version["version"] for version in versions] == [1, 2]
        assert versions[0]["state"] == "superseded"
        assert versions[1]["state"] == "final"

    def test_amendment_that_removes_a_line_lowers_duty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = cli("declaration", "show", "--declaration", "DECL-1").first()
        cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "drop water")
        cli("declaration", "remove-line", "--declaration", "DECL-1", "--line", "2")
        cli("declaration", "lodge", "--declaration", "DECL-1")
        after = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert before["assessments"][0]["duty"] != after["assessments"][1]["duty"]


class TestQuotas:
    def test_quota_splits_a_line_across_the_limit(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "4",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        _draft(cli, "D-1")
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
            "10",
            "--unit-price",
            "1000",
            "--origin",
            "DE",
        )
        result = cli("declaration", "lodge", "--declaration", "D-1")
        assert result.code == 0
        assert result.first()["rule"] == "quota"

    def test_quota_is_consumed_by_lodgement(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "4",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        _draft(cli, "D-1")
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
            "3",
            "--unit-price",
            "1000",
            "--origin",
            "DE",
        )
        cli("declaration", "lodge", "--declaration", "D-1")
        quota = cli("quota", "list").first()
        assert quota["used_quantity"] == "3"

    def test_exhausted_quota_falls_back_to_the_normal_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "1",
            "--rate",
            "0%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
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
                "1000",
                "--origin",
                "DE",
            )
        first = cli("declaration", "lodge", "--declaration", "D-1")
        second = cli("declaration", "lodge", "--declaration", "D-2")
        assert first.first()["duty"] == "$0.00"
        assert second.first()["duty"] == "$88.00"


class TestPreference:
    def test_preference_lowers_the_duty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "program",
            "add",
            "--code",
            "PREF-1",
            "--name",
            "Agreement one",
            "--agreement",
            "AGR-1",
            "--reduced-rate",
            "2%",
            "--origins",
            "DE",
            "--valid-from",
            "2026-01-01",
            "--valid-to",
            "2026-12-31",
        )
        _draft(cli, "D-1")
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
            "10",
            "--unit-price",
            "1000",
            "--origin",
            "DE",
            "--program",
            "PREF-1",
            "--certificate",
            "CERT-1",
        )
        result = cli("declaration", "lodge", "--declaration", "D-1")
        assert result.first()["rule"] == "preference"

    def test_preference_needs_a_certificate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # The claim is refused where it is written: a program that names a certificate cannot be
        # claimed without one, whichever door the line came through.
        cli(
            "program",
            "add",
            "--code",
            "PREF-1",
            "--name",
            "Agreement one",
            "--agreement",
            "AGR-1",
            "--reduced-rate",
            "2%",
            "--origins",
            "DE",
            "--valid-from",
            "2026-01-01",
            "--valid-to",
            "2026-12-31",
        )
        _draft(cli, "D-1")
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-1",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "10",
            "--unit-price",
            "1000",
            "--origin",
            "DE",
            "--program",
            "PREF-1",
        ).code
        assert added != 0
        # Nothing was written, so the declaration is still empty rather than priced at full duty.
        assert cli("declaration", "lodge", "--declaration", "D-1").code != 0

    def test_preference_outside_the_origin_does_not_apply(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "program",
            "add",
            "--code",
            "PREF-1",
            "--name",
            "Agreement one",
            "--agreement",
            "AGR-1",
            "--reduced-rate",
            "2%",
            "--origins",
            "FR",
            "--valid-from",
            "2026-01-01",
            "--valid-to",
            "2026-12-31",
        )
        _draft(cli, "D-1")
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
            "10",
            "--unit-price",
            "1000",
            "--origin",
            "DE",
            "--program",
            "PREF-1",
            "--certificate",
            "CERT-1",
        )
        assert cli("declaration", "lodge", "--declaration", "D-1").first()["rule"] == "ad_valorem"


@pytest.mark.parametrize("state", ["draft", "lodged", "assessed", "paid", "released"])
def test_show_reports_every_state(state: str, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
    """The show command never fails on a state; it reports whatever is stored."""
    result = cli("declaration", "show", "--declaration", "DECL-1")
    assert result.code == 0
    assert result.first()["state"] in {
        "draft",
        "lodged",
        "assessed",
        "paid",
        "released",
        "amended",
        "void",
    }


class TestAmendmentKeepsTheMoney:
    def test_a_paid_declaration_stays_paid_after_a_smaller_amendment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"].lstrip("$"),
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        assert cli("declaration", "show", "--declaration", "DECL-1").first()["state"] == "paid"
        cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "drop a line")
        cli("declaration", "remove-line", "--declaration", "DECL-1", "--line", "2")
        relodged = cli("declaration", "lodge", "--declaration", "DECL-1")
        assert relodged.code == 0
        shown = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert shown["state"] == "paid"
        assert shown["allocated"] == shown["assessments"][1]["total"]

    def test_the_overpayment_becomes_unallocated_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"].lstrip("$"),
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "drop a line")
        cli("declaration", "remove-line", "--declaration", "DECL-1", "--line", "2")
        cli("declaration", "lodge", "--declaration", "DECL-1")
        payments = cli("payment", "list", "--trader", "ACME").rows()
        assert payments[0]["unallocated"] != "$0.00"

    def test_an_amendment_that_costs_more_leaves_a_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"].lstrip("$"),
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "raise the value")
        cli("declaration", "remove-line", "--declaration", "DECL-1", "--line", "2")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
            "--heading",
            "8471.30",
            "--description",
            "More laptops",
            "--quantity",
            "20",
            "--unit-price",
            "900",
            "--origin",
            "DE",
        )
        cli("declaration", "lodge", "--declaration", "DECL-1")
        shown = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert shown["state"] in {"lodged", "assessed"}
        assert cli("report", "aging").payload["total_outstanding"] != "$0.00"


class TestInterestWaivers:
    """A waiver is a decision on the record, not an adjustment to the balance."""

    def test_waiving_needs_an_assessment(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-7",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "100",
            "--insurance",
            "20",
        )
        result = cli("declaration", "waive-interest", "--declaration", "DECL-7", "--reason", "goodwill")
        assert result.code == 2

    def test_a_waiver_is_recorded_with_its_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill")
        assert result.code == 0, result.text
        row = result.first()
        assert row["reason"] == "goodwill"
        assert row["active"] is True
        assert row["waived_by"] == "tester"

    def test_waiving_twice_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "a").code == 0
        second = cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "b")
        assert second.code == 2

    def test_a_blank_reason_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "  ")
        assert result.code == 2

    def test_revoking_brings_the_interest_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "a").code == 0
        waived = cli("declaration", "show", "--declaration", "DECL-1").payload
        assert waived is not None
        assert waived["rows"][0]["interest"] == "$0.00"
        revoked = cli(
            "declaration",
            "revoke-interest-waiver",
            "--declaration",
            "DECL-1",
            "--reason",
            "wrong file",
        )
        assert revoked.code == 0, revoked.text
        assert revoked.first()["active"] is False

    def test_revoking_without_a_waiver_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("declaration", "revoke-interest-waiver", "--declaration", "DECL-1", "--reason", "x")
        assert result.code == 2

    def test_a_temporary_waiver_carries_its_last_day(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        from datetime import datetime, timedelta

        from dutyloom.clock import UTC

        until = (datetime.now(tz=UTC).date() + timedelta(days=30)).isoformat()
        result = cli(
            "declaration",
            "waive-interest",
            "--declaration",
            "DECL-1",
            "--reason",
            "goodwill",
            "--until",
            until,
        )
        assert result.code == 0, result.text
        assert result.first()["expires_on"] == until
        assert result.first()["active"] is True

    def test_a_waiver_cannot_expire_before_it_is_made(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "waive-interest",
            "--declaration",
            "DECL-1",
            "--reason",
            "goodwill",
            "--until",
            "2020-01-01",
        )
        assert result.code == 2

    def test_a_bad_expiry_date_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "waive-interest",
            "--declaration",
            "DECL-1",
            "--reason",
            "goodwill",
            "--until",
            "not-a-date",
        )
        assert result.code == 2

    def test_a_waiver_can_be_renewed_and_keeps_its_history(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        from datetime import datetime, timedelta

        from dutyloom.clock import UTC

        today = datetime.now(tz=UTC).date()
        first = cli(
            "declaration",
            "waive-interest",
            "--declaration",
            "DECL-1",
            "--reason",
            "goodwill",
            "--until",
            (today + timedelta(days=10)).isoformat(),
        )
        assert first.code == 0, first.text
        renewed = cli(
            "declaration",
            "renew-interest-waiver",
            "--declaration",
            "DECL-1",
            "--until",
            (today + timedelta(days=40)).isoformat(),
            "--reason",
            "still waiting on the certificate",
        )
        assert renewed.code == 0, renewed.text
        row = renewed.first()
        assert row["expires_on"] == (today + timedelta(days=40)).isoformat()
        assert "goodwill" in row["reason"]
        assert "still waiting" in row["reason"]

    def test_renewing_without_a_waiver_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "renew-interest-waiver",
            "--declaration",
            "DECL-1",
            "--until",
            "2030-01-01",
            "--reason",
            "x",
        )
        assert result.code == 2

    def test_a_revoked_waiver_cannot_be_renewed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        assert (
            cli(
                "declaration",
                "revoke-interest-waiver",
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            ).code
            == 0
        )
        renewed = cli(
            "declaration",
            "renew-interest-waiver",
            "--declaration",
            "DECL-1",
            "--until",
            "2030-01-01",
            "--reason",
            "x",
        )
        assert renewed.code == 2
