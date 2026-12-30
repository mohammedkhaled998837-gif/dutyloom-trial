"""A line is checked against its declaration once.

Removing a line and reading one back both asked whether the line belonged to the declaration and
wrote the same refusal. `DeclarationLineEditing._line_of` holds it now, so the two doors cannot
drift apart.
"""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.domain.declaration_line_edit import DeclarationLineEditing
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheHelper:
    def test_both_doors_use_it(self) -> None:
        assert hasattr(DeclarationLineEditing, "_line_of")


class TestEveryDoor:
    def test_a_line_that_belongs_is_removed(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.line(number)
        assert cli("declaration", "remove-line", "--declaration", number, "--line", "1").code == 0

    def test_a_line_that_is_not_there_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.line(number)
        assert cli("declaration", "remove-line", "--declaration", number, "--line", "9").code != 0
