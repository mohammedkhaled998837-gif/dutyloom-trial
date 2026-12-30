"""What one shipment actually cost to clear.

A broker quotes a client on a shipment, not on a declaration, and a shipment can
carry several declarations. This report adds the two sides a quote has to cover:
the charges the authority assessed, and the costs the declaration carried in a
foreign currency, converted to USD at the rate recorded on the declaration. The
effective rate says what share of the customs value the charges took, which is
the number a client recognises.

Nothing here recomputes duty. It reads the stored assessment, so the report
cannot disagree with what the tool charged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.store.declarations_repo import DeclarationFilter

BASIS_POINTS: Final = 10_000
MICRO: Final = 1_000_000


def to_usd(amount: Money, fx_rate_micro: int) -> Money:
    """Convert a declared cost to USD at the rate recorded on the declaration."""
    if fx_rate_micro <= 0:
        raise DutyloomError(
            ErrorCode.INVALID_RATE,
            "the declaration has no usable fx rate",
            details={"fx_rate_micro": fx_rate_micro},
        )
    scaled = Decimal(amount.cents) * Decimal(fx_rate_micro) / Decimal(MICRO)
    return Money(int(scaled.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


@dataclass(frozen=True)
class DeclarationCost:
    """One declaration's share of the shipment."""

    number: str
    state: str
    currency: str
    customs_value: Money
    duty: Money
    tax: Money
    fees: Money
    total: Money
    paid: Money
    outstanding: Money
    freight_usd: Money
    insurance_usd: Money
    other_usd: Money

    @property
    def balance(self) -> Money:
        """What the consignment still owes, from the ledger rather than from a subtraction.

        The report used to subtract only the payments, so a charge that had been refunded or
        written off still showed as owed on the shipment's cost sheet.
        """
        return self.outstanding

    @property
    def costs_usd(self) -> Money:
        return self.freight_usd + self.insurance_usd + self.other_usd

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.number,
            "state": self.state,
            "currency": self.currency,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "fees": self.fees.format(symbol="$"),
            "total": self.total.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "balance": self.balance.format(symbol="$"),
            "freight_usd": self.freight_usd.format(symbol="$"),
            "insurance_usd": self.insurance_usd.format(symbol="$"),
            "other_costs_usd": self.other_usd.format(symbol="$"),
            "declared_costs_usd": self.costs_usd.format(symbol="$"),
        }


@dataclass(frozen=True)
class ShipmentCostReport:
    """The whole shipment, added up."""

    reference: str
    trader_code: str
    arrival_at: datetime
    declarations: tuple[DeclarationCost, ...]

    def _sum(self, attribute: str) -> Money:
        running = Money.zero()
        for declaration in self.declarations:
            running = running + getattr(declaration, attribute)
        return running

    @property
    def charges(self) -> Money:
        """Duty, tax and fees: what the authority charged on this shipment."""
        running = self._sum("duty")
        running = running + self._sum("tax")
        return running + self._sum("fees")

    @property
    def landed_cost(self) -> Money:
        running = self._sum("total")
        for declaration in self.declarations:
            running = running + declaration.costs_usd
        return running

    def effective_rate_basis_points(self) -> int:
        value = self._sum("customs_value")
        if value.cents <= 0:
            return 0
        return int(
            (Decimal(self.charges.cents) * BASIS_POINTS / Decimal(value.cents)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.reference,
            "trader": self.trader_code,
            "arrival_at": self.arrival_at.isoformat(),
            "declarations": len(self.declarations),
            "customs_value": self._sum("customs_value").format(symbol="$"),
            "duty": self._sum("duty").format(symbol="$"),
            "tax": self._sum("tax").format(symbol="$"),
            "fees": self._sum("fees").format(symbol="$"),
            "charges": self.charges.format(symbol="$"),
            "assessed_total": self._sum("total").format(symbol="$"),
            "declared_costs_usd": self._sum("costs_usd").format(symbol="$"),
            "landed_cost": self.landed_cost.format(symbol="$"),
            "paid": self._sum("paid").format(symbol="$"),
            "outstanding": self._sum("balance").format(symbol="$"),
            "effective_rate_bp": self.effective_rate_basis_points(),
            "rows": [declaration.to_dict() for declaration in self.declarations],
        }


def _cost_of(repos: Repos, declaration: Declaration) -> DeclarationCost:
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is None:
        duty = tax = fees = total = Money.zero()
        customs_value = Money.zero()
        paid = Money.zero()
        balance = Money.zero()
    else:
        duty = assessment.duty
        tax = assessment.tax
        fees = assessment.fees
        total = assessment.total
        customs_value = assessment.customs_value
        paid = Money(repos.assessments.allocated_total(assessment.id))
        balance = balance_for(repos, assessment).outstanding
    return DeclarationCost(
        number=declaration.number,
        state=declaration.state.value,
        currency=declaration.currency,
        customs_value=customs_value,
        duty=duty,
        tax=tax,
        fees=fees,
        total=total,
        paid=paid,
        outstanding=balance,
        freight_usd=to_usd(declaration.freight, declaration.fx_rate_micro),
        insurance_usd=to_usd(declaration.insurance, declaration.fx_rate_micro),
        other_usd=to_usd(declaration.other_costs, declaration.fx_rate_micro),
    )


def build(repos: Repos, reference: str) -> ShipmentCostReport:
    """Build the report for one shipment, by reference."""
    shipment = repos.shipments.require_by_reference(reference)
    trader = repos.traders.get(shipment.trader_id)
    declarations = repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
    rows = tuple(_cost_of(repos, declaration) for declaration in declarations)
    return ShipmentCostReport(
        reference=shipment.reference,
        trader_code=trader.code,
        arrival_at=shipment.arrival_at,
        declarations=rows,
    )


__all__ = [
    "BASIS_POINTS",
    "DeclarationCost",
    "ShipmentCostReport",
    "build",
    "to_usd",
]
