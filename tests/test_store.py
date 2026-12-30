"""The store itself: migrations, transactions, SQL helpers and the audit choke point."""

from __future__ import annotations

import stat
import sys
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

from dutyloom.clock import FixedClock
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.store.db import Store
from dutyloom.store.migrations import (
    MIGRATIONS,
    applied_versions,
    apply_migrations,
    latest_version,
    verify_contiguity,
)
from dutyloom.store.sql import (
    SORTABLE_COLUMNS,
    escape_like,
    identifier,
    json_array,
    like_pattern,
    placeholders,
    sort_clause,
)
from tests.conftest import PINNED_NOW


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    with Store(tmp_path / "test.db", clock=FixedClock(PINNED_NOW)) as database:
        yield database


class TestMigrations:
    def test_applies_every_migration(self, store: Store) -> None:
        applied = apply_migrations(store)
        assert applied == [migration.version for migration in MIGRATIONS]
        assert applied_versions(store).keys() == set(applied)

    def test_is_idempotent(self, store: Store) -> None:
        apply_migrations(store)
        assert apply_migrations(store) == []

    def test_versions_are_contiguous(self) -> None:
        verify_contiguity()
        assert [migration.version for migration in MIGRATIONS] == list(range(1, latest_version() + 1))

    def test_a_gap_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            verify_contiguity((MIGRATIONS[0], MIGRATIONS[-1]))
        assert caught.value.code is ErrorCode.MIGRATION_GAP

    def test_editing_an_applied_migration_is_detected(
        self, store: Store, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        apply_migrations(store)
        import dutyloom.store.migrations as module

        tampered = module.Migration(
            version=1,
            name=MIGRATIONS[0].name,
            statements=(*MIGRATIONS[0].statements, "SELECT 1"),
        )
        monkeypatch.setattr(module, "MIGRATIONS", (tampered, *MIGRATIONS[1:]))
        with pytest.raises(DutyloomError) as caught:
            module.apply_migrations(store)
        assert caught.value.code is ErrorCode.MIGRATION_FAILED

    def test_database_file_is_private(self, tmp_path: Path) -> None:
        path = tmp_path / "test.db"
        with patch.object(Path, "chmod", autospec=True, side_effect=Path.chmod) as chmod:
            with Store(path, clock=FixedClock(PINNED_NOW)) as store:
                store.connect()
            chmod.assert_any_call(path, 0o600)
        if sys.platform == "win32":
            # Windows chmod controls the read-only flag, while ACLs govern access.
            assert not path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
            assert path.is_file()
        else:
            assert path.stat().st_mode & 0o777 == 0o600

    def test_integrity_check_is_clean(self, store: Store) -> None:
        apply_migrations(store)
        assert store.integrity_check() == []


class TestTransactions:
    def test_a_rollback_undoes_every_write(self, store: Store) -> None:
        apply_migrations(store)
        with pytest.raises(RuntimeError), store.transaction("tester") as session:
            session.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                ("a", "1", "2026-01-01T00:00:00Z"),
            )
            raise RuntimeError("boom")
        assert store.read("tester").count("SELECT COUNT(*) FROM settings") == 0

    def test_a_commit_persists(self, store: Store) -> None:
        apply_migrations(store)
        with store.transaction("tester") as session:
            session.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                ("a", "1", "2026-01-01T00:00:00Z"),
            )
        assert store.read("tester").count("SELECT COUNT(*) FROM settings") == 1

    def test_nested_transactions_join_the_outer_one(self, store: Store) -> None:
        apply_migrations(store)
        with pytest.raises(RuntimeError), store.transaction("tester") as outer:
            with store.transaction("tester") as inner:
                assert inner.depth == 2
                inner.execute(
                    "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                    ("a", "1", "2026-01-01T00:00:00Z"),
                )
            outer.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                ("b", "2", "2026-01-01T00:00:00Z"),
            )
            raise RuntimeError("boom")
        assert store.read("tester").count("SELECT COUNT(*) FROM settings") == 0

    def test_a_blank_actor_is_refused(self, store: Store) -> None:
        apply_migrations(store)
        with pytest.raises(DutyloomError) as caught:
            store.session("   ")
        assert caught.value.code is ErrorCode.ACTOR_REQUIRED

    def test_an_audit_event_records_the_session_actor(self, store: Store) -> None:
        apply_migrations(store)
        with store.transaction("desk.one") as session:
            event_id = session.record("thing", "1", "create", {"k": "v"})
        row = store.read("desk.one").query_one(
            "SELECT actor, entity, action FROM audit_events WHERE id = ?", (event_id,)
        )
        assert row is not None
        assert row["actor"] == "desk.one"
        assert row["entity"] == "thing"
        assert row["action"] == "create"


class TestSqlHelpers:
    def test_identifier_allowlist(self) -> None:
        assert identifier("name", allowed=SORTABLE_COLUMNS) == "name"

    def test_identifier_outside_the_allowlist_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            identifier("password", allowed=SORTABLE_COLUMNS)

    def test_identifier_injection_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            identifier("name; DROP TABLE traders", allowed=("name",))

    def test_sort_clause_defaults_to_ascending(self) -> None:
        assert sort_clause("name", "") == "name ASC"

    def test_sort_clause_descending(self) -> None:
        assert sort_clause("created_at", "desc") == "created_at DESC"

    def test_sort_clause_refuses_unknown_direction_safely(self) -> None:
        assert sort_clause("name", "sideways") == "name ASC"

    def test_like_escaping(self) -> None:
        assert escape_like("50%_off\\") == "50\\%\\_off\\\\"

    def test_like_pattern(self) -> None:
        assert like_pattern("ab") == "%ab%"

    def test_json_array(self) -> None:
        assert json_array(["a", "b"]) == '["a","b"]'

    def test_placeholders(self) -> None:
        assert placeholders(3) == "?, ?, ?"

    def test_placeholders_refuse_zero(self) -> None:
        with pytest.raises(DutyloomError):
            placeholders(0)
