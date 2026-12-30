"""Two drafts for one consignment become one declaration.

A split consignment is two declarations about one arrival, and sometimes it is the other way
round: two invoices arrive for the same goods, a broker opens a declaration for each, and then
finds out they were always one entry. Merging moves every line from one draft onto the other and
discards the emptied draft the same way a draft opened by mistake is discarded: nothing was
lodged, no assessment exists, and leaving the empty number behind would make every count of open
work wrong by one. The audit trail keeps the number and the reason.

The rules are the ones the split already keeps, read backwards:

* both declarations must be drafts, because after lodgement the charge was worked out on the
  lines as they stood;
* both must be on the same shipment, because a declaration is a claim about one arrival;
* the source must be emptied before it is discarded, never removed with lines on it;
* the declaration merged into keeps its number, its costs and its notes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState

__all__ = ["DeclarationMerge", "MergeResult"]


@dataclass(frozen=True)
class MergeResult:
    """The declaration that survived and the one that went."""

    kept: Declaration
    discarded: str
    moved: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "kept": self.kept.number,
            "kept_id": self.kept.id,
            "discarded": self.discarded,
            "moved_lines": self.moved,
            "state": self.kept.state.value,
        }


class DeclarationMerge:
    """Merges one draft declaration into another on the same shipment."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def merge(self, *, source_id: str, target_id: str, reason: str) -> MergeResult:
        """Move every line from the source onto the target and discard the source."""
        if source_id == target_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a declaration cannot be merged into itself",
                details={"declaration": source_id},
            )
        source = self.repos.declarations.get(source_id)
        target = self.repos.declarations.get(target_id)
        for declaration in (source, target):
            if declaration.state is not DeclarationState.DRAFT:
                raise DutyloomError(
                    ErrorCode.INVALID_TRANSITION,
                    "only drafts can be merged; this one has already moved on",
                    details={"declaration": declaration.number, "state": declaration.state.value},
                )
        if source.shipment_id != target.shipment_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "both declarations have to be about the same shipment",
                details={"source": source.number, "target": target.number},
            )
        if source.currency != target.currency:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "both declarations have to be in the same currency",
                details={"source": source.currency, "target": target.currency},
            )
        lines = self.repos.declarations.lines(source.id)
        for line in lines:
            self.repos.declarations.move_line(line.id, target.id)
        if self.repos.declarations.lines(source.id):
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "the source still holds lines; nothing was discarded",
                details={"declaration": source.number},
            )
        DeclarationService(self.repos).discard(source.id, reason=f"merged into {target.number}: {reason}")
        kept = self.repos.declarations.get(target.id)
        return MergeResult(kept=kept, discarded=source.number, moved=len(lines))
