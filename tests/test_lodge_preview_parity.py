"""A lodgement preview answers the question the lodge answers.

The preview used to gate on "this is a draft". An amended declaration is not a draft, and the
lodge accepts it - so the dry run refused a lodgement the real command would make. The gate is
now the same transition rule the lodge keeps.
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


def _preview(cli: Callable[..., CliResult], number: str) -> dict[str, Any]:
    payload = cli("declaration", "lodge", "--declaration", number, "--dry-run").payload
    assert payload is not None
    return payload


def _lodge(cli: Callable[..., CliResult], number: str) -> CliResult:
    return cli("declaration", "lodge", "--declaration", number)


class TestPreviewFollowsTheTransition:
    def test_an_amended_declaration_can_be_previewed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "price fix").code == 0
        payload = _json(cli("declaration", "lodge", "--declaration", "DECL-1", "--dry-run"))
        assert payload["ready"] is True

    def test_the_preview_and_the_lodge_agree_on_an_amendment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "price fix").code == 0
        plan = _json(cli("declaration", "lodge", "--declaration", "DECL-1", "--dry-run"))
        run = _json(cli("declaration", "lodge", "--declaration", "DECL-1"))
        assert plan["charge"]["totals"]["total"] == run["totals"]["total"]

    def test_an_assessed_declaration_is_refused_by_both(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "lodge", "--declaration", "DECL-1", "--dry-run").code != 0
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code != 0

    def test_a_void_declaration_is_refused_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-V",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        assert cli("declaration", "void", "--declaration", "DECL-V", "--reason", "wrong goods").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-V", "--dry-run").code != 0
        assert cli("declaration", "lodge", "--declaration", "DECL-V").code != 0

    def test_an_empty_draft_is_refused_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-D",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        preview = cli("declaration", "lodge", "--declaration", "DECL-D", "--dry-run")
        assert preview.code == 0
        assert preview.payload is not None
        assert preview.payload["would_lodge"] is False
        assert cli("declaration", "lodge", "--declaration", "DECL-D").code != 0

    def test_the_preview_writes_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-W",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        cli("declaration", "lodge", "--declaration", "DECL-W", "--dry-run")
        assert _json(cli("declaration", "show", "--declaration", "DECL-W"))["rows"][0]["state"] == "draft"


class TestThePreviewKeepsUp:
    def test_an_empty_draft_is_refused_by_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert _preview(cli, number)["would_lodge"] is False
        assert _lodge(cli, number).code == 2

    def test_a_missing_document_is_refused_by_both(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "invoice").code == 0
        number = make.declaration()
        make.line(number)
        preview = _preview(cli, number)
        assert preview["would_lodge"] is False
        assert _lodge(cli, number).code == 2

    def test_a_short_quota_warns_and_goes_through(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        """The preview promises what the lodge does: it proceeds and charges the excess outside."""
        make.quota("8471.30", limit="1")
        number = make.declaration()
        make.line(number, quantity="10")
        preview = _preview(cli, number)
        assert preview["quota_short"] is True
        assert preview["would_lodge"] is True
        assert _lodge(cli, number).code == 0

    def test_a_ready_draft_goes_through_both(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.line(number)
        assert _preview(cli, number)["would_lodge"] is True
        assert _lodge(cli, number).code == 0
