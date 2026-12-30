"""Dutyloom: customs declaration and duty assessment for freight brokers.

The package is layered and imports point one way only:

``spec`` (declarations) -> ``store`` (persistence) -> ``domain`` (rules) -> ``cli`` (transport).

``reports`` and ``io`` sit beside ``domain`` and read through the store. Nothing
below ``cli`` prints or exits; a failure is a :class:`dutyloom.errors.DutyloomError`
carrying a stable code and the exit status the CLI should use.
"""

from dutyloom.version import __version__

__all__ = ["__version__"]
