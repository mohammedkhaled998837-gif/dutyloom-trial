"""One prefix per entity, and every prefix in use: an id is how a record says what it is.

Two entities sharing a prefix makes a truncated id ambiguous, and a prefix the store declares but
never mints is a rule with no runtime consumer.
"""

from __future__ import annotations

import re
from pathlib import Path

from dutyloom.ids import EntityPrefix

SRC = Path(__file__).resolve().parents[1] / "src" / "dutyloom"

PATTERN = re.compile(r"^[a-z][a-z0-9]{1,7}$")


def _prefixes() -> dict[str, str]:
    return {
        name: value for name, value in vars(EntityPrefix).items() if name.isupper() and isinstance(value, str)
    }


def test_the_prefixes_are_unique_and_well_formed() -> None:
    prefixes = _prefixes()
    assert len(set(prefixes.values())) == len(prefixes), prefixes
    bad = {name: value for name, value in prefixes.items() if not PATTERN.match(value)}
    assert bad == {}


def test_every_prefix_is_minted_somewhere() -> None:
    text = "\n".join(path.read_text(encoding="utf-8") for path in SRC.rglob("*.py"))
    unused = [
        name for name in _prefixes() if f"EntityPrefix.{name}" not in text and f"cls.{name}" not in text
    ]
    assert unused == []
