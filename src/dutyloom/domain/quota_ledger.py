"""Giving quota back when the charge that used it goes away.

Quota is consumed when a declaration is lodged. If that declaration is amended and
re-lodged, or voided, the earlier consumption has to come back: otherwise the
ledger slowly eats its own quota, and a heading that has room shows as exhausted
after a handful of corrections.
"""

from __future__ import annotations

from dutyloom.domain.context import Repos
from dutyloom.quantity import Quantity


def release_for_assessment(repos: Repos, assessment_id: str) -> Quantity:
    """Return the quota one assessment consumed, and say how much came back."""
    returned = Quantity.zero()
    for line in repos.assessments.lines(assessment_id):
        if line.quota_id is None or line.quota_quantity.milli <= 0:
            continue
        repos.quotas.release(line.quota_id, line.quota_quantity)
        returned = Quantity(returned.milli + line.quota_quantity.milli)
    return returned
