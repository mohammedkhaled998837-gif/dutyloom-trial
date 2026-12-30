"""Reading a preference program, and extending one when the agreement is renewed.

A program is a rate, a list of origins and a period. The period is the part an authority moves when
it renews the agreement, and the rest stays: an extension is a new end date on the same rate, not a
second program with the same code - two rows would split the claims between them and make every
report of what the program saved read half the story.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_extension, require_period
from dutyloom.spec.programs import PreferenceProgram
from dutyloom.store.quotas_repo import QuotaFilter


@dataclass(frozen=True)
class ProgramFile:
    """One program with its period, its room under any quota, and whether it applies today."""

    program: PreferenceProgram
    days_left: int
    quotas: int
    quota_remaining: str
    usable: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.program.to_dict(),
            "days_left": self.days_left,
            "usable": self.usable,
            "quotas": self.quotas,
            "quota_remaining": self.quota_remaining,
        }


class ProgramService:
    """Reads programs and moves their period forward."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def today(self) -> date:
        return self.repos.today()

    def file_for(self, program_id: str) -> ProgramFile:
        program = self.repos.programs.get(program_id)
        quotas = self.repos.quotas.all(QuotaFilter(limit=None))
        mine = [quota for quota in quotas if quota.program_id == program.id]
        remaining = sum(quota.remaining().milli for quota in mine)
        return ProgramFile(
            program=program,
            days_left=program.days_left(self.today()),
            quotas=len(mine),
            quota_remaining=f"{remaining / 1000:.3f}",
            usable=program.usable_on(self.today()),
        )

    def extend(self, program_id: str, *, valid_to: str) -> ProgramFile:
        """Move a program's last day forward when the agreement is renewed."""
        program = self.repos.programs.get(program_id)
        period = require_period(program.valid_from.start.isoformat(), valid_to)
        require_extension(program.valid_from.end, period.end, field=program.code, subject="program")
        self.repos.programs.set_period(program_id, period)
        return self.file_for(program_id)


__all__ = ["ProgramFile", "ProgramService"]
