"""``dutyloom drawback show``: one claim, and whether it can still be filed."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _claim(
    cli: Callable[..., CliResult],
    lodged: dict[str, str],
    *,
    reference: str | None = "EXP-1",
    window: int = 90,
) -> str:
    """Pay the duty, set the terms, and open one claim."""
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        lodged["total"].lstrip("$"),
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text
    assert cli("config", "set-drawback", "--rate", "50%", "--window-days", str(window)).code == 0
    args = ["drawback", "open", "--assessment", lodged["assessment_id"]]
    if reference is not None:
        args += ["--export-reference", reference]
    opened = cli(*args)
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


def _checks(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = payload["checks"]
    return {str(row["name"]): row for row in rows}  # type: ignore[index,union-attr]


class TestShowClaim:
    def test_a_whole_claim_is_ready_to_file(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("drawback", "show", "--claim", claim))
        assert payload["ready"] is True
        assert payload["failed"] == []
        assert payload["state"] == "draft"
        assert payload["trader"] == "ACME"
        assert payload["declaration"] == "DECL-1"
        assert payload["days_left"] == 90

    def test_every_check_is_named(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("drawback", "show", "--claim", claim))
        checks = _checks(payload)
        assert set(checks) == {"window", "export_reference", "duty_cap", "assessment_paid", "claimable_state"}
        assert all(check["ok"] is True for check in checks.values())

    def test_a_claim_without_an_export_reference_is_not_ready(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, reference=None)
        payload = _json(cli("drawback", "show", "--claim", claim))
        assert payload["ready"] is False
        assert payload["failed"] == ["export_reference"]
        checks = _checks(payload)
        assert checks["export_reference"]["ok"] is False
        assert "export reference" in str(checks["export_reference"]["detail"])

    def test_the_window_check_counts_the_days_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, window=7)
        payload = _json(cli("drawback", "show", "--claim", claim))
        assert payload["days_left"] == 7
        assert payload["late"] is False
        assert _checks(payload)["window"]["detail"] == "the window shuts in 7 day(s)"

    def test_a_rejected_claim_says_so(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "reject", "--claim", claim).code == 0
        payload = _json(cli("drawback", "show", "--claim", claim))
        assert payload["state"] == "rejected"
        assert payload["failed"] == ["claimable_state"]
        assert _checks(payload)["claimable_state"]["detail"] == "the claim is rejected"

    def test_the_duty_cap_names_both_numbers(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("drawback", "show", "--claim", claim))
        detail = str(_checks(payload)["duty_cap"]["detail"])
        assert "claiming $" in detail
        assert "of duty still carried" in detail

    def test_an_unknown_claim_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("drawback", "show", "--claim", "DBC-NOPE")
        assert result.code != 0


class TestCheckOnly:
    def test_a_ready_claim_exits_zero(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("drawback", "show", "--claim", claim, "--check"))
        assert payload["ready"] is True
        assert payload["failed"] == []

    def test_a_claim_missing_its_reference_exits_one(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, reference=None)
        result = cli("drawback", "show", "--claim", claim, "--check")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["ready"] is False
        assert result.payload["failed"] == ["export_reference"]

    def test_the_check_lists_the_checks_as_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("drawback", "show", "--claim", claim, "--check"))
        assert len(payload["rows"]) == 5
        assert payload["claim"] == claim
