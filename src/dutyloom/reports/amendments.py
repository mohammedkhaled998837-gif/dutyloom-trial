"""Declarations that were assessed more than once, and how much the duty moved.

An amendment is where a declaration stops being a record and becomes a negotiation: the
trader corrects the invoice, a heading changes, a licence appears, and the duty that was
assessed the first time is not the duty that will be paid. A broker that cannot measure the
drift cannot tell a clean desk from one whose first figures are guesses, so this report puts
the first assessment next to the current one for every file that moved.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.write_offs import reason_of
from dutyloom.spec.audit import AuditEvent
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.audit_repo import AuditFilter
from dutyloom.store.declarations_repo import DeclarationFilter

BIGGEST_LIMIT = 20


@dataclass(frozen=True)
class AmendmentLine:
    """One declaration whose duty changed between its first and latest assessment."""

    declaration: str
    trader: str
    versions: int
    first_total: Money
    current_total: Money
    last_assessed_at: datetime

    @property
    def delta(self) -> Money:
        return Money(self.current_total.cents - self.first_total.cents)

    @property
    def increased(self) -> bool:
        return self.current_total.cents > self.first_total.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "versions": self.versions,
            "first_total": self.first_total.format(symbol="$"),
            "current_total": self.current_total.format(symbol="$"),
            "delta": self.delta.format(symbol="$"),
            "increased": self.increased,
            "last_assessed_at": self.last_assessed_at.isoformat(),
        }


@dataclass(frozen=True)
class TraderAmendments:
    """One trader's amendments, and which way the money moved."""

    trader: str
    count: int
    increased: int
    decreased: int
    net_delta: Money
    worst_delta: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "increased": self.increased,
            "decreased": self.decreased,
            "net_delta": self.net_delta.format(symbol="$"),
            "worst_delta": self.worst_delta.format(symbol="$"),
        }


@dataclass(frozen=True)
class AmendmentReason:
    """One stated ground for amending, and how often it was used."""

    reason: str
    count: int
    declarations: int
    last_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "declarations": self.declarations,
            "last_at": self.last_at.isoformat() if self.last_at else None,
        }


@dataclass(frozen=True)
class AmendmentReport:
    """The amendments, biggest movement first."""

    lines: tuple[AmendmentLine, ...]
    amended: int
    as_of: datetime
    reasons: tuple[AmendmentReason, ...] = ()

    @property
    def increased(self) -> int:
        return sum(1 for line in self.lines if line.increased)

    @property
    def decreased(self) -> int:
        return sum(1 for line in self.lines if line.current_total.cents < line.first_total.cents)

    @property
    def unchanged(self) -> int:
        return sum(1 for line in self.lines if line.current_total.cents == line.first_total.cents)

    @property
    def net_delta(self) -> Money:
        return Money(sum(line.delta.cents for line in self.lines))

    @property
    def by_trader(self) -> tuple[TraderAmendments, ...]:
        """The amendments folded per trader, the one that moved most first.

        An amendment is not an error - a value corrected or a cost revised is the process
        working - but a trader whose declarations move every time is a trader whose paperwork
        arrives wrong, and that is a conversation about the goods rather than about the duty.
        ``worst_delta`` is the largest single movement in either direction, kept unsigned by
        magnitude so a trader who was corrected down twice does not hide behind a small net.
        """
        grouped: dict[str, list[AmendmentLine]] = {}
        for line in self.lines:
            grouped.setdefault(line.trader, []).append(line)
        rows = [
            TraderAmendments(
                trader=trader,
                count=len(members),
                increased=sum(1 for member in members if member.increased),
                decreased=sum(1 for member in members if member.delta.cents < 0),
                net_delta=Money(sum(member.delta.cents for member in members)),
                worst_delta=Money(max((member.delta.cents for member in members), key=abs, default=0)),
            )
            for trader, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.count, -abs(row.net_delta.cents), row.trader))
        return tuple(rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "amended": self.amended,
            "increased": self.increased,
            "decreased": self.decreased,
            "unchanged": self.unchanged,
            "net_delta": self.net_delta.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
            "traders": [row.to_dict() for row in self.by_trader],
            "reasons": [row.to_dict() for row in self.reasons],
        }


