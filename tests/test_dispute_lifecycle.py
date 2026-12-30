"""A dispute is opened, argued and closed, and the trail keeps every step.

The trail is what the desk shows when a client asks how their argument ended, so each step has to
leave a mark there and the closed dispute has to refuse a new note.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheDispute:
    def test_the_trail_keeps_the_note_and_the_settlement(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        dispute = make.dispute(make.lodged())
        assert cli("dispute", "note", "--dispute", dispute, "--text", "sample sent").code == 0
        assert (
            cli(
                "dispute",
                "settle",
                "--dispute",
                dispute,
                "--resolution",
                "client was right",
                "--withdrawn",
            ).code
            == 0
        )
        trail = str(cli("dispute", "trail", "--dispute", dispute).payload)
        assert "sample sent" in trail
        assert "client was right" in trail

    def test_a_closed_dispute_takes_no_new_note(self, cli: Callable[..., CliResult], make: Factories) -> None:
        dispute = make.dispute(make.lodged())
        assert (
            cli("dispute", "settle", "--dispute", dispute, "--resolution", "agreed", "--withdrawn").code == 0
        )
        assert cli("dispute", "note", "--dispute", dispute, "--text", "late letter").code == 2

    def test_a_reopened_dispute_takes_one_again(self, cli: Callable[..., CliResult], make: Factories) -> None:
        dispute = make.dispute(make.lodged())
        assert (
            cli("dispute", "settle", "--dispute", dispute, "--resolution", "agreed", "--withdrawn").code == 0
        )
        assert cli("dispute", "reopen", "--dispute", dispute, "--reason", "came back").code == 0
        assert cli("dispute", "note", "--dispute", dispute, "--text", "second letter").code == 0

    def test_the_report_counts_the_outcome(self, cli: Callable[..., CliResult], make: Factories) -> None:
        dispute = make.dispute(make.lodged())
        assert (
            cli("dispute", "settle", "--dispute", dispute, "--resolution", "agreed", "--withdrawn").code == 0
        )
        report = cli("report", "dispute-outcomes").payload
        assert report["rows"], report
