"""Reproduce the working trial with independently calculated monthly totals."""

from __future__ import annotations

from pathlib import Path

import pytest

from dutyloom.domain.duty import PreferenceDecision, QuotaDecision, compute
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from tests.test_engine import heading
from tests.test_handover import Command, amounts, draft, pay, trader
from tests.test_handover import desk as desk  # noqa: PLC0414


def at(clock: pytest.MonkeyPatch, day: str) -> None:
    clock.setenv("DUTYLOOM_NOW", f"2026-{day}T10:00:00Z")


def start(run: Command, number: str, duty: int) -> None:
    draft(run, number, duty * 10)
    run(f"declaration lodge --declaration {number}")


def amend(run: Command, db: Path, number: str, duty: int | None) -> None:
    run(f"declaration amend --declaration {number} --reason correction")
    line = amounts(
        db,
        "SELECT l.id FROM declaration_lines l JOIN declarations d ON d.id=l.declaration_id "
        f"WHERE d.number='{number}'",
    )[0][0]
    change = f"--unit-price {10 * duty}" if duty is not None else "--description Radios"
    run(f"declaration edit-line --declaration {number} --line {line} {change}")
    run(f"declaration lodge --declaration {number}")


def test_months(desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, "03-01")
    start(desk, "A1", 1000)
    start(desk, "A2", 500)
    march = desk("report month-close --month 2026-03")
    at(monkeypatch, "04-10")
    amend(desk, database, "A1", 800)
    amend(desk, database, "A2", 650)
    start(desk, "A3", 300)
    desk("declaration void --declaration A3 --reason duplicate")
    april = desk("report month-close --month 2026-04")
    at(monkeypatch, "05-01")
    desk("declaration void --declaration A2 --reason cancelled")
    assert march == desk("report month-close --month 2026-03")
    assert april == desk("report month-close --month 2026-04")
    # Two first lodgements in March, only A3 in April, none in May.
    assert [row["lodged"] for row in desk("report volume")["rows"]] == [2, 1, 0]
    daily = desk("report day --day 2026-04-10")
    assert daily["headings"][0]["duty"] == "$300.00"
    for period in (
        daily,
        desk("report week --ending 2026-04-11")["total"],
        desk("report week --ending 2026-04-11 --by-trader")["rows"][0],
    ):
        assert [period[k]["total"] for k in ("assessed", "amendments", "voids")] == [
            "$300.00",
            "-$50.00",
            "$300.00",
        ]
        assert period["closing"] == "$1,450.00"
    revenue = desk("report revenue")["rows"][::-1]
    trend = desk("report duty-by-month --month 2026-05 --months 3")["rows"]
    heading_trend = desk("report heading-trend --heading 8517.12 --month 2026-05 --months 3")["rows"]
    matrix = desk("report duty-matrix --month 2026-05 --months 3")
    assert matrix["totals"] == ["$1,500.00", "-$50.00", "-$650.00"]
    assert matrix["grand_total"] == "$800.00"
    # 1000+500=1500. Then 1500+300-200+150-300=1450. May removes 650.
    for i, (opening, charged, delta, void, closing) in enumerate(
        [
            ("$0.00", "$1,500.00", "$0.00", "$0.00", "$1,500.00"),
            ("$1,500.00", "$300.00", "-$50.00", "$300.00", "$1,450.00"),
            ("$1,450.00", "$0.00", "$0.00", "$650.00", "$800.00"),
        ]
    ):
        month = f"2026-0{i + 3}"
        close = desk(f"report month-close --month {month}")
        digest = desk(f"report digest --month {month}")
        bounds = f"--since {month}-01 --until {month}-{30 if i == 1 else 31}"
        trial = desk(f"report trial-balance {bounds}")
        by_trader = desk(f"report duty-by-trader {bounds}")["rows"][0]
        for row in (trial, trend[i], revenue[i], by_trader, close, digest):
            assert (row["opening"], row["closing"]) == (opening, closing)
        for row in (trial, trend[i], revenue[i], by_trader):
            assert (row["charges"], row["amendments"], row["voids"]) == (charged, delta, void)
        assert [close[k]["total"] for k in ("assessed", "amendments", "voids")] == [charged, delta, void]
        assert (digest["charged"], digest["amendments_delta"], digest["void_charge"]) == (
            charged,
            delta,
            void,
        )
        heading_report = desk(f"report duty-by-heading {bounds}")
        assert (
            revenue[i]["total"]
            == matrix["totals"][i]
            == heading_report["duty_total"]
            == heading_trend[i]["duty"]
        )


