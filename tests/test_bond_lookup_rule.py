"""A bond reference is trimmed where it is looked up, not in every caller.

Two command modules carried their own `_bond_of` wrapper and two more trimmed the reference
themselves. `BondRepo.require_by_reference` already trims, so the wrappers were four copies of a
rule that had moved down to the store.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult
from tests.factories import Factories


class TestOneLookup:
    def test_no_module_carries_its_own_bond_lookup(self) -> None:
        root = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
        holders = sorted(
            str(path.relative_to(root))
            for path in root.rglob("*.py")
            if "_bond_of(" in path.read_text(encoding="utf-8")
        )
        assert holders == []

    def test_the_store_trims_the_reference(self, cli: Callable[..., CliResult], make: Factories) -> None:
        reference = make.bond()
        assert cli("bond", "show", f"  {reference}  ").code == 0
        assert cli("bond", "show", reference).code == 0
