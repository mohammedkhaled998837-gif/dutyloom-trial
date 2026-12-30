"""A hash of every row in the database, so a test can say "nothing moved" in one line.

Plans are the write rolled back, so the interesting question about a `--dry-run` is not what it
printed but whether the file changed underneath it. Two fingerprints of the same store match only
when every row of every table is identical, in row order.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path


def fingerprint(path: Path) -> str:
    """Every row of every table, in a stable order, as one hash."""
    connection = sqlite3.connect(path)
    try:
        tables = [
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
        ]
        digest = hashlib.sha256()
        for table in tables:
            rows = connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()
            digest.update(table.encode())
            digest.update(repr(rows).encode())
        return digest.hexdigest()
    finally:
        connection.close()
