"""``dispute show`` and ``dispute reopen``: the argument the client came back to."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _open(cli: Callable[..., CliResult], reason: str = "duty assessed at the wrong rate") -> str:
    opened = cli("dispute", "open", "--declaration", "DECL-1", "--reason", reason)
    assert opened.code == 0, opened.text
    return str(opened.first()["id"])


def _settle(cli: Callable[..., CliResult], dispute_id: str, *, withdrawn: bool = False) -> CliResult:
    args = ["dispute", "settle", "--dispute", dispute_id, "--resolution", "rate checked, it stands"]
    if withdrawn:
        args.append("--withdrawn")
    return cli(*args)


def _overpay(cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
    """Leave $10.00 overpaid, which is what a refund against a dispute needs."""
    from datetime import datetime

    from dutyloom.clock import UTC

    cents = round(float(lodged["total"].lstrip("$")) * 100) + 1_000
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        f"{cents / 100:.2f}",
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text


class TestShowDispute:
    def test_an_open_dispute_carries_the_charge_behind_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        payload = _json(cli("dispute", "show", "--dispute", dispute_id))
        assert payload["state"] == "open"
        assert payload["declaration"] == "DECL-1"
        assert payload["trader"] == "ACME"
        assert payload["refund"] is None
        assert payload["can_reopen"] is False
        assert payload["days_open"] == 0
        assert payload["duty"] == lodged["total"]

    def test_the_balance_is_what_is_still_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        payload = _json(cli("dispute", "show", "--dispute", dispute_id))
        assert payload["balance"] == lodged["total"]

    def test_a_settled_dispute_can_be_reopened(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        assert _settle(cli, dispute_id).code == 0
        payload = _json(cli("dispute", "show", "--dispute", dispute_id))
        assert payload["state"] == "resolved"
        assert payload["can_reopen"] is True

    def test_a_settlement_with_a_refund_is_shown(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _overpay(cli, lodged)
        dispute_id = _open(cli)
        settled = cli(
            "dispute",
            "settle",
            "--dispute",
            dispute_id,
            "--resolution",
            "rate was wrong, difference refunded",
            "--refund",
            "10.00",
        )
        assert settled.code == 0, settled.text
        payload = _json(cli("dispute", "show", "--dispute", dispute_id))
        assert payload["refund"] is not None
        assert payload["can_reopen"] is False

    def test_an_unknown_dispute_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("dispute", "show", "--dispute", "dsp-NOPE").code != 0


class TestReopen:
    def test_a_resolved_dispute_goes_back_on_the_desk(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        assert _settle(cli, dispute_id).code == 0
        assert _json(cli("dispute", "list"))["open"] == 0
        reopened = _json(
            cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "client sent new papers")
        )
        assert reopened["state"] == "open"
        assert _json(cli("dispute", "list"))["open"] == 1

    def test_the_reason_keeps_the_original_argument(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli, reason="duty assessed at the wrong rate")
        assert _settle(cli, dispute_id, withdrawn=True).code == 0
        _json(cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "client sent new papers"))
        payload = _json(cli("dispute", "show", "--dispute", dispute_id))
        assert "duty assessed at the wrong rate" in str(payload["reason"])
        assert "reopened: client sent new papers" in str(payload["reason"])

    def test_the_settlement_is_cleared(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = _open(cli)
        assert _settle(cli, dispute_id).code == 0
        reopened = _json(cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "client called back"))
        assert reopened["resolution"] is None
        assert reopened["resolved_at"] is None

    def test_an_open_dispute_cannot_be_reopened(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _open(cli)
        assert cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "again").code != 0

    def test_a_dispute_settled_with_a_refund_stays_closed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _overpay(cli, lodged)
        dispute_id = _open(cli)
        assert (
            cli(
                "dispute",
                "settle",
                "--dispute",
                dispute_id,
                "--resolution",
                "rate was wrong, difference refunded",
                "--refund",
                "10.00",
            ).code
            == 0
        )
        assert cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "client called back").code != 0
        assert _json(cli("dispute", "show", "--dispute", dispute_id))["state"] == "resolved"

    def test_a_blank_reason_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = _open(cli)
        assert _settle(cli, dispute_id).code == 0
        assert cli("dispute", "reopen", "--dispute", dispute_id, "--reason", "   ").code != 0
