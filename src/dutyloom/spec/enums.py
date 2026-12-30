"""Closed vocabularies for the whole product.

Every state machine is spelled here once. The values are what appear in the
database, the JSON output and the documentation, so they are part of the
interface and change only with a migration.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

from dutyloom.errors import DutyloomError, ErrorCode

_E = TypeVar("_E", bound="LabelledEnum")


class LabelledEnum(str, Enum):
    """A string enum that parses input with a typed error."""

    @classmethod
    def parse(cls: type[_E], value: str, *, field: str) -> _E:
        raw = value.strip().lower().replace("-", "_").replace(" ", "_")
        for member in cls:
            if member.value == raw:
                return member
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"unknown {field}",
            details={"value": value, "allowed": sorted(member.value for member in cls)},
        )

    def __str__(self) -> str:
        return str(self.value)


class TraderKind(LabelledEnum):
    """Which side of a declaration a trading party sits on."""

    IMPORTER = "importer"
    EXPORTER = "exporter"
    BOTH = "both"


class TraderStatus(LabelledEnum):
    """Whether a trader may be declared against."""

    ACTIVE = "active"
    BLOCKED = "blocked"
    CLOSED = "closed"


class DutyBasis(LabelledEnum):
    """How a tariff heading turns a value or a quantity into duty."""

    AD_VALOREM = "ad_valorem"
    SPECIFIC = "specific"
    COMPOUND_MAX = "compound_max"
    COMPOUND_MIN = "compound_min"


class RateApplied(LabelledEnum):
    """Which rule actually produced the duty on an assessment line."""

    AD_VALOREM = "ad_valorem"
    SPECIFIC = "specific"
    PREFERENCE = "preference"
    QUOTA = "quota"
    EXEMPT = "exempt"
    DE_MINIMIS = "de_minimis"


class ShipmentMode(LabelledEnum):
    """How the goods arrived."""

    SEA = "sea"
    AIR = "air"
    ROAD = "road"
    RAIL = "rail"
    COURIER = "courier"


class ShipmentStatus(LabelledEnum):
    """Shipment progress independent of any one declaration."""

    EXPECTED = "expected"
    ARRIVED = "arrived"
    CLEARED = "cleared"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class DeclarationState(LabelledEnum):
    """The declaration lifecycle, from draft to release."""

    DRAFT = "draft"
    LODGED = "lodged"
    ASSESSED = "assessed"
    PAID = "paid"
    ON_HOLD = "on_hold"
    RELEASED = "released"
    AMENDED = "amended"
    VOID = "void"


class AssessmentState(LabelledEnum):
    """An assessment is final once the declaration is lodged."""

    DRAFT = "draft"
    FINAL = "final"
    SUPERSEDED = "superseded"
    VOID = "void"


class PaymentMethod(LabelledEnum):
    """How money arrived."""

    CASH = "cash"
    CARD = "card"
    TRANSFER = "transfer"
    CHEQUE = "cheque"
    CREDIT_NOTE = "credit_note"
    BOND = "bond"


class BondKind(LabelledEnum):
    """What backs a deferred-duty arrangement."""

    SURETY = "surety"
    CASH_DEPOSIT = "cash_deposit"
    GUARANTEE = "guarantee"


class BondState(LabelledEnum):
    """A bond is usable until it expires or is closed."""

    ACTIVE = "active"
    EXHAUSTED = "exhausted"
    EXPIRED = "expired"
    CLOSED = "closed"


class TransitState(LabelledEnum):
    """A bonded movement must be closed before its deadline."""

    OPEN = "open"
    CLOSED = "closed"
    EXPIRED = "expired"


class DrawbackState(LabelledEnum):
    """A claim for duty refunded on re-export."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    PAID = "paid"
    WITHDRAWN = "withdrawn"


class QuotaState(LabelledEnum):
    """A tariff quota is open until its quantity or period runs out."""

    OPEN = "open"
    EXHAUSTED = "exhausted"
    CLOSED = "closed"


class AuditAction(LabelledEnum):
    """The verb recorded in the audit trail.

    The list covers every verb the repositories actually write, because a verb the
    reader does not know used to make the whole audit trail unreadable from the
    first hold, reversal or plan payment in the window.
    """

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    TRANSITION = "transition"
    IMPORT = "import"
    EXPORT = "export"
    BACKUP = "backup"
    RESTORE = "restore"
    MIGRATE = "migrate"
    HOLD = "hold"
    HOLD_CLEARED = "hold_cleared"
    REVERSE = "reverse"
    OPEN = "open"
    PAY = "pay"
    CLOSE = "close"
    CANCEL = "cancel"


class DisputeState(LabelledEnum):
    """Where an argument about a charge stands."""

    OPEN = "open"
    RESOLVED = "resolved"
    WITHDRAWN = "withdrawn"


class RefundState(LabelledEnum):
    """A refund of overpaid duty, from claim to money back."""

    OPEN = "open"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    PAID = "paid"
    WITHDRAWN = "withdrawn"
