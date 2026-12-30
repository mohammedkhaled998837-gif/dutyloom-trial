"""A declaration with no current assessment is refused in one sentence.

The interest waivers, the money-apply door and the dispute commands all start from "the assessment
this declaration is on", and three of them wrote their own refusal with their own wording and their
own error code.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


class TestOneRefusal:
    def test_the_sentence_lives_in_one_module(self) -> None:
        root = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
        sentence = "has no current assessment"
        holders = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*.py")
            if sentence in path.read_text(encoding="utf-8")
        )
        assert holders == ["cli/common.py"]

    def test_every_door_refuses_a_draft_the_same_way(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        for args in (
            ("declaration", "waive-interest", "--declaration", number, "--reason", "disputed"),
            (
                "payment",
                "apply",
                "--payment",
                "pay_unknown",
                "--declaration",
                number,
                "--amount",
                "1.00",
            ),
            ("dispute", "open", "--declaration", number, "--reason", "misclassified"),
        ):
            assert cli(*args).code == 2, args
