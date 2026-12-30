"""What was said while a dispute was open.

A dispute is settled by an argument, and the argument is the file: the authority's letter, the
trader's answer, the day the sample was taken. Without it the resolution is a sentence nobody
can check.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _dispute(cli: Callable[..., CliResult]) -> str:
    opened = cli(
        "dispute",
        "open",
        "--declaration",
        "DECL-1",
        "--reason",
        "the duty was assessed on the wrong heading",
    )
    assert opened.code == 0, opened.text
    assert opened.payload is not None
    return str(opened.payload["rows"][0]["id"])


class TestNotes:
    def test_a_note_is_recorded_with_who_wrote_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        payload = _json(
            cli("dispute", "note", "--dispute", dispute_id, "--text", "authority letter of 3 March")
        )
        assert payload["body"] == "authority letter of 3 March"
        assert payload["actor"]

    def test_the_trail_opens_with_the_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        trail = _json(cli("dispute", "trail", "--dispute", dispute_id))
        assert trail["rows"][0]["kind"] == "opened"
        assert "wrong heading" in trail["rows"][0]["body"]

    def test_the_trail_holds_the_notes_in_order(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        cli("dispute", "note", "--dispute", dispute_id, "--text", "first")
        cli("dispute", "note", "--dispute", dispute_id, "--text", "second")
        trail = _json(cli("dispute", "trail", "--dispute", dispute_id))
        assert [row["body"] for row in trail["rows"][1:]] == ["first", "second"]
        assert trail["notes"] == 2

    def test_a_settled_dispute_ends_the_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        assert (
            cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "withdrawn in full").code == 0
        )
        trail = _json(cli("dispute", "trail", "--dispute", dispute_id))
        assert trail["rows"][-1]["kind"] == "settled"
        assert trail["rows"][-1]["body"] == "withdrawn in full"

    def test_the_note_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        cli("dispute", "note", "--dispute", dispute_id, "--text", "sample taken")
        rows = _json(cli("audit", "list", "--entity", "dispute_note"))["rows"]
        assert any(row["action"] == "add" for row in rows)


class TestRefusals:
    def test_an_empty_note_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = _dispute(cli)
        assert cli("dispute", "note", "--dispute", dispute_id, "--text", "   ").code != 0

    def test_a_settled_dispute_takes_no_new_note(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = _dispute(cli)
        cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "withdrawn in full")
        assert cli("dispute", "note", "--dispute", dispute_id, "--text", "late letter").code != 0

    def test_an_unknown_dispute_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("dispute", "note", "--dispute", "dsp-NOPE", "--text", "hello").code != 0
