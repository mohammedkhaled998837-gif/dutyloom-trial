"""Persisted configuration that affects money: tax rate and per-line fee.

These are settings rather than environment variables because they change the
assessment totals and therefore belong in the same database, transaction and
backup as the declarations they price. Every change is audited.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, refuse_negative_rate
from dutyloom.rates import Rate
from dutyloom.spec.common import text_of
from dutyloom.store.db import Session

TAX_RATE_KEY = "assessment.tax_rate_bp"
FEE_PER_LINE_KEY = "assessment.fee_per_line_cents"
DRAWBACK_RATE_KEY = "drawback.rate_bp"
DRAWBACK_WINDOW_KEY = "drawback.window_days"
WRITE_OFF_LIMIT_KEY = "writeoff.limit_cents"
HOLD_REVIEW_KEY = "declaration.hold_review_days"
LODGEMENT_WINDOW_KEY = "declaration.lodgement_window_days"
REQUIRED_DOCUMENTS_KEY = "declaration.required_documents"
HEADING_DOCUMENTS_KEY = "declaration.heading_documents"

#: How long a hold may sit before somebody has to look at it again. A hold stops the
#: goods, so the default is short: two weeks is already a fortnight of the trader's money.
DEFAULT_HOLD_REVIEW_DAYS = 14

LATE_INTEREST_BP_KEY = "late.interest_bp"
LATE_GRACE_DAYS_KEY = "late.grace_days"


@dataclass(frozen=True)
class DrawbackSettings:
    """The refund rate and claim window that govern drawback."""

    claim_rate: Rate
    window_days: int


@dataclass(frozen=True)
class AssessmentSettings:
    """The money settings an assessment uses."""

    tax_rate: Rate
    fee_per_line: Money


def clean_document_kinds(kinds: list[str]) -> list[str]:
    """The document kinds to store: trimmed, lower case, unique, and each one a code.

    Both lists a regime keeps - the one every declaration must satisfy and the one a heading adds
    on top - are written by their own command, and the kind has to be cleaned and checked the same
    way in both. One function rather than two copies, because a copy is where the two lists start
    disagreeing about what a kind may look like.
    """
    cleaned = sorted({kind.strip().lower() for kind in kinds if kind.strip()})
    for kind in cleaned:
        if not kind.replace("-", "").replace("_", "").isalnum():
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a document kind is a code: letters, digits, dashes",
                details={"kind": kind},
            )
    return cleaned


def require_days(value: int, *, minimum: int, what: str) -> int:
    """Refuse a day count below the floor the setting allows, naming the setting.

    Each setter wrote its own comparison and its own sentence, and one of them wrote none at all.
    A setting that is a number of days is checked here.
    """
    if value < minimum:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"the {what} cannot be below {minimum}",
            details={"value": value, "minimum": minimum},
        )
    return value


class SettingsRepo:
    """Reads and writes the ``settings`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_raw(self, key: str) -> str | None:
        row = self.session.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        return None if row is None else text_of(row, "value")

    def set_raw(self, key: str, value: str) -> None:
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, now),
        )
        self._record_terms(key, value, now)
        self.session.record("setting", key, "update", {"value": value})

    def _record_terms(self, key: str, value: str, now: str) -> None:
        if key in (TAX_RATE_KEY, FEE_PER_LINE_KEY):
            self.session.execute(
                "INSERT INTO pricing_terms (kind, subject, effective_from, terms) "
                "VALUES ('settings', ?, ?, ?)",
                (key, now, value),
            )

    #: Every key this program writes, so a clear can refuse a typo instead of reporting
    #: success on a key that was never there.
    KNOWN_KEYS: tuple[str, ...] = (
        TAX_RATE_KEY,
        FEE_PER_LINE_KEY,
        DRAWBACK_RATE_KEY,
        DRAWBACK_WINDOW_KEY,
        WRITE_OFF_LIMIT_KEY,
        HOLD_REVIEW_KEY,
        LODGEMENT_WINDOW_KEY,
        REQUIRED_DOCUMENTS_KEY,
        HEADING_DOCUMENTS_KEY,
        LATE_INTEREST_BP_KEY,
        LATE_GRACE_DAYS_KEY,
    )

    def delete_raw(self, key: str) -> str | None:
        """Remove one setting, returning what it held.

        A setting is an override on a default the program carries, and an override that is wrong
        has to be removable: leaving it in place because the only verb is "set" means the next
        best option is writing the default by hand, which drifts the moment the default changes.
        The row is deleted, and the audit trail keeps the value it held.
        """
        previous = self.get_raw(key)
        if previous is None:
            return None
        self.session.record("setting", key, "delete", {"value": previous})
        self.session.execute("DELETE FROM settings WHERE key = ?", (key,))
        self._record_terms(key, "0", format_instant(self.session.clock.now()))
        return previous

    def keys_in_force(self) -> list[str]:
        """Every key that currently holds an override, in order."""
        rows = self.session.query("SELECT key FROM settings ORDER BY key ASC")
        return [text_of(row, "key") for row in rows]

    def assessment_settings(self) -> AssessmentSettings:
        raw_tax = self.get_raw(TAX_RATE_KEY)
        raw_fee = self.get_raw(FEE_PER_LINE_KEY)
        tax_rate = Rate(int(raw_tax)) if raw_tax is not None else Rate.zero()
        fee = Money(int(raw_fee)) if raw_fee is not None else Money.zero()
        return AssessmentSettings(tax_rate=tax_rate, fee_per_line=fee)

    def drawback_settings(self) -> DrawbackSettings:
        raw_rate = self.get_raw(DRAWBACK_RATE_KEY)
        raw_window = self.get_raw(DRAWBACK_WINDOW_KEY)
        claim_rate = Rate(int(raw_rate)) if raw_rate is not None else Rate.zero()
        window_days = int(raw_window) if raw_window is not None else 90
        return DrawbackSettings(claim_rate=claim_rate, window_days=window_days)

    def set_drawback(self, *, claim_rate: Rate, window_days: int) -> None:
        refuse_negative_rate(claim_rate.basis_points)
        require_days(window_days, minimum=1, what="drawback window")
        self.set_raw(DRAWBACK_RATE_KEY, str(claim_rate.basis_points))
        self.set_raw(DRAWBACK_WINDOW_KEY, str(window_days))

    def write_off_limit(self) -> Money:
        """The amount above which abandoning a balance needs a second actor."""
        raw = self.get_raw(WRITE_OFF_LIMIT_KEY)
        return Money(int(raw)) if raw is not None else Money.zero()

    def set_write_off_limit(self, limit: Money) -> None:
        if limit.cents < 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "the write-off limit cannot be negative")
        self.set_raw(WRITE_OFF_LIMIT_KEY, str(limit.cents))

    def hold_review_days(self) -> int:
        """How many days a hold may run before it is overdue for a review."""
        raw = self.get_raw(HOLD_REVIEW_KEY)
        if raw is None:
            return DEFAULT_HOLD_REVIEW_DAYS
        try:
            days = int(raw)
        except ValueError:
            return DEFAULT_HOLD_REVIEW_DAYS
        return days if days > 0 else DEFAULT_HOLD_REVIEW_DAYS

    def lodgement_window_days(self) -> int:
        """Days after arrival within which a declaration may be lodged; 0 means no limit.

        The window is a rule of the regime, not of this tool, so it is imported: a
        jurisdiction that allows none leaves it at zero, and one that allows a fortnight sets
        fourteen. Nothing here guesses a number.
        """
        raw = self.get_raw(LODGEMENT_WINDOW_KEY)
        if raw is None:
            return 0
        try:
            return max(0, int(raw))
        except ValueError:
            return 0

    def set_lodgement_window_days(self, days: int) -> None:
        require_days(days, minimum=0, what="lodgement window")
        self.set_raw(LODGEMENT_WINDOW_KEY, str(days))

    def required_document_kinds(self) -> tuple[str, ...]:
        """The document kinds the lodgement desk of this regime expects, if any.

        What has to go with a declaration is a rule of the authority, not of this tool, so the
        list is imported: an empty list means nothing is demanded and lodgement asks nothing.
        """
        raw = self.get_raw(REQUIRED_DOCUMENTS_KEY)
        if raw is None:
            return ()
        kinds = [part.strip().lower() for part in raw.split(",")]
        return tuple(sorted({kind for kind in kinds if kind}))

    def set_required_document_kinds(self, kinds: list[str]) -> tuple[str, ...]:
        """Replace the list of document kinds lodgement asks for; empty clears it."""
        cleaned = clean_document_kinds(kinds)
        self.set_raw(REQUIRED_DOCUMENTS_KEY, ",".join(cleaned))
        return tuple(cleaned)

    def heading_document_kinds(self) -> dict[str, tuple[str, ...]]:
        """The document kinds each heading asks for on top of the regime's own list.

        Some goods need a paper the rest do not: a health certificate for food, an analysis
        sheet for chemicals. The authority says which, so the mapping is imported as heading
        code to kinds and nothing is assumed about any heading that is not in it.
        """
        raw = self.get_raw(HEADING_DOCUMENTS_KEY)
        if raw is None:
            return {}
        try:
            parsed = json.loads(raw)
        except ValueError:
            return {}
        if not isinstance(parsed, dict):
            return {}
        wanted: dict[str, tuple[str, ...]] = {}
        for heading, kinds in parsed.items():
            if not isinstance(kinds, list):
                continue
            cleaned = sorted({str(kind).strip().lower() for kind in kinds if str(kind).strip()})
            if cleaned:
                wanted[str(heading)] = tuple(cleaned)
        return wanted

    def set_heading_document_kinds(self, heading_code: str, kinds: list[str]) -> dict[str, tuple[str, ...]]:
        """Set, or clear with an empty list, the documents one heading asks for."""
        code = heading_code.strip()
        if not code:
            raise DutyloomError(ErrorCode.INVALID_INPUT, "a heading code is required")
        cleaned = clean_document_kinds(kinds)
        wanted = self.heading_document_kinds()
        if cleaned:
            wanted[code] = tuple(cleaned)
        else:
            wanted.pop(code, None)
        self.set_raw(
            HEADING_DOCUMENTS_KEY,
            json.dumps({heading: list(kinds) for heading, kinds in sorted(wanted.items())}),
        )
        return self.heading_document_kinds()

    def set_hold_review_days(self, days: int) -> None:
        require_days(days, minimum=1, what="hold review window")
        self.set_raw(HOLD_REVIEW_KEY, str(days))

    def late_interest_rate(self) -> Rate:
        """The annual rate charged on duty paid late, in basis points."""
        raw = self.get_raw(LATE_INTEREST_BP_KEY)
        return Rate(int(raw)) if raw is not None else Rate.zero()

    def late_grace_days(self) -> int:
        """Days after lodgement before late interest starts to run."""
        raw = self.get_raw(LATE_GRACE_DAYS_KEY)
        if raw is None:
            return 0
        try:
            days = int(raw)
        except ValueError:
            return 0
        return max(0, days)

    def set_late_interest(self, *, rate: Rate, grace_days: int) -> None:
        refuse_negative_rate(rate.basis_points)
        require_days(grace_days, minimum=0, what="grace period")
        self.set_raw(LATE_INTEREST_BP_KEY, str(rate.basis_points))
        self.set_raw(LATE_GRACE_DAYS_KEY, str(grace_days))

    def set_tax_rate(self, rate: Rate) -> None:
        refuse_negative_rate(rate.basis_points)
        self.set_raw(TAX_RATE_KEY, str(rate.basis_points))

    def set_fee_per_line(self, fee: Money) -> None:
        if fee.cents < 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "the per-line fee cannot be negative")
        self.set_raw(FEE_PER_LINE_KEY, str(fee.cents))

    def all(self) -> dict[str, str]:
        rows = self.session.query("SELECT key, value FROM settings ORDER BY key")
        return {text_of(row, "key"): text_of(row, "value") for row in rows}
