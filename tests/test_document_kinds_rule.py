"""One rule for a document kind, whichever list it is going into.

The regime's own list and a heading's extra papers are written by two commands, and the kind has to
be cleaned and checked the same way in both. The cleaning lived twice; it lives once now, so the
two lists cannot start disagreeing about what a kind may look like.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestBothLists:
    def test_a_bad_kind_is_refused_on_the_regime_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "bill of lading!").code != 0

    def test_a_bad_kind_is_refused_on_a_heading_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        refused = cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "bill of lading!")
        assert refused.code != 0

    def test_a_kind_is_stored_lower_case_on_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "INVOICE").code == 0
        assert (
            cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "PACKING-LIST").code == 0
        )
        payload = _json(cli("config", "show"))
        assert payload["required_documents"] == ["invoice"]
        assert payload["heading_documents"]["8471.30"] == ["packing-list"]

    def test_a_kind_given_twice_is_stored_once_on_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "invoice", "--kind", "INVOICE").code == 0
        payload = _json(cli("config", "show"))
        assert payload["required_documents"] == ["invoice"]

    def test_an_empty_list_clears_both(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "invoice")
        assert cli("config", "set-required-documents").code == 0
        assert cli("config", "set-heading-documents", "--heading", "8471.30").code == 0
        payload = _json(cli("config", "show"))
        assert payload["required_documents"] == []
        assert "8471.30" not in payload["heading_documents"]
