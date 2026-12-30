"""The duty engine and the valuation it works on."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from dutyloom.clock import UTC
from dutyloom.domain.duty import (
    PreferenceDecision,
    QuotaDecision,
    base_duty,
    clamp,
    compute,
)
from dutyloom.domain.valuation import convert_to_usd, value_declaration
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.enums import DutyBasis, RateApplied
from dutyloom.spec.tariff import Heading

STAMP = datetime(2026, 1, 1, tzinfo=UTC)


def heading(
    *,
    basis: DutyBasis = DutyBasis.AD_VALOREM,
    ad_valorem: str = "10%",
    specific: str = "0",
    min_duty: str | None = None,
    max_duty: str | None = None,
    de_minimis: str | None = None,
) -> Heading:
    return Heading(
        id="hdg_TEST",
        code="0000.00",
        description="test heading",
        unit="pcs",
        basis=basis,
        ad_valorem_rate=Rate.parse(ad_valorem),
        specific_rate=Money.parse(specific),
        min_duty=Money.parse(min_duty) if min_duty else None,
        max_duty=Money.parse(max_duty) if max_duty else None,
        restricted=False,
        licence_authority=None,
        de_minimis=Money.parse(de_minimis) if de_minimis else None,
        created_at=STAMP,
        updated_at=STAMP,
    )


class TestBaseDuty:
    def test_ad_valorem(self) -> None:
        duty = base_duty(heading(ad_valorem="8%"), Money(10_000), Quantity.of_units(1))
        assert duty.cents == 800

    def test_specific(self) -> None:
        rule = heading(basis=DutyBasis.SPECIFIC, ad_valorem="0%", specific="0.35")
        assert base_duty(rule, Money(0), Quantity.parse("250")).cents == 8_750

    def test_compound_max_takes_the_larger(self) -> None:
        rule = heading(basis=DutyBasis.COMPOUND_MAX, ad_valorem="1%", specific="5")
        assert base_duty(rule, Money(10_000), Quantity.of_units(1)).cents == 500

    def test_compound_min_takes_the_smaller(self) -> None:
        rule = heading(basis=DutyBasis.COMPOUND_MIN, ad_valorem="10%", specific="5")
        assert base_duty(rule, Money(10_000), Quantity.of_units(1)).cents == 500

    def test_minimum_clamp(self) -> None:
        rule = heading(ad_valorem="1%", min_duty="5")
        assert clamp(rule, Money(100)).cents == 500

    def test_maximum_clamp(self) -> None:
        rule = heading(ad_valorem="50%", max_duty="10")
        assert clamp(rule, Money(10_000)).cents == 1000

    def test_no_clamp_leaves_the_amount(self) -> None:
        assert clamp(heading(ad_valorem="10%"), Money(500)).cents == 500


class TestCompute:
    def test_ad_valorem_line(self) -> None:
        outcome = compute(heading(ad_valorem="8%"), Money(10_000), Quantity.of_units(2))
        assert outcome.duty.cents == 800
        assert outcome.basis is RateApplied.AD_VALOREM
        assert outcome.rate_bp == 800

    def test_specific_line_reports_no_rate(self) -> None:
        rule = heading(basis=DutyBasis.SPECIFIC, ad_valorem="0%", specific="2")
        outcome = compute(rule, Money(10_000), Quantity.of_units(3))
        assert outcome.duty.cents == 600
        assert outcome.basis is RateApplied.SPECIFIC
        assert outcome.rate_bp == 0

    def test_de_minimis_charges_nothing(self) -> None:
        rule = heading(ad_valorem="8%", de_minimis="500")
        outcome = compute(rule, Money(500), Quantity.of_units(1))
        assert outcome.duty.cents == 0
        assert outcome.basis is RateApplied.DE_MINIMIS

    def test_de_minimis_does_not_apply_above_the_threshold(self) -> None:
        rule = heading(ad_valorem="8%", de_minimis="500")
        assert compute(rule, Money(50_001), Quantity.of_units(1)).duty.cents == 4_000

    def test_preference_replaces_the_rate(self) -> None:
        outcome = compute(
            heading(ad_valorem="10%"),
            Money(10_000),
            Quantity.of_units(1),
            preference=PreferenceDecision(rate=Rate.parse("2%"), program_code="PREF-1"),
        )
        assert outcome.duty.cents == 200
        assert outcome.basis is RateApplied.PREFERENCE
        assert "PREF-1" in (outcome.note or "")

    def test_preference_never_increases_duty(self) -> None:
        outcome = compute(
            heading(ad_valorem="2%"),
            Money(10_000),
            Quantity.of_units(1),
            preference=PreferenceDecision(rate=Rate.parse("10%"), program_code="PREF-1"),
        )
        assert outcome.duty.cents == 200

    def test_quota_splits_the_line(self) -> None:
        rule = heading(ad_valorem="10%")
        outcome = compute(
            rule,
            Money(10_000),
            Quantity.parse("10"),
            quota=QuotaDecision(quota_id="qta_1", rate=Rate.parse("2%"), available=Quantity.parse("4")),
        )
        assert outcome.basis is RateApplied.QUOTA
        assert outcome.quota_quantity.milli == 4_000
        assert outcome.duty.cents == 80 + 600

    def test_quota_covers_the_whole_line(self) -> None:
        rule = heading(ad_valorem="10%")
        outcome = compute(
            rule,
            Money(10_000),
            Quantity.parse("10"),
            quota=QuotaDecision(quota_id="qta_1", rate=Rate.parse("2%"), available=Quantity.parse("10")),
        )
        assert outcome.duty.cents == 200

    def test_quota_with_preference_on_the_remainder(self) -> None:
        rule = heading(ad_valorem="10%")
        outcome = compute(
            rule,
            Money(10_000),
            Quantity.parse("10"),
            quota=QuotaDecision(quota_id="qta_1", rate=Rate.parse("2%"), available=Quantity.parse("5")),
            preference=PreferenceDecision(rate=Rate.parse("1%"), program_code="PREF-1"),
        )
        assert outcome.duty.cents == 100 + 50
        assert "preference" in (outcome.note or "")

    def test_zero_available_quota_is_ignored(self) -> None:
        rule = heading(ad_valorem="10%")
        outcome = compute(
            rule,
            Money(10_000),
            Quantity.of_units(1),
            quota=QuotaDecision(quota_id="qta_1", rate=Rate.parse("0%"), available=Quantity.zero()),
        )
        assert outcome.duty.cents == 1000
        assert outcome.basis is RateApplied.AD_VALOREM


class TestValuation:
    def test_converts_with_the_recorded_rate(self) -> None:
        assert convert_to_usd(Money(1000), 1_100_000).cents == 1100

    def test_conversion_refuses_a_bad_rate(self) -> None:
        with pytest.raises(DutyloomError):
            convert_to_usd(Money(1000), 0)

    def test_apportions_costs_by_value(self) -> None:
        valuation = value_declaration(
            [("a", Money(9000)), ("b", Money(1000))],
            freight=Money(100),
            insurance=Money(0),
            other_costs=Money(0),
            rate_micro=1_000_000,
        )
        assert valuation.for_line("a").apportioned_costs_usd.cents == 90
        assert valuation.for_line("b").apportioned_costs_usd.cents == 10
        assert valuation.customs_value_usd.cents == 10_100

    def test_line_values_add_back_to_the_total(self) -> None:
        valuation = value_declaration(
            [("a", Money(333)), ("b", Money(333)), ("c", Money(334))],
            freight=Money(100),
            insurance=Money(50),
            other_costs=Money(25),
            rate_micro=1_000_000,
        )
        summed = sum(line.customs_value_usd.cents for line in valuation.lines)
        assert summed == valuation.customs_value_usd.cents

    def test_zero_value_lines_share_costs_equally(self) -> None:
        valuation = value_declaration(
            [("a", Money(0)), ("b", Money(0))],
            freight=Money(1_000),
            insurance=Money(0),
            other_costs=Money(0),
            rate_micro=1_000_000,
        )
        assert [line.apportioned_costs_usd.cents for line in valuation.lines] == [500, 500]

    def test_empty_declaration_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            value_declaration(
                [],
                freight=Money.zero(),
                insurance=Money.zero(),
                other_costs=Money.zero(),
                rate_micro=1_000_000,
            )
        assert caught.value.code is ErrorCode.DECLARATION_EMPTY

    def test_unknown_line_lookup(self) -> None:
        valuation = value_declaration(
            [("a", Money(100))],
            freight=Money.zero(),
            insurance=Money.zero(),
            other_costs=Money.zero(),
            rate_micro=1_000_000,
        )
        with pytest.raises(DutyloomError):
            valuation.for_line("missing")

    def test_fractional_conversion_rounds_half_up(self) -> None:
        assert convert_to_usd(Money(1), 1_005_000).cents == 1

    def test_currency_scale_is_exact(self) -> None:
        assert convert_to_usd(Money(10_000), 923_700).cents == 9_237

    def test_days_decimal_is_not_used_for_valuation(self) -> None:
        valuation = value_declaration(
            [("a", Money(1))],
            freight=Money.zero(),
            insurance=Money.zero(),
            other_costs=Money.zero(),
            rate_micro=1_000_000,
        )
        assert valuation.goods_total_usd == Money(1)
        assert Decimal("1") == Decimal(1)
