"""A row read from a query is read the way every repo reads one.

The unapplied list coerced its columns itself - `int(str(value))` for the money and
`datetime.fromisoformat` for the instant - so a corrupt row read as a smaller number rather than
as a corrupt row. It asks `spec.common.int_of` and `instant_of`, like the repos do.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dutyloom.spec.common import instant_of, int_of
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheReaders:
    def test_an_integer_column_comes_back(self) -> None:
        assert int_of({"amount_cents": 1250}, "amount_cents") == 1250

    def test_an_instant_column_comes_back(self) -> None:
        assert instant_of({"at": "2026-03-02T09:00:00Z"}, "at").isoformat().startswith("2026-03-02")

    def test_a_string_where_an_integer_belongs_is_corrupt(self) -> None:
        import pytest

        from dutyloom.errors import DutyloomError, ErrorCode

        with pytest.raises(DutyloomError) as caught:
            int_of({"amount_cents": "1250"}, "amount_cents")
        assert caught.value.code is ErrorCode.DATABASE_CORRUPT


class TestTheReport:
    def test_the_unapplied_list_still_reads_its_rows(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.payment(amount="25.00")
        payload = cli("report", "unapplied").payload
        assert payload["payments"] == 1
        assert payload["rows"][0]["unapplied"] == "$25.00"


class TestTheWholeTree:
    """No module coerces a column with `int(str(...))` any more."""

    def test_the_lenient_coercion_is_gone(self) -> None:
        from pathlib import Path

        source_root = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
        offenders = [
            path.relative_to(source_root).as_posix()
            for path in source_root.rglob("*.py")
            if "int(str(" in path.read_text()
        ]
        assert offenders == [], f"these modules still coerce a column themselves: {offenders}"


class TestTheExport:
    """The export reads each column as what it is: text as text, a count as an integer."""

    def test_a_dispute_note_count_is_a_number(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        number = make.lodged()
        opened = cli("dispute", "open", "--declaration", number, "--reason", "classification challenged")
        assert opened.code == 0
        payload = cli("data", "export-disputes", str(tmp_path / "disputes.csv")).payload
        assert payload["rows"][0]["rows"] == 1

    def test_a_dispute_reason_is_text(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        number = make.lodged()
        cli("dispute", "open", "--declaration", number, "--reason", "classification challenged")
        written = tmp_path / "disputes.csv"
        cli("data", "export-disputes", str(written))
        text = written.read_text()
        assert "classification challenged" in text


class TestTheRatchet:
    """A row is read through `spec.common`, never by coercing the value inline."""

    def test_no_module_coerces_a_column(self) -> None:
        from pathlib import Path

        source_root = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
        offenders: list[str] = []
        for path in source_root.rglob("*.py"):
            if path.name == "common.py" and path.parent.name == "spec":
                continue
            text = path.read_text()
            if 'str(row["' in text or 'str(raw["' in text:
                offenders.append(path.relative_to(source_root).as_posix())
        # assessments.py reads its own spec rows, where the type is known from the schema.
        assert offenders in ([], ["spec/assessments.py"]), offenders


class TestTheReaderTakesBoth:
    """A repo hands back a sqlite row; a report's own query can hand back a dict."""

    def test_a_dict_reads_like_a_row(self) -> None:
        from dutyloom.spec.common import int_of, text_of

        row = {"reference": "SHP-1", "amount_cents": 1250}
        assert text_of(row, "reference") == "SHP-1"
        assert int_of(row, "amount_cents") == 1250

    def test_a_missing_column_is_corrupt_in_both(self) -> None:
        import pytest

        from dutyloom.errors import DutyloomError, ErrorCode
        from dutyloom.spec.common import text_of

        with pytest.raises(DutyloomError) as caught:
            text_of({}, "reference")
        assert caught.value.code is ErrorCode.DATABASE_CORRUPT