@pytest.mark.parametrize(
    ("decrease", "final", "paid", "due", "interest", "age"),
    [
        # 12%, 2 grace days. March has 58 chargeable days, April 10 has 18.
        (False, None, 0, "$10,000.00", "$190.68", 60),  # 10000 x .12 x 58/365
        (False, 8000, 0, "$8,000.00", "$152.54", 60),  # 8000 x .12 x 58/365
        (False, 12000, 0, "$12,000.00", "$202.51", 60),  # 190.68 + 11.83
        (True, 10000, 0, "$10,000.00", "$164.37", 60),  # 152.54 + 11.83
        (False, 12000, 4000, "$8,000.00", "$126.24", 60),  # 6000 x .12 x 58/365 + 11.83
        (False, 12000, 10000, "$2,000.00", "$11.83", 20),  # 2000 x .12 x 18/365
    ],
)
def test_layers(
    desk: Command,
    database: Path,
    monkeypatch: pytest.MonkeyPatch,
    decrease: bool,
    final: int | None,
    paid: int,
    due: str,
    interest: str,
    age: int,
) -> None:
    at(monkeypatch, "03-01")
    desk("config set-late-interest --rate 12% --grace-days 2")
    start(desk, "K1", 10000)
    at(monkeypatch, "03-21")
    if decrease:
        amend(desk, database, "K1", 8000)
    if paid:
        pay(desk, paid, "2026-03-20T10:00:00Z")
    at(monkeypatch, "04-30" if final is None else "04-10")
    amend(desk, database, "K1", final)
    at(monkeypatch, "04-30")
    row = desk("report aging")["rows"][0]
    assert (row["age_days"], row["balance"], row["interest"]) == (age, due, interest)
    assert desk("report interest --month 2026-04")["to_date"] == interest
    assert desk("report statement --trader FOX")["interest"] == interest
    assert desk("report forecast")["undated"] == due
    assert desk("report aging-by-trader")["rows"][0]["oldest_days"] == age
    assert desk("report exposure")["rows"][0]["interest"] == interest
    letter = desk("trader letter --trader FOX")
    assert letter["interest"] == interest
    assert letter["lines"][0]["days_late"] == age
    assert any(
        r["kind"] == "interest_due" and r["amount"] == interest for r in desk("report exceptions")["rows"]
    )
    if decrease:
        desk("declaration waive-interest --declaration K1 --reason review")
        assert desk("report waivers")["rows"][0]["held_back"] == interest
        desk("declaration revoke-interest-waiver --declaration K1 --reason done")
        desk("dispute open --declaration K1 --reason invoice")
        assert desk("report disputes")["rows"][0]["frozen_interest"] == interest
        assert desk("report aging")["rows"][0]["interest"] == "$0.00"


