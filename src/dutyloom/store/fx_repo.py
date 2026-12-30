"""Persistence for exchange rates.

A rate is stored as an integer scaled by one million, so 0.9237 is exactly
923700 and no float ever enters a customs value. The declaration records the
rate it used, so a later correction never rewrites an issued assessment.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import require_currency
from dutyloom.rates import require_positive_rate
from dutyloom.spec.common import Row, instant_of, int_of, optional_text_of, text_of
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

RATE_SCALE = 1_000_000


@dataclass(frozen=True)
class FxRate:
    """One recorded conversion rate into USD."""

    id: str
    currency: str
    rate_micro: int
    effective_from: datetime
    source: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "currency": self.currency,
            "rate": f"{self.rate_micro / RATE_SCALE:.6f}",
            "effective_from": self.effective_from.isoformat(),
            "source": self.source,
        }


class FxRepo:
    """Reads and writes the ``fx_rates`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def record(
        self, currency: str, rate_micro: int, effective_from: datetime, source: str | None = None
    ) -> FxRate:
        require_positive_rate(rate_micro)
        code = require_currency(currency)
        if code == "USD" and rate_micro != RATE_SCALE:
            raise DutyloomError(ErrorCode.INVALID_INPUT, "USD is the base currency and its rate is always 1")
        rate_id = self.session.ids.new(EntityPrefix.FX_RATE)
        self.session.execute(
            """
            INSERT INTO fx_rates (id, currency, rate_micro, effective_from, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                rate_id,
                code,
                rate_micro,
                format_instant(effective_from),
                source,
                format_instant(self.session.clock.now()),
            ),
        )
        self.session.record("fx_rate", rate_id, "create", {"currency": code, "rate_micro": rate_micro})
        return self.effective(code, effective_from)

    def effective(self, currency: str, at: datetime) -> FxRate:
        """The newest rate for a currency that was effective at an instant."""
        code = currency.strip().upper()
        row = self.session.query_one(
            """
            SELECT id, currency, rate_micro, effective_from, source
              FROM fx_rates
             WHERE currency = ? AND effective_from <= ?
             ORDER BY effective_from DESC
             LIMIT 1
            """,
            (code, format_instant(at)),
        )
        if code == "USD" and (row is None or int(row["rate_micro"]) != RATE_SCALE):
            return FxRate("USD", code, RATE_SCALE, at, "base currency")
        if row is None:
            raise DutyloomError(
                ErrorCode.FX_RATE_MISSING,
                "no exchange rate recorded for that currency and date",
                details={"currency": code, "at": format_instant(at)},
            )
        return self._row(row)

    def all(self, currency: str | None = None, *, limit: int | None = 50) -> list[FxRate]:
        """Rates, newest first. ``limit=None`` reads the whole history.

        Covering a foreign-currency balance walks back through the rates, so the walk asks
        for all of them: a page would leave a currency looking uncovered.
        """
        tail, tail_params = limit_tail(limit)
        if currency:
            rows = self.session.query(
                f"""
                SELECT id, currency, rate_micro, effective_from, source
                  FROM fx_rates WHERE currency = ? ORDER BY effective_from DESC {tail}
                """,
                (currency.strip().upper(), *tail_params),
            )
        else:
            rows = self.session.query(
                f"""
                SELECT id, currency, rate_micro, effective_from, source
                  FROM fx_rates ORDER BY effective_from DESC {tail}
                """,
                tuple(tail_params),
            )
        return [self._row(row) for row in rows]

    def _row(self, row: Row) -> FxRate:
        return FxRate(
            id=text_of(row, "id"),
            currency=text_of(row, "currency"),
            rate_micro=int_of(row, "rate_micro"),
            effective_from=instant_of(row, "effective_from"),
            source=optional_text_of(row, "source"),
        )
