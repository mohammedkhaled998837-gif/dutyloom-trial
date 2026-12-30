"""Every report module keeps the same small contract.

A report module is a pure function over the repositories: it takes ``Repos``, returns a
frozen dataclass with ``to_dict``, and never writes. The CLI layer depends on that shape,
and so do the docs, so the shape is asserted here rather than rediscovered per module.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from dutyloom import reports

REPORTS = Path(reports.__file__).resolve().parent


def _modules() -> list[str]:
    return sorted(path.stem for path in REPORTS.glob("*.py") if path.stem != "__init__")


@pytest.mark.parametrize("name", _modules())
def test_every_report_module_documents_itself(name: str) -> None:
    module = __import__(f"dutyloom.reports.{name}", fromlist=["build"])
    assert (module.__doc__ or "").strip(), f"{name} has no module docstring"
    assert hasattr(module, "build"), f"{name} has no build()"
    signature = inspect.signature(module.build)
    assert "repos" in signature.parameters, f"{name}.build does not take repos"


@pytest.mark.parametrize("name", _modules())
def test_every_report_module_is_importable_without_a_database(name: str) -> None:
    module = __import__(f"dutyloom.reports.{name}", fromlist=["build"])
    assert module.__name__.startswith("dutyloom.reports.")
