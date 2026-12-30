"""The changelog is the release record, so its shape and its newest entry are not free text.

The newest heading must be the version the package ships, every heading must carry a date, and the
versions must descend, because a reader and a tool both walk this file top to bottom.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", re.M)


def _entries() -> list[tuple[str, str]]:
    return HEADING.findall((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))


def _shipped() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return text.split('version = "')[1].split('"')[0]


def test_the_newest_entry_is_the_shipped_version() -> None:
    entries = _entries()
    assert entries, "the changelog has no dated release entry"
    assert entries[0][0] == _shipped()


def test_the_versions_descend() -> None:
    versions = [tuple(int(part) for part in version.split(".")) for version, _ in _entries()]
    assert versions == sorted(versions, reverse=True)
    assert len(set(versions)) == len(versions)
