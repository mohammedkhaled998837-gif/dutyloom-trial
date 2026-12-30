"""Error messages are read by a person under pressure: no shouting, no stray punctuation.

The message is the sentence after the code, so it starts lower case, does not end with a full stop
and never repeats the code it was raised with.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

RAISE = re.compile(r'DutyloomError\(\s*ErrorCode\.[A-Z_]+,\s*"([^"]{4,})"')


def _shouts(message: str) -> bool:
    """A message may open with an acronym such as DUTYLOOM_ACTOR; it may not open with a word."""
    first = message.split(" ", 1)[0]
    return message[0].isupper() and not first.isupper()


def _messages() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in sorted(SRC.rglob("*.py")):
        for message in RAISE.findall(path.read_text(encoding="utf-8")):
            found.append((path.name, message))
    return found


def test_messages_are_plain_sentences() -> None:
    offenders = [
        f"{name}: {message}"
        for name, message in _messages()
        if _shouts(message) or message.rstrip().endswith(".") or message.startswith("Error")
    ]
    assert offenders == []


def test_there_are_messages_to_check() -> None:
    assert len(_messages()) > 50
