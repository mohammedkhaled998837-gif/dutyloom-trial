"""A drawback claim at 0% refunds nothing and still takes the assessment.

The rate starts at zero because it is the authority's, not a default. A claim opened before
anybody set it recorded zero and held the assessment, so the next attempt - after the rate was
set - was refused as "a claim already exists", and the duty behind it could never be claimed.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


def _paid_assessment(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        lodged["total"],
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
    )
    assert paid.code == 0, paid.text
    return lodged["assessment_id"]


class TestAClaimWorthNothing:
    def test_opening_one_at_the_default_rate_is_refused(
        self,
        cli: Callable[..., CliResult],
        lodged: dict[str, str],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assessment = _paid_assessment(cli, lodged)
        refused = cli("drawback", "open", "--assessment", assessment)
        said = capsys.readouterr()
        assert refused.code == 2, said.err
        assert "0%" in said.err, said.err
        assert "set-drawback" in said.err, "the refusal did not say how to set the rate"

    def test_the_assessment_is_still_claimable_once_the_rate_is_set(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assessment = _paid_assessment(cli, lodged)
        assert cli("drawback", "open", "--assessment", assessment).code == 2
        assert cli("config", "set-drawback", "--rate", "100%", "--window-days", "90").code == 0
        opened = cli("drawback", "open", "--assessment", assessment)
        assert opened.code == 0, opened.text
        assert opened.payload is not None
        assert opened.payload["claim_rate"] == "100%", opened.payload
        assert opened.payload["claim_amount"] != "$0.00", opened.payload
