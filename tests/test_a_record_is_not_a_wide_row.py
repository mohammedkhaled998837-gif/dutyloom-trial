"""A record whose fields are records is read as a column, not as a sixteen-column row.

`report cash` printed `received {"count": 1, "total": "$500.00"}` inside one cell, which wraps
into broken shards in an eighty-column terminal, and `declaration show` printed twenty-six
columns the same way. Neither is a reading of the record.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.cli.render import emit
from tests.conftest import CliResult


def _printed(payload: dict[str, object], fmt: str = "table") -> str:
    import io

    stream = io.StringIO()
    emit(payload, fmt=fmt, title="cash", stream=stream)
    return stream.getvalue()


class TestNestedFields:
    def test_a_nested_group_is_not_printed_inside_a_cell(self) -> None:
        text = _printed(
            {
                "month": "2026-03",
                "rows": [{"month": "2026-03", "received": {"count": 1, "total": "$500.00"}}],
            }
        )
        assert '{"count"' not in text, text
        assert "received" in text
        assert "count=1" in text, text

    def test_a_flat_list_is_still_a_table(self) -> None:
        text = _printed({"rows": [{"trader": "ACME", "outstanding": "$10.00"}]})
        assert "ACME" in text
        assert "$10.00" in text

    def test_the_key_value_layout_prints_one_field_a_line(self) -> None:
        text = _printed(
            {"declaration": "D1", "rows": [{"number": "D1", "state": "lodged", "currency": "EUR"}]},
            fmt="kv",
        )
        lines = [line for line in text.splitlines() if line.strip()]
        assert lines[0] == "cash"
        assert any(line.startswith("state") and "lodged" in line for line in lines), text
        assert any(line.startswith("currency") and "EUR" in line for line in lines), text

    def test_the_cash_report_reads_without_json_in_a_cell(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        # The command's own output, through the same renderer a person's terminal gets.
        payload = cli("report", "cash", "--month", "2026-03").payload
        assert payload is not None
        text = _printed(payload)
        assert '{"count"' not in text, text
