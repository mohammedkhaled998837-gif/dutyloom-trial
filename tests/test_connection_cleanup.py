"""Check connection lifetimes directly, independent of when garbage collection runs."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from scripts.scale_check import _sql

from dutyloom.cli.context import build_context
from dutyloom.config import Settings
from dutyloom.io.backup import create_backup, restore_backup
from dutyloom.store.db import Store
from dutyloom.store.migrations import apply_migrations


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[sqlite3.Connection]]:
    opened: list[sqlite3.Connection] = []
    connect = sqlite3.connect

    def track(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connection = connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", track)
    try:
        yield opened
    finally:
        for connection in opened:
            connection.close()


def assert_closed(connections: list[sqlite3.Connection]) -> None:
    assert connections
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


@pytest.mark.parametrize("restore", [False, True], ids=["backup", "restore"])
def test_snapshot_connections_close(
    tmp_path: Path, connections: list[sqlite3.Connection], restore: bool
) -> None:
    target = tmp_path / "snapshot.db"
    with Store(tmp_path / "live.db") as store:
        apply_migrations(store)
        create_backup(store, target)
        if restore:
            restore_backup(store, target)
        assert store.read("tester").count("SELECT 1") == 1
    assert_closed(connections)


def test_failed_setup_closes_connection(tmp_path: Path, connections: list[sqlite3.Connection]) -> None:
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a SQLite database" * 10)
    with pytest.raises(sqlite3.DatabaseError):
        Store(path).connect()
    assert_closed(connections)


def test_failed_migration_closes_connection(
    tmp_path: Path, connections: list[sqlite3.Connection], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(store: Store, *, actor: str) -> None:
        raise RuntimeError("migration failed")

    monkeypatch.setattr("dutyloom.cli.context.apply_migrations", fail)
    app = build_context(Settings(db_path=tmp_path / "live.db", actor="tester"))
    with pytest.raises(RuntimeError, match="migration failed"):
        app.prepare()
    assert_closed(connections)


def test_scale_query_closes_connection(tmp_path: Path, connections: list[sqlite3.Connection]) -> None:
    assert _sql(tmp_path / "scale.db", "SELECT 1") == 1
    assert_closed(connections)