def test_unresolved_movement(
    desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    at(monkeypatch, "03-10")
    desk(
        "licence add --trader FOX --heading 8517.12 --authority Port --reference L1 "
        "--from 2026-01-01 --to 2026-03-14"
    )
    desk("declaration create --number A1 --shipment S-FOX --currency USD")
    desk(
        "declaration add-line --declaration A1 --heading 8517.12 --description Goods --quantity 1 "
        "--unit-price 500 --origin JP --licence L1"
    )
    desk("declaration lodge --declaration A1")
    start(desk, "A2", 100)
    desk("bond add --trader FOX --reference B1 --kind surety --limit 500 --valid-until 2026-03-15T10:00:00Z")
    tid = desk("bond transit-open --declaration A1 --bond B1 --destination CAI --days 5")["transit"]
    assert any(
        row["reference"] == tid and row["priority"] == "due_soon" for row in desk("report actions")["rows"]
    )
    # Five days to noon in Cairo. At noon the bond still covers $10, a second later it cannot.
    at(monkeypatch, "03-15")
    defer = "bond defer --bond B1 --declaration A2 --amount 10 --dry-run"
    desk(defer)
    assert desk("bond list")["rows"][0]["usable"]
    assert desk("report transit")["overdue"] == 0
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-03-15T10:00:01Z")
    desk(defer, 2)
    desk("bond transit-open --declaration A2 --bond B1 --destination CAI --days 1 --dry-run", 2)
    assert desk("report bonds")["rows"][0]["status"] == "expired"
    assert desk("bond list")["rows"][0]["state"] == "expired"
    for swept in (False, True):
        if swept:
            at(monkeypatch, "03-18")
            desk("data sweep")
        for cmd in ("bond transit-list", "bond transit-overdue"):
            row = desk(cmd)["rows"][0]
            assert row["id"] == tid
            assert row["overdue"]
        assert desk("report transit")["overdue"] == 1
        blocking = {r["reference"] for r in desk("report actions")["rows"] if r["priority"] == "blocking"}
        assert {tid, "L1", "B1"} <= blocking
        desk(f"bond transit-extend --transit {tid} --days 2 --reason delay", 2)
        assert "transit-close --arrived-at" in capsys.readouterr().err
        desk("bond close B1 --reason done", 2)
    # Arrived one day late, recorded two days later. Keep both the deadline and the actual instant.
    close = f"bond transit-close --transit {tid} --arrived-at 2026-03-16T10:00:00Z"
    assert desk(close + " --dry-run")["rows"][0]["late"]
    assert desk("report transit")["overdue"] == 1
    assert desk(close)["rows"][0]["late"]
    assert amounts(
        database, "SELECT state, substr(closed_at,1,10), substr(deadline_at,1,10) FROM transit_movements"
    ) == [("closed", "2026-03-16", "2026-03-15")]
    for cmd in ("report transit", "report actions", "bond transit-list", "bond transit-overdue"):
        assert tid not in str(desk(cmd))
    desk(close, 2)


@pytest.mark.parametrize(
    ("rate", "floor", "cap", "quota", "expected"),
    [
        ("0%", "50", None, None, 0),  # 6 x 40 x 0% = 0 despite the 50 minimum
        ("2%", "50", None, None, 480),  # 240 x 2% = 4.80
        ("8%", None, "12", None, 1200),  # min(19.20,12) = 12
        ("2%", "50", None, 2, 400),  # 2 x 40 x 1% + 4 x 40 x 2% = 4.00
    ],
)
def test_preference(rate: str, floor: str | None, cap: str | None, quota: int | None, expected: int) -> None:
    result = compute(
        heading(min_duty=floor, max_duty=cap),
        Money(24000),
        Quantity.of_units(6),
        preference=PreferenceDecision(Rate.parse(rate), "P0"),
        quota=QuotaDecision("Q", Rate.parse("1%"), Quantity.of_units(quota)) if quota else None,
    )
    assert result.duty.cents == expected


def test_free_program_at_lodgement(desk: Command) -> None:
    desk(
        "tariff add --code 3304.99 --description Creams --unit kg --basis ad_valorem "
        "--ad-valorem 10% --min-duty 50"
    )
    desk(
        "program add --code P0 --name Free --agreement FTA --reduced-rate 0% --origins DE "
        "--valid-from 2026-01-01 --valid-to 2026-12-31 --no-certificate"
    )
    desk("program activate P0")
    desk("declaration create --number D1 --shipment S-FOX --currency USD")
    desk(
        "declaration add-line --declaration D1 --heading 3304.99 --description Creams "
        "--quantity 6 --unit-price 40 --origin DE --program P0"
    )
    # Normal max(240 x 10%, 50) = 50. P0 replaces that with 240 x 0% = 0.
    assert desk("declaration preview --declaration D1")["lines"][0]["duty"] == "$0.00"
    assert desk("declaration lodge --declaration D1")["rows"][0]["duty"] == "$0.00"


def test_origin_and_preview(
    desk: Command, tmp_path: Path, database: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    desk("declaration create --number D1 --shipment S-FOX --currency USD")
    cmd = (
        "declaration add-line --declaration D1 --heading 8517.12 --description Goods "
        "--quantity 2 --unit-price 50 --origin "
    )
    desk(cmd + "Germany", 2)
    assert "origin" in capsys.readouterr().err
    path = tmp_path / "lines.csv"
    path.write_text(
        "heading,description,quantity,unit_price,origin\n8517.12,Goods,2,50,Germany\n", encoding="utf8"
    )
    desk(f"data import-lines --declaration D1 '{path}'", 2)
    assert "origin" in capsys.readouterr().err
    # Plan one line worth 2 x 50, commit zero rows.
    plan = desk(cmd + "de --dry-run")
    assert plan["lines"] == 1
    assert plan["rows"][0]["description"] == "Goods"
    assert amounts(database, "SELECT COUNT(*) FROM declaration_lines") == [(0,)]
    desk(cmd + "de")
    lid = amounts(database, "SELECT id FROM declaration_lines")[0][0]
    desk(f"declaration edit-line --declaration D1 --line {lid} --origin D3", 2)
    assert "origin" in capsys.readouterr().err
    assert desk("declaration lodge --declaration D1")["assessment"]["total"] == "$10.00"


def test_bank_returns(desk: Command, tmp_path: Path, database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, "03-30")
    cmd = (
        "payment record --trader FOX --amount 300 --method transfer "
        "--reference CH7 --received-at 2026-03-30T09:00:00Z"
    )
    pid = desk(cmd)["payment"]["id"]
    desk(cmd.replace("09:00:00Z", "11:00:00+02:00"), 2)
    desk(cmd + " --dry-run", 2)
    assert amounts(database, "SELECT count(*) FROM payments") == [(1,)]
    at(monkeypatch, "04-06")
    desk(f"payment reverse --payment {pid} --reason bounced")
    bank = tmp_path / "bank.csv"
    header = "value_date,amount,reference\n"
    receipt = "2026-03-30,300,CH7\n"
    reversal = "2026-04-06,-300,CH7\n"
    cmd = f"payment reconcile --trader FOX --file '{bank}' --tolerance-days 0"
    # March +300 and April -300 cancel. Each bank movement gets one partner.
    for data, total in [(receipt, "300.00"), (reversal, "-300.00"), (receipt + reversal, "0.00")]:
        bank.write_text(header + data, encoding="utf8")
        report = desk(cmd)
        assert report["balanced"]
        assert report["matched_total"] == report["statement_total"] == total
        assert all(row["kind"] == "returned" and row["payment_id"] == pid for row in report["rows"])
    bank.write_text(header + reversal + reversal, encoding="utf8")
    assert desk(cmd, 1)["counts"]["unmatched_statement"] == 1
    march = desk("report cash --month 2026-03")
    april = desk("report cash --month 2026-04")
    assert not march["has_returns"]
    assert april["has_returns"]
    assert "balanced" not in april
    assert april["net"] == "-$300.00"


@pytest.mark.parametrize(("basis", "specific"), [("compound_max", "6"), ("compound_min", "2")])
def test_compound(desk: Command, basis: str, specific: str) -> None:
    desk(
        f"tariff add --code 3304.99 --description Oil --unit kg --basis {basis} "
        f"--ad-valorem 10% --specific {specific}"
    )
    desk("declaration create --number D1 --shipment S-FOX --currency USD")
    desk(
        "declaration add-line --declaration D1 --heading 3304.99 --description Oil "
        "--quantity 6 --unit-price 40 --origin DE"
    )
    desk("declaration lodge --declaration D1")
    # 6 x 40 x 10% = 24. Specific wins with 36 on max and 12 on min.
    row = desk("report duty-by-rule")["rows"][0]
    assert (row["rule"], row["lines"], row["duty"]) == ("specific", 1, f"${6 * int(specific)}.00")


def test_currency(desk: Command, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DUTYLOOM_DB_PATH", str(tmp_path / "base.db"))
    trader(desk, "FOX")
    desk("tariff add --code 8517.12 --description radios --unit pcs --basis ad_valorem --ad-valorem 10%")
    draft(desk)
    # USD 1000 x 1 x 10% = 100 without a rate row.
    assert desk("declaration lodge --declaration D1")["assessment"]["total"] == "$100.00"
    desk("fx record --currency EUR --rate 1.25 --effective-from 2026-01-01T00:00:00Z")
    draft(desk, "D2", currency="EUR", costs="--freight 20 --insurance 3 --other-costs 1")
    data = desk("declaration valuation D2")
    # EUR 24 x 1.25 = USD 30.
    assert [data[k] for k in ("freight", "insurance", "other_costs")] == ["EUR 20.00", "EUR 3.00", "EUR 1.00"]
    assert data["costs_total_usd"] == "$30.00"


@pytest.mark.parametrize(
    ("new", "restored", "closing"),
    [
        (90, "$0.00", "$10.00"),  # 90 - 35 - 45 = 10
        (60, "$20.00", "$0.00"),  # 60 - 35 leaves 25 written off
        (30, "$45.00", "-$5.00"),  # 30 - 35 leaves 5 credit
    ],
)
def test_carried_write_off(
    desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch, new: int, restored: str, closing: str
) -> None:
    at(monkeypatch, "03-01")
    start(desk, "DA", 100)
    desk("declaration write-off --declaration DA --amount 45 --reason debt")
    pay(desk, 35, "2026-03-01T09:00:00Z")
    before = desk("report month-close --month 2026-03")
    assert before["closing"] == "$20.00"
    at(monkeypatch, "04-05")
    amend(desk, database, "DA", new)
    assert desk("report month-close --month 2026-03") == before
    assert desk("report write-offs --month 2026-03")["written_off"] == "$45.00"
    close = desk("report month-close --month 2026-04")
    assert (close["opening"], close["restores"], close["closing"]) == ("$20.00", restored, closing)
    assert desk("report statement --trader FOX")["closing_balance"] == closing
    assert desk("data invariants")["holds"]


def test_void_with_abandonment(desk: Command, monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, "03-01")
    start(desk, "DA", 100)
    desk("declaration write-off --declaration DA --amount 20 --reason debt")
    at(monkeypatch, "04-05")
    desk("declaration void --declaration DA --reason cancelled")
    # March 100 - 20 = 80. April opening 80 + 20 restoration - 100 void = 0.
    close = desk("report month-close --month 2026-04")
    assert (close["opening"], close["restores"], close["closing"]) == ("$80.00", "$20.00", "$0.00")
    assert desk("report statement --trader FOX")["closing_balance"] == "$0.00"
    assert desk("data invariants")["holds"]


def test_interleaved_layers(desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    at(monkeypatch, "03-01")
    start(desk, "FIRST", 100)
    at(monkeypatch, "03-20")
    start(desk, "SECOND", 70)
    at(monkeypatch, "04-10")
    amend(desk, database, "FIRST", 150)
    at(monkeypatch, "04-30")
    cmd = "payment record --trader FOX --amount 120 --method transfer --received-at 2026-04-30T07:00:00Z"
    # Oldest 100 on FIRST, then 20 of SECOND, then FIRST's April increase is last.
    for suffix in (" --dry-run", ""):
        paid = desk(cmd + suffix)
        assert [(r["declaration"], r["amount"]) for r in paid["allocations"]] == [
            ("FIRST", "$100.00"),
            ("SECOND", "$20.00"),
        ]
    aging = desk("report aging")["rows"]
    assert [(row["declaration"], row["balance"], row["age_days"]) for row in aging] == [
        ("SECOND", "$50.00", 41),
        ("FIRST", "$50.00", 20),
    ]
    # April 170 + 50 - 120 = 100. A May reversal restores all 220.
    before = desk("report month-close --month 2026-04")
    at(monkeypatch, "05-01")
    desk(f"payment reverse --payment {paid['payment']['id']} --reason failed")
    assert desk("report month-close --month 2026-04") == before
    may = desk("report month-close --month 2026-05")
    assert (may["opening"], may["reversals"], may["closing"]) == ("$100.00", "$120.00", "$220.00")


@pytest.mark.parametrize("decision", ["waiver", "dispute"])
def test_text_change_with_decision(
    desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch, decision: str
) -> None:
    at(monkeypatch, "03-01")
    desk("config set-late-interest --rate 12% --grace-days 2")
    start(desk, "DD", 10000)
    at(monkeypatch, "03-05")
    pay(desk, 4000, "2026-03-05T09:00:00Z")
    waiver = decision == "waiver"
    command = "declaration waive-interest" if waiver else "dispute open"
    desk(f"{command} --declaration DD --reason review")
    at(monkeypatch, "04-30")
    for _ in range(2):
        amend(desk, database, "DD", None)
    # 6000 x 12% x 58 / 365 = 114.41 held back, zero actually charged.
    report, field = ("waivers", "held_back") if waiver else ("disputes", "frozen_interest")
    assert desk(f"report {report}")["rows"][0][field] == "$114.41"
    assert desk("report aging")["rows"][0]["interest"] == "$0.00"
    assert desk("report statement --trader FOX")["interest"] == "$0.00"
    assert desk("report interest --month 2026-03")["to_date"] == "$0.00"
    desk(f"{command} --declaration DD --reason duplicate", 2)
    if waiver:
        desk("declaration revoke-interest-waiver --declaration DD --reason resolved")
        assert desk("report aging")["rows"][0]["interest"] == "$114.41"
        assert desk("report interest --month 2026-03")["to_date"] == "$0.00"
