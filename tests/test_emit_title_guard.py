"""Every answer carries a heading, so a table printed in a terminal says what it is.

An `emit_payload` without a title prints a bare table: the JSON reader does not care, but the person
reading the screen has to guess which report they are looking at.
"""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "cli" / "commands"

CALL = re.compile(r"emit_(?:payload|partial)\(")


def _untitled(text: str) -> list[int]:
    lines = []
    for match in CALL.finditer(text):
        # The call may wrap; look at the next few hundred characters for its title.
        window = text[match.end() : match.end() + 2000]
        depth = 1
        end = 0
        for index, char in enumerate(window):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    end = index
                    break
        call = window[:end]
        if "title=" not in call:
            lines.append(text[: match.start()].count("\n") + 1)
    return lines


def test_every_answer_has_a_heading() -> None:
    offenders = []
    for path in sorted(COMMANDS.glob("*.py")):
        for number in _untitled(path.read_text(encoding="utf-8")):
            offenders.append(f"{path.name}:{number}")
    assert offenders == []
