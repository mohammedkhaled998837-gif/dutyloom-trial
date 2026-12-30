"""Exporting the audit trail as a chain an auditor can check later.

An audit trail is only worth as much as the reader's confidence that nothing was
edited after the fact. The export writes one JSON object per line, oldest first,
and each line carries the hash of the line before it plus a hash of itself, so a
single changed character breaks every hash after it. The last line is a manifest
naming the root hash and the row count, which is the value an auditor records
and compares on a later visit.

The chain is computed at export time from the rows the database holds. It is not
a substitute for protecting the database itself, and the manifest says so, so
nobody mistakes it for one.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.paths import require_writable
from dutyloom.store.audit_repo import AuditFilter

GENESIS: str = "0" * 64
MAX_EXPORT_ROWS: int = 50_000


@dataclass(frozen=True)
class AuditExportResult:
    """Where the export went and what the auditor should record."""

    path: Path
    rows: int
    root_hash: str

    def to_dict(self) -> dict[str, object]:
        return {"path": str(self.path), "rows": self.rows, "root_hash": self.root_hash}


@dataclass(frozen=True)
class AuditVerification:
    """The result of re-checking an exported chain."""

    path: Path
    rows: int
    intact: bool
    broken_at: int | None = None
    reason: str = ""
    root_hash: str = GENESIS

    def to_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "rows": self.rows,
            "intact": self.intact,
            "broken_at": self.broken_at,
            "reason": self.reason,
            "root_hash": self.root_hash,
        }


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def chain_hash(previous: str, payload: dict[str, Any]) -> str:
    """The hash that binds one record to the record before it."""
    digest = hashlib.sha256()
    digest.update(previous.encode("ascii"))
    digest.update(_canonical(payload).encode("utf-8"))
    return digest.hexdigest()


def export_audit(
    repos: Repos,
    path: Path,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    entity: str | None = None,
    limit: int = MAX_EXPORT_ROWS,
    force: bool = False,
) -> AuditExportResult:
    """Write the audit trail as a hash-chained JSON Lines file."""
    if limit < 1 or limit > MAX_EXPORT_ROWS:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"an audit export holds between 1 and {MAX_EXPORT_ROWS} rows",
            details={"limit": limit},
        )
    if since is not None and until is not None and since > until:
        raise DutyloomError(
            ErrorCode.INVALID_PERIOD,
            "the export window ends before it starts",
            details={"since": since.isoformat(), "until": until.isoformat()},
        )
    events = repos.audit.all(AuditFilter(entity=entity, since=since, limit=limit))
    ordered = sorted(events, key=lambda event: (event.at, event.id))
    if until is not None:
        ordered = [event for event in ordered if event.at <= until]
    previous = GENESIS
    lines: list[str] = []
    for sequence, event in enumerate(ordered, start=1):
        payload = event.to_dict()
        digest = chain_hash(previous, payload)
        record: dict[str, Any] = {
            "seq": sequence,
            "event": payload,
            "prev": previous,
            "hash": digest,
        }
        previous = digest
        lines.append(_canonical(record))
    manifest = {
        "kind": "manifest",
        "rows": len(ordered),
        "root_hash": previous,
        "chain": "sha256 over the previous hash and the canonical event",
        "note": "the chain proves the export is unedited; it does not protect the database itself",
    }
    lines.append(_canonical(manifest))
    require_writable(path, force=force)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return AuditExportResult(path=path, rows=len(ordered), root_hash=previous)


def _read_records(path: Path) -> tuple[list[dict[str, Any]], AuditVerification | None]:
    """Parse the file, or describe the first line that cannot be parsed."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise DutyloomError(
            ErrorCode.FILE_UNREADABLE,
            "could not read the export",
            details={"path": str(path), "error": str(exc)},
        ) from exc
    records: list[dict[str, Any]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            return records, AuditVerification(
                path=path,
                rows=len(records),
                intact=False,
                broken_at=number,
                reason=f"line {number} is not JSON",
            )
        if not isinstance(parsed, dict):
            return records, AuditVerification(
                path=path,
                rows=len(records),
                intact=False,
                broken_at=number,
                reason=f"line {number} is not an object",
            )
        records.append(parsed)
    if not records or records[-1].get("kind") != "manifest":
        return records, AuditVerification(
            path=path,
            rows=max(len(records) - 1, 0),
            intact=False,
            reason="the manifest is missing",
        )
    return records, None


def _walk_chain(path: Path, records: list[dict[str, Any]]) -> AuditVerification:
    """Recompute every hash and compare the last one to the manifest."""
    previous = GENESIS
    for index, record in enumerate(records[:-1], start=1):
        event = record.get("event")
        if not isinstance(event, dict) or record.get("prev") != previous:
            return AuditVerification(
                path=path,
                rows=index - 1,
                intact=False,
                broken_at=index,
                reason="the chain does not link at this record",
            )
        recomputed = chain_hash(previous, event)
        if record.get("hash") != recomputed:
            return AuditVerification(
                path=path,
                rows=index - 1,
                intact=False,
                broken_at=index,
                reason="this record's content does not match its hash",
            )
        previous = recomputed
    manifest = records[-1]
    rows = len(records) - 1
    if manifest.get("rows") != rows or manifest.get("root_hash") != previous:
        return AuditVerification(
            path=path,
            rows=rows,
            intact=False,
            reason="the manifest disagrees with the records",
        )
    return AuditVerification(path=path, rows=rows, intact=True, root_hash=previous)


def verify_audit_export(path: Path) -> AuditVerification:
    """Re-walk an exported chain and report the first record that does not fit."""
    records, failure = _read_records(path)
    if failure is not None:
        return failure
    return _walk_chain(path, records)


__all__ = [
    "GENESIS",
    "MAX_EXPORT_ROWS",
    "AuditExportResult",
    "AuditVerification",
    "chain_hash",
    "export_audit",
    "verify_audit_export",
]
