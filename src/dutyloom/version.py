"""The single source of truth for the running version."""

from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from pathlib import Path

DISTRIBUTION_NAME = "dutyloom"
_PROJECT_FILE = Path(__file__).resolve().parents[2] / "pyproject.toml"
_VERSION_LINE = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)
_FALLBACK_VERSION = "0.0.0+unknown"


def _version_from_source_tree() -> str:
    """Read the version from pyproject.toml when the package is not installed.

    Running from a checkout is the normal case for a contributor, and reporting a
    stale hardcoded number there is how a released version and `--version` drift
    apart without anyone noticing.
    """
    try:
        text = _PROJECT_FILE.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_VERSION
    found = _VERSION_LINE.search(text)
    return found.group(1) if found else _FALLBACK_VERSION


def current_version() -> str:
    """Return the installed distribution version, falling back for source trees."""
    try:
        return distribution_version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return _version_from_source_tree()


__version__ = current_version()
