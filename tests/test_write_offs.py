"""Abandoning a balance nobody will pay, and the ledger that has to agree."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _write_off(cli: Callable[..., CliResult], amount: str, reason: str = "customer gone") -> CliResult:
    return cli(
        "declaration",
        "write-off",
        "--declaration",
        "DECL-1",
        "--amount",
        amount,
        "--reason",
        reason,
    )


def _aging(cli: Callable[..., CliResult]) -> dict[str, Any]:
    return _json(cli("report", "aging"))


class TestWriteOffRecord:
    def test_a_write_off_lands_on_the_record(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(_write_off(cli, "100.00"))
        row = payload["rows"][0]
        assert row["amount"] == "$100.00"
        assert row["reason"] == "customer gone"
        assert row["written_at"]

    def test_a_write_off_needs_a_reason(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert _write_off(cli, "10.00", reason="   ").code == 2

    def test_a_write_off_of_nothing_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _write_off(cli, "0").code == 2

    def test_a_write_off_bigger_than_the_balance_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _write_off(cli, "99999.00").code == 2

    def test_a_voided_declaration_has_nothing_to_write_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "raised twice").code == 0
        assert _write_off(cli, "10.00").code == 2

    def test_aging_shows_what_was_written_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        row = _json(cli("report", "aging"))["rows"][0]
        assert row["written_off"] == "$100.00"
        assert row["balance"] != row["total"]


class TestWriteOffMovesTheLedger:
    def test_aging_stops_chasing_what_was_abandoned(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = _aging(cli)["total_outstanding"]
        _write_off(cli, "100.00")
        after = _aging(cli)["total_outstanding"]
        assert before == lodged["total"]
        assert after != before

    def test_a_write_off_clears_the_whole_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, lodged["total"])
        assert _aging(cli)["total_outstanding"] == "$0.00"

    def test_forecast_drops_the_written_off_amount(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = _json(cli("report", "forecast"))
        _write_off(cli, lodged["total"])
        after = _json(cli("report", "forecast"))
        assert before != after

    def test_the_statement_shows_the_write_off_as_its_own_kind(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "50.00")
        rows = _json(cli("report", "statement", "--trader", "ACME"))["rows"]
        kinds = [row["kind"] for row in rows]
        assert "write_off" in kinds
        assert "receipt" not in kinds

    def test_the_invariants_hold_after_a_write_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "50.00")
        report = _json(cli("data", "invariants"))
        assert report["holds"] is True, report
        assert "write_off_within_the_balance" in report["checks"]


class TestWriteOffStore:
    # `lodged` builds its rows through the CLI first; `repos` then opens the one
    # write transaction the store tests share. The other order blocks on the lock.

    def test_a_write_off_cannot_exceed_the_balance_at_the_service(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        from dutyloom.domain.write_offs import WriteOffService
        from dutyloom.money import Money

        service = WriteOffService(repos)
        with pytest.raises(DutyloomError):
            service.write_off(lodged["assessment_id"], amount=Money.parse("99999.00"), reason="gone")

    def test_a_write_off_is_kept_per_assessment(self, lodged: dict[str, str], repos: Repos) -> None:
        from dutyloom.domain.write_offs import WriteOffService
        from dutyloom.money import Money

        service = WriteOffService(repos)
        written = service.write_off(
            lodged["assessment_id"], amount=Money.parse("25.00"), reason="instalment abandoned"
        )
        stored = repos.write_offs.for_assessment(lodged["assessment_id"])
        assert [row.id for row in stored] == [written.id]
        assert repos.write_offs.total_for(lodged["assessment_id"]) == 2500


class TestRecovery:
    def test_money_after_a_write_off_is_a_recovery_not_a_second_deduction(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        recovered = cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
            "--reference",
            "BANK-RECOVER",
        )
        assert recovered.code == 0, recovered.text
        row = _json(cli("report", "aging"))["rows"][0]
        assert row["written_off"] == "$0.00"
        assert row["recovered"] == "$100.00"
        assert row["paid"] == "$100.00"

    def test_a_recovery_larger_than_what_was_abandoned_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        result = cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "150.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
        )
        assert result.code == 2

    def test_a_recovery_on_a_balance_never_written_off_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
        )
        assert result.code == 2

    def test_a_recovered_debt_leaves_the_invariants_holding(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
            "--reference",
            "BANK-RECOVER",
        )
        report = _json(cli("data", "invariants"))
        assert report["holds"] is True, report


class TestOnTheDeclaration:
    def test_a_declaration_shows_what_was_abandoned_on_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert row["written_off"] == "$100.00"
        assert row["recovered"] == "$0.00"
        assert row["write_offs"][0]["reason"] == "customer gone"

    def test_a_declaration_shows_what_came_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "40.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
        )
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assert row["written_off"] == "$60.00"
        assert row["recovered"] == "$40.00"

    def test_a_held_declaration_cannot_be_written_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        assert _write_off(cli, "10.00").code == 2

    def test_a_cleared_declaration_can_be_written_off_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection")
        assert cli("declaration", "clear", "--declaration", "DECL-1").code == 0
        assert _write_off(cli, "10.00").code == 0

    def test_a_fully_recovered_write_off_cannot_be_recovered_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
        )
        again = cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-29T10:00:00+00:00",
        )
        assert again.code == 2


class TestDryRun:
    def test_a_preview_says_what_would_be_abandoned_and_writes_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
            "--dry-run",
        )
        assert result.code == 0, result.text
        row = result.first()
        assert row["amount"] == "$100.00"
        assert row["written"] is False
        assert row["fits"] is True
        assert cli("report", "aging").payload["rows"][0]["written_off"] == "$0.00"

    def test_a_preview_of_an_amount_that_does_not_fit_says_so(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "99999.00",
            "--reason",
            "customer gone",
            "--dry-run",
        )
        assert result.code == 0
        assert result.first()["fits"] is False


class TestRestore:
    def test_a_write_off_can_be_undone_and_the_debt_owed_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        result = cli("declaration", "restore", "--declaration", "DECL-1", "--reason", "raised twice")
        assert result.code == 0, result.text
        assert result.first()["restored_at"] is not None
        row = _json(cli("report", "aging"))["rows"][0]
        assert row["written_off"] == "$0.00"
        assert row["balance"] == lodged["total"]

    def test_undoing_needs_a_reason(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _write_off(cli, "100.00")
        assert cli("declaration", "restore", "--declaration", "DECL-1", "--reason", " ").code == 2

    def test_nothing_written_off_cannot_be_restored(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "restore", "--declaration", "DECL-1", "--reason", "wrong").code == 2

    def test_a_recovered_write_off_cannot_be_undone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert (
            cli(
                "declaration",
                "recover",
                "--declaration",
                "DECL-1",
                "--amount",
                "40.00",
                "--method",
                "transfer",
                "--received-at",
                "2026-12-28T10:00:00+00:00",
            ).code
            == 0
        )
        assert cli("declaration", "restore", "--declaration", "DECL-1", "--reason", "wrong").code == 2

    def test_a_restored_write_off_leaves_the_statement_and_the_invariants_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        assert cli("declaration", "restore", "--declaration", "DECL-1", "--reason", "raised twice").code == 0
        # Each decision stays on its own day, so a closed month never changes; together they are nothing.
        statement = _json(cli("report", "statement", "--trader", "ACME"))
        amounts = {row["kind"]: row["amount"] for row in statement["rows"]}
        assert (amounts["write_off"], amounts["restore"]) == ("-$100.00", "$100.00")
        assert statement["closing_balance"] == amounts["charge"]
        assert _json(cli("data", "invariants"))["holds"] is True


class TestApprovalLimit:
    def _set_limit(self, cli: Callable[..., CliResult], amount: str) -> None:
        assert cli("config", "set-write-off-limit", amount).code == 0

    def test_below_the_limit_needs_no_approval(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._set_limit(cli, "500.00")
        result = _write_off(cli, "100.00")
        assert result.code == 0
        assert result.first()["approved_by"] is None

    def test_above_the_limit_is_refused_without_a_second_actor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._set_limit(cli, "50.00")
        assert _write_off(cli, "100.00").code == 2

    def test_above_the_limit_passes_with_a_second_actor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._set_limit(cli, "50.00")
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
            "--approved-by",
            "controller",
        )
        assert result.code == 0, result.text
        assert result.first()["approved_by"] == "controller"

    def test_the_actor_cannot_approve_their_own_write_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._set_limit(cli, "50.00")
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
            "--approved-by",
            "tester",
        )
        assert result.code == 2

    def test_the_limit_is_visible_in_the_settings(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._set_limit(cli, "250.00")
        assert _json(cli("config", "show"))["write_off_limit"] == "$250.00"


class TestPlanAndWriteOff:
    def _open_plan(self, cli: Callable[..., CliResult]) -> str:
        row = cli("declaration", "show", "--declaration", "DECL-1").first()
        assessment = str(row["assessments"][0]["id"])
        opened = cli(
            "payment",
            "plan-open",
            "--assessment",
            assessment,
            "--instalments",
            "2",
            "--first-due",
            "2026-04-30",
        )
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        return str(opened.payload["plan"])

    def test_writing_off_the_whole_balance_calls_the_plan_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open_plan(cli)
        _write_off(cli, lodged["total"])
        plan = cli("payment", "plan-show", "--plan", plan_id).first()
        assert plan["cancelled_at"] is not None
        assert "written off" in str(plan["cancel_reason"])

    def test_a_partial_write_off_leaves_the_plan_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open_plan(cli)
        _write_off(cli, "10.00")
        plan = cli("payment", "plan-show", "--plan", plan_id).first()
        assert plan["cancelled_at"] is None

    def test_a_cancelled_plan_is_not_chased_by_the_action_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._open_plan(cli)
        _write_off(cli, lodged["total"])
        payload = _json(cli("report", "actions"))
        kinds = [row["kind"] for row in payload["rows"]]
        assert "instalment_overdue" not in kinds
