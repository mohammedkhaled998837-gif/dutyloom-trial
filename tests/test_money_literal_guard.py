"""Money is formatted by `Money`, never by a hand-written dollar sign in a command.

A command that formats its own money can drop a decimal, a thousands separator or a currency symbol
the report keeps. The formatter is the one place that decides what an amount looks like.
"""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "cli" / "commands"

# A dollar sign inside a string that also holds a brace is a hand-rolled amount.
HAND_ROLLED = re.compile(r"f\"[^\"]*\$[^\"]*\{")
HAND_ROLLED_SINGLE = re.compile(r"f'[^']*\$[^']*\{")


def test_no_command_formats_money_itself() -> None:
    offenders = []
    for path in sorted(COMMANDS.glob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if HAND_ROLLED.search(line) or HAND_ROLLED_SINGLE.search(line):
                offenders.append(f"{path.name}:{number}")
    assert offenders == []
