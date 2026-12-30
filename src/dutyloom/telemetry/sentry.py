"""Forwarding crashes to a Sentry-compatible collector, when one is configured.

Nothing here runs unless ``DUTYLOOM_SENTRY_DSN`` is set. The DSN is read at
runtime on every crash, the envelope is built from the same :class:`Crash` the
local ledger wrote, and the transport is a parameter so a test can assert on the
payload without a network. Sending is best effort: a collector that is down must
never turn a broken command into a hung one, so the request is short and every
failure is swallowed after being counted.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from dutyloom.telemetry.ledger import Crash

SENTRY_DSN_ENV = "DUTYLOOM_SENTRY_DSN"
SENTRY_ENVIRONMENT_ENV = "DUTYLOOM_SENTRY_ENVIRONMENT"
DEFAULT_TIMEOUT_SECONDS = 3.0

Transport = Callable[[str, bytes, dict[str, str]], int]


@dataclass(frozen=True)
class Dsn:
    """The parts of a Sentry DSN that decide where an event goes."""

    public_key: str
    host: str
    project_id: str
    scheme: str = "https"

    @property
    def store_url(self) -> str:
        return f"{self.scheme}://{self.host}/api/{self.project_id}/store/"

    @property
    def auth_header(self) -> str:
        return f"Sentry sentry_version=7, sentry_client=dutyloom/1, sentry_key={self.public_key}"

    @classmethod
    def parse(cls, raw: str) -> Dsn | None:
        """Read a DSN, or ``None`` when it is not usable.

        A malformed DSN is a configuration mistake, and refusing to start over it
        would be worse than running without a collector.
        """
        parsed = urlparse(raw.strip())
        if parsed.scheme not in {"http", "https"}:
            return None
        if not parsed.netloc or not parsed.username:
            return None
        project = parsed.path.strip("/")
        if not project:
            return None
        return cls(
            public_key=parsed.username,
            host=parsed.netloc.rsplit("@", 1)[-1],
            project_id=project,
            scheme=parsed.scheme,
        )


def configured_dsn(env: dict[str, str] | None = None) -> Dsn | None:
    source = os.environ if env is None else env
    raw = source.get(SENTRY_DSN_ENV, "").strip()
    return Dsn.parse(raw) if raw else None


def build_event(crash: Crash, *, environment: str = "production") -> dict[str, Any]:
    """The event body a Sentry-compatible collector expects."""
    return {
        "event_id": crash.fingerprint,
        "timestamp": crash.occurred_at.isoformat(),
        "platform": "python",
        "level": "error",
        "environment": environment,
        "logger": "dutyloom",
        "message": crash.message,
        "fingerprint": [crash.fingerprint],
        "tags": {"kind": crash.kind, "where": crash.where, "argv": " ".join(crash.argv)[:200]},
        "exception": {
            "values": [
                {
                    "type": crash.kind,
                    "value": crash.message,
                    "stacktrace": {"frames": [{"filename": crash.where}]},
                }
            ]
        },
        "extra": {"traceback": crash.traceback_text},
    }


def _post(url: str, body: bytes, headers: dict[str, str]) -> int:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
        return int(response.status)


def capture(
    crash: Crash,
    *,
    dsn: Dsn | None = None,
    environment: str = "production",
    transport: Transport | None = None,
) -> bool:
    """Send one crash. Returns whether a collector accepted it."""
    target = dsn or configured_dsn()
    if target is None:
        return False
    body = json.dumps(build_event(crash, environment=environment)).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Sentry-Auth": target.auth_header}
    sender = transport or _post
    try:
        status = sender(target.store_url, body, headers)
    except (urllib.error.URLError, OSError, ValueError):
        return False
    return 200 <= status < 300
