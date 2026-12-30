"""The audit export chain: writing it, and catching an edit afterwards."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.audit_export import GENESIS, chain_hash, verify_audit_export
from tests.conftest import CliResult


def _exported(cli: Callable[..., CliResult], path: Path) -> dict[str, Any]:
    result = cli("audit", "export", str(path))
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload["rows"][0]


def _records(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class TestChainHash:
    def test_the_same_inputs_always_hash_the_same(self) -> None:
        payload = {"a": 1, "b": [2, 3]}
        assert chain_hash(GENESIS, payload) == chain_hash(GENESIS, payload)

    def test_a_different_predecessor_changes_the_hash(self) -> None:
        payload = {"a": 1}
        assert chain_hash(GENESIS, payload) != chain_hash("f" * 64, payload)

    def test_key_order_does_not_change_the_hash(self) -> None:
        assert chain_hash(GENESIS, {"a": 1, "b": 2}) == chain_hash(GENESIS, {"b": 2, "a": 1})


class TestExport:
    def test_the_export_chains_every_event_and_ends_with_a_manifest(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        summary = _exported(cli, path)
        records = _records(path)
        assert records[-1]["kind"] == "manifest"
        assert records[-1]["rows"] == len(records) - 1
        assert records[-1]["root_hash"] == summary["root_hash"]
        assert int(summary["rows"]) == len(records) - 1

    def test_the_first_record_starts_from_genesis(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        _exported(cli, path)
        assert _records(path)[0]["prev"] == GENESIS

    def test_an_export_can_be_narrowed_to_one_entity(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        result = cli("audit", "export", str(path), "--entity", "trader")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert int(result.payload["rows"][0]["rows"]) >= 1

    def test_a_limit_outside_the_range_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        assert cli("audit", "export", str(tmp_path / "a.jsonl"), "--limit", "0").code == 2

    def test_a_backwards_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        result = cli(
            "audit",
            "export",
            str(tmp_path / "a.jsonl"),
            "--since",
            "2026-06-01T00:00:00Z",
            "--until",
            "2026-01-01T00:00:00Z",
        )
        assert result.code == 2


class TestVerify:
    def test_an_untouched_export_verifies(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        summary = _exported(cli, path)
        verdict = verify_audit_export(path)
        assert verdict.intact is True
        assert verdict.root_hash == summary["root_hash"]
        assert cli("audit", "verify", str(path)).code == 0

    def test_an_edited_record_is_caught(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        _exported(cli, path)
        records = _records(path)
        event = records[0]["event"]
        assert isinstance(event, dict)
        event["actor"] = "someone-else"
        records[0]["event"] = event
        path.write_text(
            "\n".join(json.dumps(record, sort_keys=True, separators=(",", ":")) for record in records) + "\n",
            encoding="utf-8",
        )
        verdict = verify_audit_export(path)
        assert verdict.intact is False
        assert verdict.broken_at == 1
        assert cli("audit", "verify", str(path)).code == 1

    def test_a_removed_manifest_is_caught(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        _exported(cli, path)
        records = _records(path)
        path.write_text(
            "\n".join(json.dumps(record, sort_keys=True) for record in records[:-1]) + "\n",
            encoding="utf-8",
        )
        verdict = verify_audit_export(path)
        assert verdict.intact is False
        assert "manifest" in verdict.reason

    def test_a_line_that_is_not_json_is_reported(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "audit.jsonl"
        _exported(cli, path)
        path.write_text(path.read_text(encoding="utf-8") + "not json\n", encoding="utf-8")
        verdict = verify_audit_export(path)
        assert verdict.intact is False
        assert verdict.reason.endswith("is not JSON")

    def test_a_missing_file_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(DutyloomError) as caught:
            verify_audit_export(tmp_path / "nothing.jsonl")
        assert caught.value.code is ErrorCode.FILE_UNREADABLE
