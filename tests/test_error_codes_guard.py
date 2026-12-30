"""A failure code is a machine contract, so the strings the code raises must be the enum's values.

A hand-typed ``code="licence_expried"`` still prints, still exits, and still looks fine to a human;
a consumer that switches on the documented value silently falls through. This compares the literals
in the source with the enum, and asks that every declared code is actually raised somewhere.
"""

from __future__ import annotations

import re
from pathlib import Path

from dutyloom.errors import ErrorCode

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"


def _sources() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_every_raised_code_is_a_declared_code() -> None:
    declared = {member.value for member in ErrorCode}
    unknown: dict[str, list[str]] = {}
    for path in _sources():
        for literal in re.findall(r'code="([a-z_]+)"', path.read_text(encoding="utf-8")):
            if literal not in declared:
                unknown.setdefault(literal, []).append(path.name)
    assert unknown == {}


def test_every_declared_code_is_raised_somewhere() -> None:
    text = "\n".join(path.read_text(encoding="utf-8") for path in _sources())
    unraised = [
        member.name
        for member in ErrorCode
        if f"ErrorCode.{member.name}" not in text and f'"{member.value}"' not in text
    ]
    assert unraised == []
