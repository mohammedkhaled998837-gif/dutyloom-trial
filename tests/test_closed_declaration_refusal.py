"""A closed declaration refuses every change with the same sentence.

The line doors and the cost door each built their own refusal. A broker could be told costs were
closed while the same declaration still took a line, and the two answers carried different words.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult


class TestOneRefusal:
    def test_the_sentence_is_built_in_one_place(self) -> None:
        """A second copy of this sentence is how the two doors drifted apart."""
        root = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
        sentence = "can only change on a draft or amended declaration"
        holders = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*.py")
            if sentence in path.read_text(encoding="utf-8")
        )
        assert holders == ["domain/declaration_guards.py"]

    def test_the_cli_refuses_both_with_the_same_code(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        costs = cli("declaration", "set-costs", "--declaration", number, "--freight", "50")
        line = cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            "laptop",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert costs.code == line.code == 2
