"""Append-only schema migrations with a contiguity check.

A migration is a numbered, named block of SQL. Numbers start at 1 and never
have gaps: a gap means someone deleted a migration that may already have run
somewhere, and the store refuses to start rather than guess. Each applied
migration is recorded with a checksum, so editing a released migration is
detected on the next start instead of silently diverging.

The blocks themselves live in :mod:`dutyloom.store.schema`; this module is the
logic that applies them and the checks that refuse a broken history.
"""

from __future__ import annotations

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.spec.common import text_of
from dutyloom.store.db import Store
from dutyloom.store.schema import MIGRATIONS, SCHEMA_TABLE, Migration

__all__ = [
    "MIGRATIONS",
    "SCHEMA_TABLE",
    "Migration",
    "applied_versions",
    "apply_migrations",
    "latest_version",
    "verify_contiguity",
]


def latest_version() -> int:
    return max(migration.version for migration in MIGRATIONS)


def verify_contiguity(migrations: tuple[Migration, ...] = MIGRATIONS) -> None:
    """Refuse a registry whose versions do not run 1..n without gaps or duplicates."""
    versions = sorted(migration.version for migration in migrations)
    expected = list(range(1, len(versions) + 1))
    if versions != expected:
        raise DutyloomError(
            ErrorCode.MIGRATION_GAP,
            "migration versions must run 1..n without gaps",
            details={"versions": versions},
        )


def applied_versions(store: Store) -> dict[int, str]:
    """Return ``{version: checksum}`` for migrations already applied."""
    session = store.session("system")
    exists = session.query_one(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    )
    if exists is None:
        return {}
    rows = session.query("SELECT version, checksum FROM schema_migrations ORDER BY version")
    return {int(row["version"]): text_of(row, "checksum") for row in rows}


def apply_migrations(store: Store, *, actor: str = "system") -> list[int]:
    """Apply every pending migration in one transaction and return the versions applied."""
    verify_contiguity()
    already = applied_versions(store)
    pending = [migration for migration in MIGRATIONS if migration.version not in already]
    for version, checksum in already.items():
        known = next(m for m in MIGRATIONS if m.version == version)
        if known.checksum() != checksum:
            raise DutyloomError(
                ErrorCode.MIGRATION_FAILED,
                "an applied migration was edited after release",
                details={"version": version},
            )
    if not pending:
        return []
    applied: list[int] = []
    with store.transaction(actor) as session:
        for migration in pending:
            for statement in migration.statements:
                session.execute(statement)
            session.execute(
                "INSERT INTO schema_migrations (version, name, checksum, applied_at) VALUES (?, ?, ?, ?)",
                (
                    migration.version,
                    migration.name,
                    migration.checksum(),
                    format_instant(store.clock.now()),
                ),
            )
            applied.append(migration.version)
        session.record(
            "schema",
            "schema_migrations",
            "migrate",
            {"applied": applied, "latest": latest_version()},
        )
    return applied
