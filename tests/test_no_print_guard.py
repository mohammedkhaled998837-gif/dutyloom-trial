"""Every answer leaves through the renderer, so nothing in a command may print on its own.

A stray ``print`` writes past ``--format json`` and breaks the one thing a script can rely on. The
renderer and the telemetry writer are the only places allowed to touch a console.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

# The renderer draws the answer, and the console logger owns its own stream.
ALLOWED = {"cli/render.py", "logging.py"}

CALL = re.compile(r"(?<![\w.])print\(")


def test_no_command_prints_around_the_renderer() -> None:
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative in ALLOWED:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if CALL.search(line) and not line.lstrip().startswith("#"):
                offenders.append(f"{relative}:{number}")
    assert offenders == []
