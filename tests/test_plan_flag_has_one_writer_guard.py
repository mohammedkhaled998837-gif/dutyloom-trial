"""Only the emitter writes the plan flag into an answer.

Every door used to add `dry_run` to its own payload, and the copies drifted: some on the envelope, some
in a row, some missing. `plan_or_apply` tells the context the command is planning and `emit_payload`
writes the flag, so a command that still writes it itself is a second writer.
"""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "cli" / "commands"

WRITES_IT = re.compile(r'"dry_run"\s*:')


def test_no_command_writes_the_plan_flag_itself() -> None:
    offenders = []
    for path in sorted(COMMANDS.glob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if WRITES_IT.search(line):
                offenders.append(f"{path.name}:{number}")
    assert offenders == []
