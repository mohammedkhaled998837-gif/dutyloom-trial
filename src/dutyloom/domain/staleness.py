"""Declarations that have been sitting in one state too long.

Both the action list and the exceptions list chase the same thing: a declaration that reached a
state and stopped moving. Each had its own copy of the horizon, the states it looks at and the
comparison, and the two copies disagreed about the calendar - one counted desk days, the other
subtracted the horizon from the instant it was given. The question is one question, so it lives
here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

STALE_DECLARATION_DAYS = 14
"""How long a declaration may sit in one state before somebody is asked about it."""

CHASED_STATES: tuple[DeclarationState, ...] = (
    DeclarationState.LODGED,
    DeclarationState.ASSESSED,
    DeclarationState.PAID,
)
"""The states a declaration is chased out of: everything after lodgement and before the end."""


@dataclass(frozen=True)
class StaleDeclaration:
    """One declaration sitting too long, with the day it stopped moving."""

    declaration: Declaration
    state: DeclarationState
    since: date
    state_since_days: int

    def to_row(self) -> dict[str, object]:
        return {
            "declaration": self.declaration.number,
            "state": self.state.value,
            "since": self.since.isoformat(),
            "days": self.state_since_days,
        }


def stale_declarations(
    repos: Repos, now: datetime, *, limit: int | None = None, days: int = STALE_DECLARATION_DAYS
) -> tuple[StaleDeclaration, ...]:
    """Declarations that have been in their state longer than ``days``, oldest first.

    The horizon is a day on the desk's calendar: a declaration lodged at 23:00 in Cairo is a day
    old the next morning, and comparing it against an instant horizon would keep it out of the
    list for a day.
    """
    tz = repos.session.timezone
    today = day_of(now, tz)
    horizon = today - timedelta(days=days)
    found: list[StaleDeclaration] = []
    for state in CHASED_STATES:
        for declaration in repos.declarations.all(DeclarationFilter(state=state, limit=limit)):
            lodged = declaration.lodged_at or declaration.created_at
            since = day_of(lodged, tz)
            if since <= horizon:
                found.append(
                    StaleDeclaration(
                        declaration=declaration,
                        state=state,
                        since=since,
                        state_since_days=(today - since).days,
                    )
                )
    found.sort(key=lambda row: (row.since, row.declaration.number))
    return tuple(found)


__all__ = [
    "CHASED_STATES",
    "STALE_DECLARATION_DAYS",
    "StaleDeclaration",
    "stale_declarations",
]
