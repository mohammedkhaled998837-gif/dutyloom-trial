"""Crash capture: the ledger, the collector and the handler that feeds both."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from dutyloom.cli import app as cli_app
from dutyloom.clock import UTC
from dutyloom.telemetry import capture, ledger, sentry

MOMENT = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


class BoomError(RuntimeError):
    """A failure with nothing special about it."""


def _raise(message: str = "declaration DECL-01 vanished") -> BoomError:
    try:
        raise BoomError(message)
    except BoomError as exc:
        return exc


class TestLedger:
    def test_a_crash_is_written_and_read_back(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        crash = ledger.record(_raise(), argv=("declaration", "show"), occurred_at=MOMENT, path=path)
        assert path.exists()
        rows = ledger.read(path=path)
        assert len(rows) == 1
        assert rows[0].fingerprint == crash.fingerprint
        assert rows[0].kind == "BoomError"
        assert rows[0].argv == ("declaration", "show")
        assert "BoomError" in rows[0].traceback_text

    def test_two_runs_of_one_bug_share_a_fingerprint(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        first = ledger.record(_raise("payment PAY-01 not found"), path=path)
        second = ledger.record(_raise("payment PAY-02 not found"), path=path)
        assert first.fingerprint == second.fingerprint

    def test_different_bugs_do_not_share_a_fingerprint(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        first = ledger.record(_raise("payment PAY-01 not found"), path=path)
        second = ledger.record(ValueError("something else entirely"), path=path)
        assert first.fingerprint != second.fingerprint

    def test_the_newest_crash_comes_first(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        ledger.record(_raise("first"), path=path)
        ledger.record(ValueError("second"), path=path)
        assert ledger.read(path=path)[0].kind == "ValueError"

    def test_a_missing_ledger_is_an_empty_list(self, tmp_path: Path) -> None:
        assert ledger.read(path=tmp_path / "nothing.jsonl") == []

    def test_a_corrupt_line_does_not_hide_the_rest(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        ledger.record(_raise(), path=path)
        with path.open("a", encoding="utf-8") as handle:
            handle.write("{not json\n")
        assert len(ledger.read(path=path)) == 1

    def test_the_tally_counts_repeats(self, tmp_path: Path) -> None:
        path = tmp_path / "errors.jsonl"
        for _ in range(3):
            ledger.record(_raise("same bug"), path=path)
        ledger.record(ValueError("other bug"), path=path)
        counts = ledger.tally(path=path)
        assert list(counts.values()) == [3, 1]

    def test_the_ledger_sits_beside_the_database(self) -> None:
        assert ledger.ledger_path({"DUTYLOOM_DB_PATH": "/data/books.db"}) == Path(
            "/data/books.db.errors.jsonl"
        )
        assert ledger.ledger_path({"DUTYLOOM_ERROR_LOG": "/logs/e.jsonl"}) == Path("/logs/e.jsonl")


class TestSentryTransport:
    def test_a_dsn_is_parsed_into_a_store_url(self) -> None:
        dsn = sentry.Dsn.parse("https://abc123@collector.example.com/42")
        assert dsn is not None
        assert dsn.store_url == "https://collector.example.com/api/42/store/"
        assert "sentry_key=abc123" in dsn.auth_header

    @pytest.mark.parametrize(
        "raw",
        ["", "not-a-dsn", "https://collector.example.com/42", "ftp://abc@host/1"],
    )
    def test_a_bad_dsn_is_refused(self, raw: str) -> None:
        assert sentry.Dsn.parse(raw) is None

    def test_nothing_is_sent_without_a_dsn(self, tmp_path: Path) -> None:
        sent: list[str] = []

        def transport(url: str, body: bytes, headers: dict[str, str]) -> int:
            sent.append(url)
            return 200

        crash = ledger.record(_raise(), path=tmp_path / "e.jsonl")
        assert sentry.capture(crash, dsn=None, transport=transport) is False
        assert sent == []

    def test_a_configured_dsn_sends_one_event(self, tmp_path: Path) -> None:
        crash = ledger.record(
            _raise("payment PAY-01 not found"), argv=("payments", "show"), path=tmp_path / "e.jsonl"
        )
        seen: list[tuple[str, dict[str, object], dict[str, str]]] = []

        def transport(url: str, body: bytes, headers: dict[str, str]) -> int:
            seen.append((url, json.loads(body), headers))
            return 200

        dsn = sentry.Dsn.parse("https://key@collector.example.com/7")
        assert sentry.capture(crash, dsn=dsn, transport=transport) is True
        assert len(seen) == 1
        url, event, headers = seen[0]
        assert url.endswith("/api/7/store/")
        assert event["fingerprint"] == [crash.fingerprint]
        assert headers["X-Sentry-Auth"].startswith("Sentry sentry_version=7")

    def test_a_failing_collector_is_not_fatal(self, tmp_path: Path) -> None:
        crash = ledger.record(_raise(), path=tmp_path / "e.jsonl")
        dsn = sentry.Dsn.parse("https://key@collector.example.com/7")

        def transport(url: str, body: bytes, headers: dict[str, str]) -> int:
            raise OSError("collector unreachable")

        assert sentry.capture(crash, dsn=dsn, transport=transport) is False


class TestCrashHandler:
    def test_an_unexpected_failure_is_recorded_and_explained(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ledger_file = tmp_path / "errors.jsonl"
        monkeypatch.setenv("DUTYLOOM_ERROR_LOG", str(ledger_file))
        monkeypatch.setenv("DUTYLOOM_ACTOR", "tester")
        monkeypatch.setenv("DUTYLOOM_DB_PATH", str(tmp_path / "books.db"))
        monkeypatch.delenv("DUTYLOOM_SENTRY_DSN", raising=False)

        def explode(*args: object, **kwargs: object) -> int:
            raise BoomError("the ledger lost a row")

        monkeypatch.setattr(cli_app, "cli", type("Stub", (), {"main": staticmethod(explode)}))
        status = cli_app.main(["declarations", "show", "DECL-1"])

        captured = capsys.readouterr()
        assert status == 2
        assert "internal error" in captured.err
        assert "dutyloom errors show" in captured.err
        rows = ledger.read(path=ledger_file)
        assert len(rows) == 1
        assert rows[0].kind == "BoomError"
        assert rows[0].argv == ("declarations", "show", "DECL-1")

    def test_capture_reports_whether_the_crash_was_forwarded(self, tmp_path: Path) -> None:
        def transport(url: str, body: bytes, headers: dict[str, str]) -> int:
            return 500

        result = capture(_raise(), path=tmp_path / "e.jsonl", transport=transport)
        assert result.crash.kind == "BoomError"
        assert result.forwarded is False
