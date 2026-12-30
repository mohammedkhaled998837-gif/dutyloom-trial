"""Identifier generation and validation.

Identifiers are prefixed Crockford base32 strings: a 48-bit millisecond
timestamp then 80 bits of randomness, 26 characters in total. They sort by
creation time and cannot collide when two databases are merged.

Randomness is injected, so tests pin it and the tool never touches the global
random state.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from dutyloom.clock import UTC
from dutyloom.errors import DutyloomError, ErrorCode

ALPHABET: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
TIME_CHARS: Final = 10
RANDOM_CHARS: Final = 16
BODY_LENGTH: Final = TIME_CHARS + RANDOM_CHARS
_PREFIX_PATTERN = re.compile(r"^[a-z][a-z0-9]{1,7}$")
_ID_PATTERN = re.compile(rf"^[a-z][a-z0-9]{{1,7}}_[{ALPHABET}]{{{BODY_LENGTH}}}$")


class EntityPrefix:
    """The prefixes the store understands, one per entity."""

    TRADER = "trd"
    HEADING = "hdg"
    PROGRAM = "prg"
    QUOTA = "qta"
    FX_RATE = "fxr"
    SHIPMENT = "shp"
    DECLARATION = "dcl"
    DECLARATION_LINE = "dln"
    ASSESSMENT = "asm"
    ASSESSMENT_LINE = "ali"
    PAYMENT = "pay"
    BOND = "bnd"
    TRANSIT = "trn"
    DRAWBACK = "drb"
    LICENCE = "lic"
    AUDIT = "aud"
    PLAN = "pln"
    REFUND = "rfd"
    INSTALMENT = "ins"
    MIGRATION = "mig"
    WRITE_OFF = "wro"
    CREDIT_REFUND = "crf"
    DISPUTE = "dsp"
    DISPUTE_NOTE = "dsn"
    WAIVER = "wvr"
    DOCUMENT = "doc"

    @classmethod
    def all(cls) -> tuple[str, ...]:
        return (
            cls.TRADER,
            cls.HEADING,
            cls.PROGRAM,
            cls.QUOTA,
            cls.FX_RATE,
            cls.SHIPMENT,
            cls.DECLARATION,
            cls.DECLARATION_LINE,
            cls.ASSESSMENT,
            cls.ASSESSMENT_LINE,
            cls.PAYMENT,
            cls.BOND,
            cls.TRANSIT,
            cls.DRAWBACK,
            cls.LICENCE,
            cls.AUDIT,
            cls.MIGRATION,
            cls.WRITE_OFF,
            cls.CREDIT_REFUND,
            cls.DISPUTE,
            cls.DISPUTE_NOTE,
            cls.DOCUMENT,
        )


def _encode_time(milliseconds: int) -> str:
    if milliseconds < 0 or milliseconds >= 1 << 48:
        raise DutyloomError(
            ErrorCode.INVALID_IDENTIFIER,
            "timestamp does not fit an identifier",
            details={"milliseconds": milliseconds},
        )
    out = []
    value = milliseconds
    for _ in range(TIME_CHARS):
        out.append(ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def _encode_random(raw: bytes) -> str:
    if len(raw) != RANDOM_CHARS:
        raise DutyloomError(
            ErrorCode.INVALID_IDENTIFIER,
            "random part must be exactly 16 bytes",
            details={"bytes": len(raw)},
        )
    return "".join(ALPHABET[byte & 31] for byte in raw)


@dataclass(frozen=True)
class IdFactory:
    """Builds identifiers for one entity prefix from an injected random source."""

    prefix: str
    random_bytes: Callable[[int], bytes] = secrets.token_bytes

    def __post_init__(self) -> None:
        if not _PREFIX_PATTERN.match(self.prefix):
            raise DutyloomError(
                ErrorCode.INVALID_IDENTIFIER,
                "identifier prefix must be 2-8 lowercase alphanumeric characters",
                details={"prefix": self.prefix},
            )

    def new(self, instant: datetime | None = None) -> str:
        """Build a fresh identifier, ordered by the instant it was made."""
        moment = (instant or datetime.now(tz=UTC)).astimezone(UTC)
        milliseconds = int(moment.timestamp() * 1000)
        body = _encode_time(milliseconds) + _encode_random(self.random_bytes(RANDOM_CHARS))
        return f"{self.prefix}_{body}"


def is_valid_identifier(value: str) -> bool:
    """True when the text has the shape of an identifier this tool issues."""
    return bool(_ID_PATTERN.match(value))


def require_identifier(value: str, *, expected_prefix: str | None = None) -> str:
    """Validate an identifier, optionally pinning the entity it belongs to."""
    if not isinstance(value, str) or not _ID_PATTERN.match(value):
        raise DutyloomError(
            ErrorCode.INVALID_IDENTIFIER,
            "identifier is malformed",
            details={"value": repr(value)},
        )
    if expected_prefix is not None and not value.startswith(f"{expected_prefix}_"):
        raise DutyloomError(
            ErrorCode.INVALID_IDENTIFIER,
            f"expected an identifier for {expected_prefix}",
            details={"value": value, "expected_prefix": expected_prefix},
        )
    return value


def identifier_time(value: str) -> datetime:
    """Recover the creation instant encoded in an identifier."""
    require_identifier(value)
    body = value.split("_", 1)[1][:TIME_CHARS]
    milliseconds = 0
    for char in body:
        milliseconds = (milliseconds << 5) | ALPHABET.index(char)
    return datetime.fromtimestamp(milliseconds / 1000, tz=UTC)
