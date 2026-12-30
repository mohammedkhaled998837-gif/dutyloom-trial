"""Two traders side by side, for the decision that compares them.

A credit limit is renewed one trader at a time, but the decision is comparative: is this client
better or worse than the one next to them. The scorecard answers for a single trader and the book
reports answer across all of them; neither puts two files next to each other, which is what the
person signing the limit actually wants.

Both sides are read through the same rule their own report uses - the balance rule for what is
owed, the write-off rows for what was abandoned, the open disputes for what is being argued - so a
comparison cannot disagree with the reports it draws on. A trader with no declarations is still
shown, because "never traded" is an answer to the question being asked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger.balances import balance_for
from dutyloom.money import Money
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["Comparison", "Side", "build"]


@dataclass
class Side:
    """One trader's figures, in the same shape as the other side's."""

    code: str
    name: str
    declared_cents: int = 0
    lodged: int = 0
    outstanding_cents: int = 0
    written_off_cents: int = 0
    disputes: int = 0
    credit_cents: int = 0
    ceiling_cents: int = 0

    @property
    def collection_bp(self) -> int:
        if self.declared_cents <= 0:
            return 0
        settled = self.declared_cents - self.outstanding_cents
        return max(0, settled) * 10_000 // self.declared_cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.code,
            "name": self.name,
            "declared": Money(self.declared_cents).format(symbol="$"),
            "lodged": self.lodged,
            "outstanding": Money(self.outstanding_cents).format(symbol="$"),
            "written_off": Money(self.written_off_cents).format(symbol="$"),
            "disputes": self.disputes,
            "credit_held": Money(self.credit_cents).format(symbol="$"),
            "ceiling": Money(self.ceiling_cents).format(symbol="$") if self.ceiling_cents else None,
            "collection_ratio_bp": self.collection_bp,
        }


@dataclass
class Comparison:
    """Two traders, and where they differ most."""

    left: Side
    right: Side

    def _deltas(self) -> list[dict[str, Any]]:
        rows = []
        for field_name in ("declared_cents", "outstanding_cents", "written_off_cents"):
            difference = getattr(self.left, field_name) - getattr(self.right, field_name)
            rows.append(
                {
                    "measure": field_name.removesuffix("_cents"),
                    "left_minus_right": Money(difference).format(symbol="$"),
                    "difference_cents": difference,
                }
            )
        rows.append(
            {
                "measure": "collection_ratio_bp",
                "left_minus_right": str(self.left.collection_bp - self.right.collection_bp),
                "difference_cents": self.left.collection_bp - self.right.collection_bp,
            }
        )
        rows.sort(key=lambda row: -abs(int(row["difference_cents"])))
        return rows

    def to_dict(self) -> dict[str, Any]:
        return {
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "differences": self._deltas(),
        }


def build(repos: Repos, *, left_code: str, right_code: str) -> Comparison:
    """Read both traders' figures by the rules their own reports use."""
    if left_code.strip().upper() == right_code.strip().upper():
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "a comparison needs two different traders",
            details={"trader": left_code},
        )
    return Comparison(
        left=_side(repos, left_code.strip().upper()),
        right=_side(repos, right_code.strip().upper()),
    )


def _side(repos: Repos, code: str) -> Side:
    """One trader's figures, read the way the scorecard reads them."""
    trader = repos.traders.require_by_code(code)
    side = Side(code=trader.code, name=trader.name)
    for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader.id, limit=None)):
        if declaration.lodged_at is None or declaration.void_reason is not None:
            continue
        assessment = repos.assessments.current_for_declaration(declaration.id)
        if assessment is None:
            continue
        side.lodged += 1
        side.declared_cents += assessment.total.cents
        balance = balance_for(repos, assessment)
        side.outstanding_cents += balance.outstanding.cents
        side.written_off_cents += balance.written_off.cents
    side.disputes = sum(1 for dispute in repos.disputes.for_trader(trader.id) if dispute.resolved_at is None)
    side.credit_cents = repos.billing.credit_balance(trader.id).cents
    side.ceiling_cents = trader.credit_limit.cents if trader.credit_limit else 0
    return side
