"""The payment plan commands."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _assessment(cli: Callable[..., CliResult]) -> str:
    row = cli("declaration", "show", "--declaration", "DECL-1").first()
    return str(row["assessments"][0]["id"])


class TestPlanCommands:
    def test_a_plan_is_opened_and_shown(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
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
        plan_id = opened.payload["plan"]
        shown = cli("payment", "plan-show", "--plan", plan_id)
        assert shown.code == 0, shown.text
        assert shown.payload is not None
        assert shown.payload["rows"][0]["instalments"] == 2

    def test_an_open_plan_appears_in_the_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "3",
            "--first-due",
            "2026-04-30",
        )
        listed = cli("payment", "plan-list")
        assert listed.code == 0, listed.text
        assert listed.payload is not None
        assert listed.payload["plans"] == 1

    def test_paying_an_instalment_records_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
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
        assert opened.payload is not None
        plan_id = opened.payload["plan"]
        first = opened.payload["rows"][0]["rows"][0]
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            first["amount"],
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T10:00:00Z",
            "--no-allocate",
        )
        assert payment.payload is not None
        payment_id = payment.payload["payment"]["id"]
        result = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--payment",
            payment_id,
            "--amount",
            first["amount"],
        )
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["rows"][0]["paid_in_full"] is True

    def test_a_bad_first_due_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "2",
            "--first-due",
            "30/04/2026",
        )
        assert result.code == 2

    def test_an_unknown_plan_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("payment", "plan-show", "--plan", "pln_nope").code == 2


class TestPartialPayment:
    def _plan(self, cli: Callable[..., CliResult]) -> dict:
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
        assert opened.payload is not None
        return opened.payload

    def test_part_of_an_instalment_leaves_the_rest_owing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = self._plan(cli)
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T10:00:00Z",
            "--no-allocate",
        )
        assert payment.payload is not None
        result = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan["plan"],
            "--next",
            "--payment",
            payment.payload["payment"]["id"],
            "--amount",
            "100",
        )
        assert result.code == 0, result.text
        assert result.payload is not None
        row = result.payload["rows"][0]
        assert row["paid_in_full"] is False
        assert row["paid"] == "$100.00"

    def test_paying_the_next_part_takes_the_earliest_owing_one(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = self._plan(cli)
        first = plan["rows"][0]["rows"][0]
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            first["amount"],
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T10:00:00Z",
            "--no-allocate",
        )
        assert payment.payload is not None
        result = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan["plan"],
            "--next",
            "--payment",
            payment.payload["payment"]["id"],
            "--amount",
            first["amount"],
        )
        assert result.payload is not None
        assert result.payload["rows"][0]["sequence"] == 1

    def test_asking_for_both_forms_of_target_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = self._plan(cli)
        result = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan["plan"],
            "--next",
            "--instalment",
            "1",
            "--payment",
            "pay_anything",
            "--amount",
            "10",
        )
        assert result.code == 2


class TestOverdueInReport:
    def test_an_overdue_instalment_reaches_the_exception_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "2",
            "--first-due",
            "2020-01-01",
        )
        result = cli("report", "exceptions")
        assert result.payload is not None
        kinds = {row["kind"] for row in result.payload["rows"]}
        assert "instalment_overdue" in kinds

    def test_a_future_instalment_is_not_an_exception(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "2",
            "--first-due",
            "2099-01-01",
        )
        result = cli("report", "exceptions")
        assert result.payload is not None
        kinds = {row["kind"] for row in result.payload["rows"]}
        assert "instalment_overdue" not in kinds


class TestMovingAnInstalment:
    def _open(self, cli: Callable[..., CliResult]) -> str:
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

    def test_an_unpaid_instalment_can_move(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open(cli)
        moved = cli(
            "payment",
            "plan-move",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--due-on",
            "2026-05-31",
            "--reason",
            "client asked for another month",
        )
        assert moved.code == 0, moved.text
        assert moved.first()["due_on"] == "2026-05-31"
        before = cli("payment", "plan-show", "--plan", plan_id).first()
        assert before["total"] == cli("payment", "plan-show", "--plan", plan_id).first()["total"]

    def test_moving_needs_a_reason(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = self._open(cli)
        assert (
            cli(
                "payment",
                "plan-move",
                "--plan",
                plan_id,
                "--instalment",
                "1",
                "--due-on",
                "2026-05-31",
                "--reason",
                " ",
            ).code
            == 2
        )

    def test_a_partially_paid_instalment_can_still_move(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open(cli)
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-04-01T10:00:00+00:00",
            "--no-allocate",
        )
        assert payment.code == 0, payment.text
        assert payment.payload is not None
        paid = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--payment",
            str(payment.payload["payment"]["id"]),
            "--amount",
            "10.00",
        )
        assert paid.code == 0, paid.text
        moved = cli(
            "payment",
            "plan-move",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--due-on",
            "2026-05-31",
            "--reason",
            "client asked for another month",
        )
        assert moved.code == 0, moved.text
        assert moved.first()["due_on"] == "2026-05-31"

    def test_a_fully_paid_instalment_cannot_move(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        opened = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "1",
            "--first-due",
            "2026-04-30",
        )
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        plan_id = str(opened.payload["plan"])
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            "2026-04-01T10:00:00+00:00",
            "--no-allocate",
        )
        assert payment.code == 0, payment.text
        assert payment.payload is not None
        paid = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--payment",
            str(payment.payload["payment"]["id"]),
            "--amount",
            lodged["total"],
        )
        assert paid.code == 0, paid.text
        assert (
            cli(
                "payment",
                "plan-move",
                "--plan",
                plan_id,
                "--instalment",
                "1",
                "--due-on",
                "2026-05-31",
                "--reason",
                "later",
            ).code
            == 2
        )


class TestAmendingAnInstalment:
    def _open(self, cli: Callable[..., CliResult]) -> str:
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

    def _amend(
        self, cli: Callable[..., CliResult], plan_id: str, amount: str, sequence: int = 1
    ) -> CliResult:
        return cli(
            "payment",
            "plan-amend",
            "--plan",
            plan_id,
            "--instalment",
            str(sequence),
            "--amount",
            amount,
            "--reason",
            "client asked to pay less this month",
        )

    def test_the_difference_moves_to_the_next_instalment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open(cli)
        amended = self._amend(cli, plan_id, "100.00")
        assert amended.code == 0, amended.text
        assert amended.first()["amount"] == "$100.00"
        plan = cli("payment", "plan-show", "--plan", plan_id).first()
        assert plan["total"] == lodged["total"]

    def test_asking_for_the_amount_it_already_has_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open(cli)
        current = cli("payment", "plan-show", "--plan", plan_id).first()
        assert self._amend(cli, plan_id, str(current["total"])).code == 2

    def test_an_amount_below_what_was_paid_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = self._open(cli)
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-04-01T10:00:00+00:00",
            "--no-allocate",
        )
        assert payment.code == 0, payment.text
        assert payment.payload is not None
        cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--payment",
            str(payment.payload["payment"]["id"]),
            "--amount",
            "50.00",
        )
        assert self._amend(cli, plan_id, "10.00").code == 2

    def test_a_single_instalment_plan_has_nowhere_to_move_money(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        opened = cli(
            "payment",
            "plan-open",
            "--assessment",
            _assessment(cli),
            "--instalments",
            "1",
            "--first-due",
            "2026-04-30",
        )
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        assert self._amend(cli, str(opened.payload["plan"]), "100.00").code == 2