def reasons_of(events: list[AuditEvent]) -> tuple[AmendmentReason, ...]:
    """Fold the recorded amendments by the reason typed when they were opened.

    The reason only exists in the audit trail: amending a declaration writes a state change
    with the words attached, and nothing else in the ledger keeps them. It is free text, so it
    goes through the same fold the write-off reasons use. ``declarations`` counts distinct
    declarations rather than events, because one declaration amended three times for the same
    reason is one bad piece of paperwork, not three.
    """
    buckets: dict[str, list[AuditEvent]] = {}
    labels: dict[str, str] = {}
    for event in events:
        raw = event.payload.get("reason")
        text = raw if isinstance(raw, str) else None
        key = reason_of(text)
        labels.setdefault(key, " ".join((text or "").split()) or key)
        buckets.setdefault(key, []).append(event)
    rows = [
        AmendmentReason(
            reason=labels[key],
            count=len(items),
            declarations=len({item.entity_id for item in items}),
            last_at=max((item.at for item in items), default=None),
        )
        for key, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, row.reason)))


def _amend_events(repos: Repos) -> list[AuditEvent]:
    """Every recorded amendment, oldest first.

    Read from the audit trail rather than the declarations table: the current state of a
    declaration says nothing about why it was ever amended, and an amended one that was later
    lodged looks exactly like one that was never touched.

    A state change is recorded as a ``transition`` with the target state in the payload, so the
    amendment is found by reading those and keeping the ones that land on ``amended``; the
    words typed at that moment travel in the same payload.
    """
    events = repos.audit.all(AuditFilter(entity="declaration", action="transition", limit=None))
    return [event for event in events if event.payload.get("to") == DeclarationState.AMENDED.value]


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    biggest: int | None = BIGGEST_LIMIT,
    since: datetime | None = None,
    until: datetime | None = None,
) -> AmendmentReport:
    """Every declaration with more than one assessment version, largest movement first.

    ``amended`` counts all of them; ``biggest`` only trims the listing, so the totals above
    the listing always describe the whole book. A declaration with a single assessment is
    not an amendment and stays out entirely.
    """
    now = repos.session.clock.now()
    events = [
        event
        for event in _amend_events(repos)
        if (since is None or event.at >= since) and (until is None or event.at < until)
    ]
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=None))
    if trader_id is not None:
        owned = {declaration.id for declaration in declarations}
        events = [event for event in events if event.entity_id in owned]
    lines: list[AmendmentLine] = []
    for declaration in declarations:
        versions = [
            version
            for version in repos.assessments.versions(declaration.id)
            if until is None or version.created_at < until
        ]
        if since is not None:
            # Compare against the last pre-period version, never an earlier amendment.
            prior = [v for v in versions if v.created_at < since]
            versions = prior[-1:] + [v for v in versions if v.created_at >= since]
        if len(versions) < 2:
            continue
        trader = repos.traders.get(declaration.trader_id)
        lines.append(
            AmendmentLine(
                declaration=declaration.number,
                trader=trader.code,
                versions=len(versions),
                first_total=versions[0].total,
                current_total=versions[-1].total,
                last_assessed_at=versions[-1].created_at,
            )
        )
    amended = len(lines)
    lines.sort(key=lambda line: (-abs(line.delta.cents), line.declaration))
    if biggest is not None:
        lines = lines[: max(1, biggest)]
    return AmendmentReport(lines=tuple(lines), amended=amended, as_of=now, reasons=reasons_of(events))


__all__ = [
    "AmendmentLine",
    "AmendmentReason",
    "AmendmentReport",
    "TraderAmendments",
    "build",
    "reasons_of",
]
