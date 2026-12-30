"""A preview of a write opens a write session, because that is the only place a savepoint unwinds.

A dry run that only reads cannot promise anything about the write: it does not run the rules the
write runs, and it cannot show the rows the write would leave. That mistake already cost one bug -
a lodgement preview that said it would not lodge while the lodge went ahead.
"""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "cli" / "commands"

BRANCH = re.compile(r"if dry_run:", re.M)
READS = ("app.read()",)


def test_no_preview_reads_what_it_is_meant_to_be_writing() -> None:
    offenders = []
    for path in sorted(COMMANDS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for match in BRANCH.finditer(text):
            window = text[match.end() : match.end() + 400]
            # The branch ends where the next top-level statement begins.
            branch = window.split("\n    if ", 1)[0]
            if any(marker in branch for marker in READS):
                offenders.append(f"{path.name}:{text[: match.start()].count(chr(10)) + 1}")
    assert offenders == []
