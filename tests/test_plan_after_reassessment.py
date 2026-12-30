"""A plan agreed against a charge that has since been reassessed."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _assessment(cli: Callable[..., CliResult]) -> str:
    """The current version: the last one, since a reassessment adds a version."""
    row = cli("declaration", "show", "--declaration", "DECL-1").first()
    return str(row["assessments"][-1]["id"])


def _plan(cli: Callable[..., CliResult]) -> str:
    opened = cli(
        "payment",
        "plan-open",
        "--assessment",
        _assessment(cli),
        "--instalments",
        "2",
        "--first-due",
        "2026-04-30",
    )
    assert opened.code == 0, opened.text
    assert opened.payload is not None
    return str(opened.payload["plan"])


def _reassess(cli: Callable[..., CliResult]) -> None:
    assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected").code == 0
    assert cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "50").code == 0
    assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
    assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0


class TestPlanAfterReassessment:
    def test_reassessing_calls_off_the_plan_agreed_against_the_old_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli)
        _reassess(cli)
        plan = cli("payment", "plan-show", "--plan", plan_id).first()
        assert plan["cancelled_at"] is not None
        assert "reassessed" in str(plan["cancel_reason"])

    def test_a_cancelled_plan_is_no_longer_listed_as_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli)
        _reassess(cli)
        listed = cli("payment", "plan-list").payload
        assert listed is not None
        assert listed["plans"] == 0

    def test_a_new_plan_can_be_agreed_against_the_new_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli)
        _reassess(cli)
        opened = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "3",
            "--first-due",
            "2026-05-31",
        )
        assert opened.code == 0, opened.text

    def test_reassessing_without_a_plan_changes_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _reassess(cli)
        assert cli("payment", "plan-list").payload["plans"] == 0
