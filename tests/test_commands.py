"""Command coverage for the update paths: the places a broker corrects things."""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.domain.context import Repos
from tests.conftest import CliResult


class TestTraderCommands:
    def test_list_filters_by_status_and_text(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "BETA", "--name", "Beta Trading")
        cli("trader", "hold", "BETA")
        held = cli("trader", "list", "--status", "blocked").rows()
        assert [row["code"] for row in held] == ["BETA"]
        found = cli("trader", "list", "--text", "Beta").rows()
        assert [row["code"] for row in found] == ["BETA"]

    def test_list_sorts_descending(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("trader", "add", "--code", "ALPHA", "--name", "Alpha Trading")
        rows = cli("trader", "list", "--sort", "name", "--desc").rows()
        assert [row["code"] for row in rows] == ["ALPHA", "ACME"]

    def test_update_changes_contact_details(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        updated = cli("trader", "update", "ACME", "--email", "desk@acme.example", "--credit-terms-days", "30")
        assert updated.first()["email"] == "desk@acme.example"
        assert updated.first()["credit_terms_days"] == 30

    def test_show_lists_licences_and_bonds(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-2",
            "--kind",
            "surety",
            "--limit",
            "1000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        payload = cli("trader", "show", "ACME").first()
        assert len(payload["licences"]) == 1
        assert len(payload["bonds"]) == 1

    def test_duty_lists_outstanding_assessments(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "duty", "ACME").payload
        assert payload is not None
        assert payload["outstanding_total"] == "$889.83"

    def test_unknown_trader_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("trader", "show", "NOPE").code == 2


class TestTariffCommands:
    def test_set_duty_changes_the_rate(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        updated = cli("tariff", "set-duty", "8471.30", "--ad-valorem", "15%")
        assert updated.first()["ad_valorem_rate"] == "15%"

    def test_list_filters_by_basis_and_restriction(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        specific = cli("tariff", "list", "--basis", "specific").rows()
        assert [row["code"] for row in specific] == ["2202.10"]
        restricted = cli("tariff", "list", "--restricted").rows()
        assert [row["code"] for row in restricted] == ["2202.10"]

    def test_show_includes_quotas(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "5",
            "--rate",
            "1%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        payload = cli("tariff", "show", "8471.30").first()
        assert len(payload["quotas"]) == 1

    def test_restricted_heading_needs_an_authority(self, cli: Callable[..., CliResult]) -> None:
        result = cli(
            "tariff",
            "add",
            "--code",
            "9999.99",
            "--description",
            "Thing",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "5%",
            "--restricted",
        )
        assert result.code == 2

    def test_duplicate_heading_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli(
            "tariff",
            "add",
            "--code",
            "8471.30",
            "--description",
            "Again",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "5%",
        )
        assert result.code == 2


class TestProgramAndQuotaCommands:
    def test_deactivate_hides_the_program_from_the_default_list(self, cli: Callable[..., CliResult]) -> None:
        cli(
            "program",
            "add",
            "--code",
            "P-1",
            "--name",
            "Program one",
            "--agreement",
            "A-1",
            "--reduced-rate",
            "0%",
            "--origins",
            "DE",
            "--valid-from",
            "2026-01-01",
            "--valid-to",
            "2026-12-31",
        )
        cli("program", "deactivate", "P-1")
        assert cli("program", "list").rows() == []
        assert len(cli("program", "list", "--all").rows()) == 1
        cli("program", "activate", "P-1")
        assert len(cli("program", "list").rows()) == 1

    def test_program_needs_an_origin(self, cli: Callable[..., CliResult]) -> None:
        result = cli(
            "program",
            "add",
            "--code",
            "P-1",
            "--name",
            "Program one",
            "--agreement",
            "A-1",
            "--reduced-rate",
            "0%",
            "--origins",
            ",",
            "--valid-from",
            "2026-01-01",
            "--valid-to",
            "2026-12-31",
        )
        assert result.code == 2

    def test_quota_close_stops_further_use(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        opened = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "5",
            "--rate",
            "1%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        quota_id = str(opened.first()["id"])
        closed = cli("quota", "close", quota_id)
        assert closed.first()["state"] == "closed"

    def test_quota_list_filters_by_heading(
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
            "1%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        )
        assert len(cli("quota", "list", "--heading", "8471.30").rows()) == 1
        assert cli("quota", "list", "--heading", "2202.10").rows() == []


class TestFxCommands:
    def test_show_returns_the_effective_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        rate = cli("fx", "show", "--currency", "EUR", "--at", "2026-03-01T00:00:00Z").first()
        assert rate["rate"] == "1.100000"

    def test_show_refuses_a_currency_with_no_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("fx", "show", "--currency", "GBP", "--at", "2026-03-01T00:00:00Z").code == 2

    def test_list_filters_by_currency(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("fx", "record", "--currency", "GBP", "--rate", "1.25", "--effective-from", "2026-02-01T00:00:00Z")
        assert len(cli("fx", "list", "--currency", "GBP").rows()) == 1
        assert len(cli("fx", "list").rows()) == 2

    def test_rate_must_be_positive(self, cli: Callable[..., CliResult]) -> None:
        result = cli(
            "fx", "record", "--currency", "EUR", "--rate", "0", "--effective-from", "2026-01-01T00:00:00Z"
        )
        assert result.code == 2


class TestShipmentCommands:
    def test_arrive_and_show(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        arrived = cli("shipment", "arrive", "SHP-1")
        assert arrived.first()["status"] == "arrived"
        shown = cli("shipment", "show", "SHP-1").first()
        assert shown["declarations"] == []

    def test_release_clears_the_shipment(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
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
        cli("declaration", "release", "--declaration", "DECL-1")
        assert cli("shipment", "show", "SHP-1").first()["status"] == "cleared"

    def test_list_filters_by_trader(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert len(cli("shipment", "list", "--trader", "ACME").rows()) == 1

    def test_unknown_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "NOPE").code == 2


class TestConfigAndAudit:
    def test_set_tax_rate_and_fee(self, cli: Callable[..., CliResult]) -> None:
        payload = cli("config", "set-tax-rate", "7.5%").payload
        assert payload is not None
        assert payload["tax_rate"] == "7.5%"
        fee = cli("config", "set-fee", "2.50").payload
        assert fee is not None
        assert fee["fee_per_line"] == "$2.50"

    def test_tax_is_applied_to_value_plus_duty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-tax-rate", "10%")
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
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        lodged = cli("declaration", "lodge", "--declaration", "D-1")
        assert lodged.payload is not None
        assert lodged.payload["totals"]["tax"] == "$11.88"

    def test_fee_per_line_is_charged_once_per_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-fee", "1.00")
        cli("declaration", "create", "--number", "D-1", "--shipment", "SHP-1", "--currency", "EUR")
        for _ in range(2):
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
                "100",
                "--origin",
                "DE",
            )
        lodged = cli("declaration", "lodge", "--declaration", "D-1")
        assert lodged.payload is not None
        assert lodged.payload["totals"]["fees"] == "$2.00"

    def test_audit_filters_by_actor(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert len(cli("audit", "list", "--actor", "tester").rows()) > 0
        assert cli("audit", "list", "--actor", "nobody").rows() == []

    def test_drawback_expiring_lists_nothing_early(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("drawback", "expiring").rows() == []

    def test_bond_list_filters_by_trader(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "B-1",
            "--kind",
            "cash_deposit",
            "--limit",
            "100",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        )
        assert len(cli("bond", "list", "--trader", "ACME").rows()) == 1

    def test_licence_list_filters_by_trader(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert len(cli("licence", "list", "--trader", "ACME").rows()) == 1


class TestSweep:
    def test_sweep_expires_an_old_bond(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "B-OLD",
            "--kind",
            "surety",
            "--limit",
            "100",
            "--valid-until",
            "2025-01-01T00:00:00Z",
        )
        result = cli("data", "sweep")
        assert result.code == 0
        assert result.payload is not None
        assert result.payload["changed"] >= 1
        assert cli("bond", "list").rows()[0]["state"] == "expired"

    def test_dry_run_changes_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "B-OLD",
            "--kind",
            "surety",
            "--limit",
            "100",
            "--valid-until",
            "2025-01-01T00:00:00Z",
        )
        result = cli("data", "sweep", "--dry-run")
        assert result.payload is not None
        # The plan is the run, undone: it names the bond the run would expire. The list reads
        # expired from the date either way, so the proof is that the run still has it to change.
        assert result.payload["changed"] == 1
        assert result.payload["expired_bonds"][0]["reference"] == "B-OLD"
        run = cli("data", "sweep").payload
        assert run is not None
        assert run["changed"] == 1
        assert run["expired_bonds"][0]["reference"] == "B-OLD"

    def test_sweep_is_idempotent(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "B-OLD",
            "--kind",
            "surety",
            "--limit",
            "100",
            "--valid-until",
            "2025-01-01T00:00:00Z",
        )
        cli("data", "sweep")
        second = cli("data", "sweep")
        assert second.payload is not None
        assert second.payload["changed"] == 0


class TestTraderLetter:
    """A dunning letter built from the ledger, printed and never sent."""

    def test_a_trader_who_owes_nothing_gets_no_letter(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "letter", "--trader", "ACME").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "letter", "--trader", "NOPE").code == 2

    def test_the_letter_states_the_balance_and_the_items(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letter", "--trader", "ACME").payload
        assert payload is not None
        assert payload["balance"] == lodged["total"]
        assert payload["trader"] == "ACME"
        assert payload["lines"][0]["declaration"] == "DECL-1"
        assert lodged["total"] in payload["letter"]
        assert "DECL-1" in payload["letter"]
        assert "Yours faithfully" in payload["letter"]

    def test_the_greeting_can_be_replaced(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letter", "--trader", "ACME", "--greeting", "Dear Nour,").payload
        assert payload is not None
        assert payload["letter"].startswith(payload["as_of"])
        assert "Dear Nour," in payload["letter"]

    def test_interest_appears_only_when_it_has_run_up(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        without = cli("trader", "letter", "--trader", "ACME").payload
        assert without is not None
        assert "Interest on the late balance" not in without["letter"]
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        with_rate = cli("trader", "letter", "--trader", "ACME").payload
        assert with_rate is not None
        assert with_rate["interest"] == "$0.00"

    def test_the_batch_lists_every_trader_past_the_floor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letters").payload
        assert payload is not None
        assert payload["count"] == 1
        assert payload["rows"][0]["trader"] == "ACME"
        assert "DECL-1" in payload["rows"][0]["letter"]

    def test_a_floor_above_the_balance_hides_the_letter(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letters", "--min-balance", "100000").payload
        assert payload is not None
        assert payload["count"] == 0
        assert payload["rows"] == []

    def test_the_batch_limit_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "letters", "--limit", "0").code == 2

    def test_a_disputed_item_is_named_but_not_chased(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert cli("dispute", "open", "--declaration", "DECL-1", "--reason", "value disagreed").code == 0
        payload = cli("trader", "letter", "--trader", "ACME").payload
        assert payload is not None
        assert payload["disputed"][0]["declaration"] == "DECL-1"
        assert "under discussion" in payload["letter"]
        assert payload["interest"] == "$0.00"

    def test_the_disputes_report_counts_the_interest_it_holds_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert cli("dispute", "open", "--declaration", "DECL-1", "--reason", "value disagreed").code == 0
        payload = cli("report", "disputes").payload
        assert payload is not None
        assert "frozen_interest" in payload
        assert payload["rows"][0]["frozen_interest"].startswith("$")

    def test_a_plain_overdue_letter_says_so(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letter", "--trader", "ACME").payload
        assert payload is not None
        assert payload["reason"] == "overdue"

    def test_interest_makes_the_reason_interest(
        self, pinned: object, lodged: dict[str, str], repos: Repos
    ) -> None:
        from dutyloom.rates import Rate
        from dutyloom.reports import letter
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        built = letter.build(repos, declaration.trader_id)
        assert built.reason == "interest"
        assert built.interest.cents > 0

    def test_an_open_argument_outranks_the_interest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("dispute", "open", "--declaration", "DECL-1", "--reason", "value disagreed").code == 0
        payload = cli("trader", "letter", "--trader", "ACME").payload
        assert payload is not None
        assert payload["reason"] == "disputed"

    def test_the_batch_can_be_grouped_by_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "letters", "--by-reason").payload
        assert payload is not None
        assert payload["count"] == 1
        assert payload["counts"] == {"overdue": 1}
        assert len(payload["groups"]["overdue"]) == 1

    def test_an_empty_batch_groups_into_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = cli("trader", "letters", "--by-reason").payload
        assert payload is not None
        assert payload["count"] == 0
        assert payload["groups"] == {}


class TestAuditFilters:
    """The audit trail, narrowed to the questions an auditor actually asks."""

    def test_an_action_filter_keeps_one_action(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        held = cli("audit", "list", "--entity", "declaration", "--action", "hold")
        assert held.code == 0, held.text
        assert held.rows()
        assert {row["action"] for row in held.rows()} == {"hold"}

    def test_a_waiver_action_is_on_the_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        waivers = cli("audit", "list", "--entity", "interest_waiver", "--action", "waive")
        assert waivers.code == 0, waivers.text
        assert waivers.rows()

    def test_an_until_that_precedes_the_event_hides_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        old = cli("audit", "list", "--entity", "declaration", "--until", "2020-01-01T00:00:00+00:00")
        assert old.code == 0, old.text
        assert old.rows() == []

    def test_an_unknown_action_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        none = cli("audit", "list", "--action", "no-such-action")
        assert none.code == 0, none.text
        assert none.rows() == []

    def test_a_bad_until_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("audit", "list", "--until", "not-an-instant").code == 2


class TestQueuesByKind:
    """Both queues can be folded into one row per kind of work."""

    def test_the_morning_list_folds_into_kinds(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        folded = cli("report", "actions", "--by-kind")
        assert folded.code == 0, folded.text
        payload = folded.payload
        assert payload is not None
        assert payload["count"] >= 1
        kinds = {row["kind"] for row in payload["kinds"]}
        assert "declaration_on_hold" in kinds
        assert all(row["count"] >= 1 for row in payload["kinds"])

    def test_the_kinds_are_ordered_by_how_many(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        payload = cli("report", "actions", "--by-kind").payload
        assert payload is not None
        counts = [row["count"] for row in payload["kinds"]]
        assert counts == sorted(counts, reverse=True)

    def test_the_exceptions_fold_into_kinds_with_their_references(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "check").code == 0
        payload = cli("report", "exceptions", "--by-kind").payload
        assert payload is not None
        holds = [row for row in payload["rows"] if row["kind"] == "declaration_on_hold"]
        assert holds
        assert "DECL-1" in holds[0]["references"]

    def test_a_clean_book_folds_into_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = cli("report", "exceptions", "--by-kind").payload
        assert payload is not None
        assert payload["rows"] == []
