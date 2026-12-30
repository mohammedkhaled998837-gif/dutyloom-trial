"""The draws a bond is still holding.

A bond's used amount is one number; the question the desk asks when it is near the
limit is which declarations are holding it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult], reference: str = "BOND-1", limit: str = "5000") -> None:
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--kind",
        "surety",
        "--limit",
        limit,
        "--valid-until",
        "2027-01-01T00:00:00Z",
    )
    assert added.code == 0, added.text


def _defer(cli: Callable[..., CliResult], amount: str = "600") -> CliResult:
    return cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", amount)


class TestDeferrals:
    def test_an_untouched_bond_holds_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        payload = _json(cli("bond", "deferrals", "BOND-1"))
        assert payload["draws"] == []
        assert payload["held_by_listed"] == "$0.00"

    def test_a_draw_shows_with_its_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert _defer(cli).code == 0
        payload = _json(cli("bond", "deferrals", "BOND-1"))
        assert len(payload["draws"]) == 1
        draw = payload["draws"][0]
        assert draw["declaration"] == "DECL-1"
        assert draw["trader"] == "ACME"
        assert draw["amount"] == "$600.00"

    def test_the_draws_add_up_to_what_the_bond_holds(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert _defer(cli, "600").code == 0
        payload = _json(cli("bond", "deferrals", "BOND-1"))
        assert payload["held_by_listed"] == "$600.00"
        assert payload["used"] == "$600.00"

    def test_a_settled_draw_leaves_the_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        assert _defer(cli).code == 0
        assert cli("bond", "settle", "--bond", "BOND-1", "--amount", "600").code == 0
        payload = _json(cli("bond", "deferrals", "BOND-1"))
        assert payload["draws"] == []

    def test_a_moved_draw_leaves_the_old_bond(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        _bond(cli, reference="BOND-2")
        assert _defer(cli).code == 0
        assert (
            cli(
                "bond",
                "transfer",
                "--from",
                "BOND-1",
                "--to",
                "BOND-2",
                "--declaration",
                "DECL-1",
                "--amount",
                "600",
            ).code
            == 0
        )
        assert _json(cli("bond", "deferrals", "BOND-1"))["draws"] == []
        assert _json(cli("bond", "deferrals", "BOND-2"))["held_by_listed"] == "$600.00"

    def test_an_unknown_bond_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("bond", "deferrals", "NOPE").code != 0


class TestABondAnswersForDutyOnly:
    """Defect 16: the cap was the whole charge, so a bond drew more than the duty it covers.

    A bond is filed against the customs duty. The tax and the fees on the same declaration are
    collected, not deferred, so a draw larger than the duty is money the bond was never asked to
    answer for - and the tax then looked covered while nobody had paid it.
    """

    def _lodged_with_tax(self, cli: Callable[..., CliResult], make: Factories) -> tuple[int, int]:
        """Lodge DECL-1 with a tax rate set, and answer its duty and its whole charge.

        The rate goes on before the lodgement: the fixture lodges at a zero rate, where duty and
        total are the same number and a cap on either would pass the case below.
        """
        assert cli("config", "set-tax-rate", "14%").code == 0
        make.lodged(number="DECL-1")
        shown = _json(cli("declaration", "show", "--declaration", "DECL-1"))
        assessment = shown["rows"][0]["assessments"][0]

        def cents(text: object) -> int:
            return round(float(str(text).replace("$", "").replace(",", "")) * 100)

        return cents(assessment["duty"]), cents(assessment["total"])

    def test_a_draw_larger_than_the_duty_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        _bond(cli)
        duty, total = self._lodged_with_tax(cli, make)
        assert total > duty, "this case needs a charge whose tax makes it larger than its duty"
        refused = _defer(cli, amount=f"{(duty + 100) / 100:.2f}")
        assert refused.code != 0, refused.text

    def test_the_whole_duty_can_be_deferred_and_nothing_more(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        _bond(cli)
        duty, _ = self._lodged_with_tax(cli, make)
        accepted = _defer(cli, amount=f"{duty / 100:.2f}")
        assert accepted.code == 0, accepted.text
        assert _defer(cli, amount="0.01").code != 0
