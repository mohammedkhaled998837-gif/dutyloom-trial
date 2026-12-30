"""Backups with a checksum, and restores that refuse to guess.

A backup is a consistent snapshot taken through SQLite's own backup API, not a
file copy, so a backup taken while the database is open is still valid. Every
backup records its size and SHA-256 next to the file; a restore verifies both and
runs an integrity check before it replaces anything. A corrupt backup is refused
before the live database is touched.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.paths import require_writable
from dutyloom.store.db import Store

CHECKSUM_SUFFIX = ".sha256.json"


@dataclass(frozen=True)
class BackupInfo:
    """What a backup produced, and how to check it later."""

    path: Path
    byte_size: int
    sha256: str
    created_at: str
    schema_version: int

    def to_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "byte_size": self.byte_size,
            "sha256": self.sha256,
            "created_at": self.created_at,
            "schema_version": self.schema_version,
        }


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _schema_version(path: Path) -> int:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        row = connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    finally:
        connection.close()
    return int(row[0]) if row else 0


def create_backup(store: Store, target: Path, *, force: bool = False) -> BackupInfo:
    """Write a consistent snapshot to ``target`` and its checksum beside it.

    Refuses a target that is already a file unless ``force`` says to replace it: a backup is the
    thing somebody reaches for after losing the database, and silently replacing yesterday's is
    how the one copy that would have saved them disappears.
    """
    require_writable(target, force=force)
    require_writable(target.with_name(target.name + CHECKSUM_SUFFIX), force=force)
    target.parent.mkdir(parents=True, exist_ok=True)
    source = store.connect()
    try:
        with closing(sqlite3.connect(str(target))) as destination:
            source.backup(destination)
    except sqlite3.Error as exc:
        raise DutyloomError(
            ErrorCode.BACKUP_FAILED,
            "the database could not be copied",
            details={"target": str(target), "error": str(exc)},
        ) from exc
    target.chmod(0o600)
    info = BackupInfo(
        path=target,
        byte_size=target.stat().st_size,
        sha256=_digest(target),
        created_at=format_instant(store.clock.now()),
        schema_version=_schema_version(target),
    )
    checksum_path = target.with_name(target.name + CHECKSUM_SUFFIX)
    checksum_path.write_text(json.dumps(info.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
    store.session("system").record("backup", str(target), "backup", info.to_dict())
    return info


def verify_backup(path: Path) -> BackupInfo:
    """Check a backup's checksum and integrity before anything trusts it."""
    if not path.exists():
        raise DutyloomError(
            ErrorCode.RESTORE_FAILED, "the backup file does not exist", details={"path": str(path)}
        )
    checksum_path = path.with_name(path.name + CHECKSUM_SUFFIX)
    if not checksum_path.exists():
        raise DutyloomError(
            ErrorCode.RESTORE_FAILED,
            "the backup has no checksum file, so its integrity cannot be proven",
            details={"path": str(path)},
        )
    payload = json.loads(checksum_path.read_text(encoding="utf-8"))
    recorded = str(payload.get("sha256", ""))
    actual = _digest(path)
    if recorded != actual:
        raise DutyloomError(
            ErrorCode.RESTORE_FAILED,
            "the backup does not match its recorded checksum",
            details={"recorded": recorded, "actual": actual},
        )
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = connection.execute("PRAGMA integrity_check").fetchall()
    finally:
        connection.close()
    problems = [str(row[0]) for row in rows if str(row[0]).lower() != "ok"]
    if problems:
        raise DutyloomError(
            ErrorCode.RESTORE_FAILED,
            "the backup failed its integrity check",
            details={"problems": problems[:5]},
        )
    return BackupInfo(
        path=path,
        byte_size=path.stat().st_size,
        sha256=actual,
        created_at=str(payload.get("created_at", "")),
        schema_version=_schema_version(path),
    )


def restore_backup(store: Store, source: Path) -> BackupInfo:
    """Replace the live database with a verified backup."""
    info = verify_backup(source)
    store.close()
    try:
        with (
            closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as origin,
            closing(sqlite3.connect(str(store.path))) as destination,
        ):
            origin.backup(destination)
    except sqlite3.Error as exc:
        raise DutyloomError(
            ErrorCode.RESTORE_FAILED,
            "the backup could not be written over the database",
            details={"source": str(source), "error": str(exc)},
        ) from exc
    store.path.chmod(0o600)
    store.connect()
    store.session("system").record(
        "database", str(store.path), "restore", {"source": str(source), "sha256": info.sha256}
    )
    return info
