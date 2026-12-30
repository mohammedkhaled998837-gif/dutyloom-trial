"""Crash telemetry: a local ledger by default, a collector when configured."""

from __future__ import annotations

from dutyloom.telemetry.capture import CaptureResult, capture
from dutyloom.telemetry.ledger import Crash, ledger_path, read, tally

__all__ = ["CaptureResult", "Crash", "capture", "ledger_path", "read", "tally"]
