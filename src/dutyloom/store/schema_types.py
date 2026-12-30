"""The pieces every migration is made of.

`Migration` and the bookkeeping table live here rather than beside the history, so
the two halves of that history can import them without importing each other.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Migration:
    """One numbered block of schema change."""

    version: int
    name: str
    statements: tuple[str, ...]

    def checksum(self) -> str:
        digest = hashlib.sha256()
        digest.update(f"{self.version}:{self.name}".encode())
        for statement in self.statements:
            digest.update(statement.strip().encode())
        return digest.hexdigest()


SCHEMA_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    checksum    TEXT    NOT NULL,
    applied_at  TEXT    NOT NULL
)
"""
