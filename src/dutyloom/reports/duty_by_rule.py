"""Duty split by the rule that produced it.

A broker's compliance question is rarely "how much duty" but "how much of it came
from the quota, how much from a preference, how much was exempt". This report
answers that from the rule recorded on every assessment line, so it never
recomputes anything and can never disagree with the assessments.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.common import text_of
from dutyloom.spec.enums import RateApplied


@dataclass(frozen=True)
class RuleTotal:
    """One rule's contribution."""

    rule: str
    lines: int
    customs_value: Money
    duty: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByRuleReport:
    """Every rule that appears, with its share of the duty."""

    rows: tuple[RuleTotal, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "duty_total": self.duty_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos) -> DutyByRuleReport:
    rows = repos.session.query(
        """
        SELECT al.basis                 AS basis,
               COUNT(al.id)             AS lines,
               SUM(al.customs_value_cents) AS value_cents,
               SUM(al.duty_cents)       AS duty_cents
          FROM assessment_lines al
          JOIN assessments a ON a.id = al.assessment_id
         WHERE a.state = 'final'
         GROUP BY al.basis
         ORDER BY duty_cents DESC
        """
    )
    totals = tuple(
        RuleTotal(
            rule=text_of(row, "basis"),
            lines=int(row["lines"]),
            customs_value=Money(int(row["value_cents"] or 0)),
            duty=Money(int(row["duty_cents"] or 0)),
        )
        for row in rows
    )
    return DutyByRuleReport(rows=totals)


def rule_label(rule: RateApplied) -> str:
    """The human label for one rule, used by the table renderer."""
    return rule.value.replace("_", " ")
