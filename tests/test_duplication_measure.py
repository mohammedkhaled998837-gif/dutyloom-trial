"""The duplication measurement: what it counts, and that it never blocks."""

from __future__ import annotations

from pathlib import Path

from dutyloom.quality.duplication import measure, tokens_of

COPIED = """
def add(left: int, right: int) -> int:
    total = left + right
    total = total + 1
    total = total + 2
    total = total + 3
    total = total + 4
    total = total + 5
    total = total + 6
    total = total + 7
    total = total + 8
    total = total + 9
    total = total + 10
    total = total + 11
    total = total + 12
    total = total + 13
    total = total + 14
    total = total + 15
    total = total + 16
    total = total + 17
    total = total + 18
    total = total + 19
    total = total + 20
    return total
"""


class TestTokens:
    def test_comments_and_docstrings_are_not_tokens(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text('"""A docstring."""\n\n# a comment\nx = 1\n', encoding="utf-8")
        assert tokens_of(path) == ["x", "=", "1"]

    def test_a_broken_file_is_still_measured(self, tmp_path: Path) -> None:
        path = tmp_path / "broken.py"
        path.write_text("def broken(:\n    pass\n", encoding="utf-8")
        assert tokens_of(path)


class TestMeasure:
    def test_a_copied_function_is_a_repeated_block(self, tmp_path: Path) -> None:
        (tmp_path / "one.py").write_text(COPIED, encoding="utf-8")
        (tmp_path / "two.py").write_text(COPIED, encoding="utf-8")
        report = measure([tmp_path])
        assert report.blocks > 0
        assert report.pairs == 1

    def test_two_different_files_share_nothing(self, tmp_path: Path) -> None:
        (tmp_path / "one.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
        (tmp_path / "two.py").write_text("def f() -> int:\n    return 42\n", encoding="utf-8")
        report = measure([tmp_path])
        assert report.blocks == 0
        assert report.pairs == 0

    def test_the_share_is_reported_against_its_cap(self, tmp_path: Path) -> None:
        (tmp_path / "one.py").write_text(COPIED, encoding="utf-8")
        (tmp_path / "two.py").write_text(COPIED, encoding="utf-8")
        payload = measure([tmp_path]).to_dict()
        assert 0 < float(str(payload["block_share"])) <= 1
        assert payload["block_share_cap"]
        assert isinstance(payload["over_cap"], bool)
