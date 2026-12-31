"""Independent desk cases. Run with a real database on disk, one CLI call per step."""

from __future__ import annotations

import json
import re
import shlex
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import click
import pytest

from dutyloom.cli.app import cli as root
from dutyloom.cli.app import main
from dutyloom.clock import FixedClock, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from dutyloom.store import migrations
from dutyloom.store.db import Store
from tests.conftest import CliResult

Command = Callable[..., dict[str, Any]]


@pytest.fixture
def desk(cli: Callable[..., CliResult], monkeypatch: pytest.MonkeyPatch) -> Command:
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-12-30T10:00:00Z")
    monkeypatch.setenv("DUTYLOOM_TZ", "Africa/Cairo")

    def run(command: str, code: int = 0) -> dict[str, Any]:
        result = cli(*shlex.split(command))
        assert result.code == code, (command, result.text)
        return result.payload if result.has_payload else {}

    seed(run)
    return run


def seed(run: Command) -> None:
    run("fx record --currency USD --rate 1 --effective-from 2026-01-01T00:00:00Z")
    run("tariff add --code 8517.12 --description radios --unit pcs --basis ad_valorem --ad-valorem 10%")
    trader(run, "FOX")


def trader(run: Command, code: str) -> None:
    run(f"trader add --code {code} --name {code}")
    run(
        f"shipment add --reference S-{code} --trader {code} --mode sea --port ALEX "
        "--arrival 2026-01-01T09:00:00Z"
    )


def draft(
    run: Command,
    number: str = "D1",
    price: int = 1000,
    owner: str = "FOX",
    currency: str = "USD",
    costs: str = "",
) -> None:
    run(f"declaration create --number {number} --shipment S-{owner} --currency {currency} {costs}")
    line(run, number, price)


def line(run: Command, number: str, price: int) -> None:
    run(
        f"declaration add-line --declaration {number} --heading 8517.12 --description Radio "
        f"--quantity 1 --unit-price {price} --origin JP"
    )


def lodge(
    run: Command, number: str = "D1", price: int = 1000, owner: str = "FOX", at: str = "2026-12-20T10:00:00Z"
) -> str:
    draft(run, number, price, owner)
    return str(run(f"declaration lodge --declaration {number} --lodged-at {at}")["assessment"]["id"])


def pay(
    run: Command, amount: int, at: str = "2026-12-22T12:00:00Z", owner: str = "FOX", reference: str = "BANK"
) -> str:
    result = run(
        f"payment record --trader {owner} --amount {amount} --method transfer "
        f"--received-at {at} --reference {reference}"
    )
    return str(result["payment"]["id"])


def refund(run: Command, aid: str, amount: int) -> None:
    cid = run(f"payment refund-open --assessment {aid} --amount {amount} --reason excess")["claim"]
    run(f"payment refund-submit --claim {cid}")
    run(f"payment refund-decide --claim {cid} --approve")
    run(f"payment refund-pay --claim {cid} --reference REF1")


def give_back(run: Command, amount: int, owner: str = "FOX") -> None:
    run(
        f"payment credit-refund --trader {owner} --amount {amount} --reason surplus "
        "--received-at 2026-12-29T12:00:00Z"
    )


def test_paid_claim_consumes_credit_once(desk: Command) -> None:
    aid = lodge(desk)
    desk("declaration write-off --declaration D1 --amount 20 --reason insolvency")
    pay(desk, 95)
    refund(desk, aid, 15)
    # 100 - 20 - 95 + 15 = 0. A second payout would leave the broker short 15.
    assert desk("report credit")["total_credit"] == "$0.00"
    assert desk("report statement --trader FOX")["closing_balance"] == "$0.00"
    desk(f"payment refund-open --assessment {aid} --amount 15 --reason duplicate", 2)
    lodge(desk, "D2", 500)
    # The second declaration owes 500 x 10% = 50, never 50 - 15.
    duty = desk("trader duty FOX")
    assert duty["outstanding_total"] == duty["rows"][0]["outstanding"] == "$50.00"
    assert desk("report aging")["total_outstanding"] == "$50.00"
    assert desk("data invariants")["holds"]


def test_refunded_receipt_cannot_pay_again(desk: Command) -> None:
    pid = pay(desk, 40)
    give_back(desk, 40)
    lodge(desk, price=400)
    # 40 received - 40 returned = 0 available for the new $40 charge.
    desk(f"payment apply --payment {pid} --declaration D1 --amount 40", 2)
    desk(f"payment allocate --payment {pid}", 2)
    desk("declaration release --declaration D1", 2)
    assert desk("report trial-balance")["closing"] == "$40.00"


def test_unlinked_returns_survive_reopening(
    desk: Command, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "legacy.db"
    monkeypatch.setenv("DUTYLOOM_DB_PATH", str(database))
    current = migrations.MIGRATIONS
    monkeypatch.setattr(migrations, "MIGRATIONS", current[:25])
    seed(desk)
    draft(desk)
    # Reproduce the stored version 25 bill and receipts without running today's
    # assessment and allocation writers against the old schema.
    first, second, cid = "bank1", "bank2", "claim"
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
            UPDATE declarations SET state = 'paid', lodged_at = '2026-12-20T10:00:00Z';
            INSERT INTO assessments
                SELECT 'bill', id, 1, 'final', 100000, 10000, 0, 0, 10000, NULL, lodged_at
                FROM declarations;
            INSERT INTO assessment_lines
                SELECT 'item', 'bill', id, '8517.12', description, quantity_milli,
                       100000, 10000, 0, 'ad_valorem', 1000, 0, NULL, NULL, NULL
                FROM declaration_lines;
            INSERT INTO payments (id, trader_id, amount_cents, method, reference, received_at, created_at)
                SELECT 'bank1', id, 11500, 'transfer', 'BANK', '2026-12-22T12:00:00Z', created_at
                FROM traders;
            INSERT INTO payments (id, trader_id, amount_cents, method, reference, received_at, created_at)
                SELECT 'bank2', id, 2400, 'transfer', 'BANK2', '2026-12-23T12:00:00Z', created_at
                FROM traders;
            INSERT INTO payment_allocations
                VALUES ('allocation', 'bank1', 'bill', 10000, '2026-12-22T12:00:00Z');
            INSERT INTO refund_claims (id, assessment_id, trader_id, amount_cents, reason, state, opened_at)
                SELECT 'claim', 'bill', id, 1300, 'excess', 'approved', created_at FROM traders;
        """)
    # Version 25 did not write per-receipt amounts in payout events.
    clock = FixedClock(parse_instant("2026-12-30T10:00:00Z"))
    with Store(database, clock=clock) as store, store.transaction("legacy") as session:
        repos = Repos.of(session)
        claim = repos.refunds.transition(cid, RefundState.PAID, reference="REF1")
        repos.credit_refunds.create(claim.trader_id, Money(900), "surplus", None, clock.now(), "legacy")
    assert amounts(database, "SELECT COUNT(*) FROM audit_events, json_each(payload,'$.receipt_cents')") == [
        (0,)
    ]
    # Original unlinked schema. 115 + 24 - 100 - 13 - 9 = 17 on the newer receipt.
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM refund_claims WHERE state='paid'").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM credit_refunds").fetchone() == (1,)
    assert amounts(database, "SELECT max(version) FROM schema_migrations") == [(25,)]
    monkeypatch.setattr(migrations, "MIGRATIONS", current)
    assert desk("report credit")["total_credit"] == "$17.00"
    assert amounts(database, "SELECT max(version) FROM schema_migrations") == [(current[-1].version,)]
    assert desk("report statement --trader FOX")["closing_balance"] == "-$17.00"
    assert desk("report unapplied")["total"] == "$17.00"
    lodge(desk, "D2", 200)
    desk(f"payment apply --payment {first} --declaration D2 --amount 1", 2)
    desk(f"payment apply --payment {second} --declaration D2 --amount 18", 2)
    desk(f"payment apply --payment {second} --declaration D2 --amount 17")
    assert desk("trader duty FOX")["outstanding_total"] == "$3.00"


@pytest.mark.parametrize(
    ("stamp", "nov", "dec"),
    [
        ("2026-11-30T23:59:59+02:00", 1, 0),
        ("2026-12-01T00:00:00+02:00", 0, 1),
        ("2026-12-01T00:00:01+02:00", 0, 1),
    ],
)
def test_month_boundary(desk: Command, stamp: str, nov: int, dec: int) -> None:
    lodge(desk, price=260, at=stamp)
    pay(desk, 9, stamp)
    # $26 charged and $9 received exactly once, including at Cairo midnight.
    for month, count in (("11", nov), ("12", dec)):
        close = desk(f"report month-close --month 2026-{month}")
        assert close["assessed"]["total"] == f"${26 * count}.00"
        assert close["collected"]["total"] == f"${9 * count}.00"
        assert desk(f"report cash --month 2026-{month}")["net"] == "$" + str(9 * count) + ".00"
    assert len(desk("payment find --until 2026-11-30")["rows"]) == nov
    label = "2026-11" if nov else "2026-12"
    assert desk("report revenue")["rows"][0]["month"] == label
    assert [row["month"] for row in desk("report volume")["months"] if row["lodged"]] == [label]


def test_repeated_cairo_hour(desk: Command, tmp_path: Path) -> None:
    lodge(desk, at="2026-10-15T09:00:00Z")
    bank = tmp_path / "receipt.csv"
    bank.write_text(
        "trader,amount,method,reference,received_at\nFOX,50,transfer,E7,2026-10-29T21:30:00Z\n",
        encoding="utf-8",
    )
    desk(f"data import-payments '{bank}'")
    desk(f"data import-payments '{bank}'", 2)
    # 23:30 +02 is in hour 25 of the local day. $100 - $50 = $50.
    assert desk("report aging")["total_outstanding"] == "$50.00"


def test_past_close_and_future_receipt(desk: Command) -> None:
    lodge(desk, at="2026-11-28T10:00:00Z")
    pay(desk, 40)
    # November owes 100 and December owes 100 - 40. January cannot settle either today.
    desk("payment record --trader FOX --amount 60 --method cash --received-at 2031-01-01T10:00:00Z", 2)
    desk("declaration release --declaration D1", 2)
    assert desk("report month-close --month 2026-11")["outstanding"]["total"] == "$100.00"
    assert desk("report month-close --month 2026-12")["outstanding"]["total"] == "$60.00"


def test_reversal_in_next_month(desk: Command) -> None:
    lodge(desk, at="2026-11-17T10:00:00Z")
    pid = pay(desk, 35, "2026-11-19T12:00:00Z")
    desk(f"payment reverse --payment {pid} --reason bounced")
    # +35 in November, -35 in December. November owed 65, December owes 100.
    for month, net, due in (("11", "$35.00", "$65.00"), ("12", "-$35.00", "$100.00")):
        assert desk(f"report cash --month 2026-{month}")["net"] == net
        assert desk(f"report collections --month 2026-{month}")["net"] == net
        assert desk(f"report month-close --month 2026-{month}")["outstanding"]["total"] == due
        assert desk(f"report trial-balance --until 2026-{month}-30")["closing"] == due


def test_interest_before_month_starts(desk: Command) -> None:
    lodge(desk)
    desk("config set-late-interest --rate 36.5%")
    pay(desk, 40)
    # $60 x 36.5% x 10 / 365 = $0.60. January has elapsed zero days.
    assert desk("report interest --month 2026-12")["accrued"] == "$0.60"
    assert desk("report interest --month 2027-01")["accrued"] == "$0.00"


def amounts(database: Path, sql: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(database)) as db:
        return db.execute(sql).fetchall()


def test_bond_draws(desk: Command, database: Path) -> None:
    lodge(desk)
    lodge(desk, "D2")

    def check(action: str, used: int, code: int = 0) -> None:
        desk(action, code)
        rows = amounts(
            database,
            """
            SELECT b.used_cents, coalesce(sum(d.amount_cents),0) FROM bonds b
            LEFT JOIN bond_deferrals d ON d.bond_id=b.id AND d.released_at IS NULL
            GROUP BY b.id
        """,
        )
        assert all(actual == draws for actual, draws in rows)
        assert sum(actual for actual, _ in rows) == used * 100

    add = "bond add --trader FOX --kind guarantee --limit 120 --valid-until 2027-02-01T00:00:00Z"
    check(add + " --reference B9", 0)
    check("bond defer --bond B9 --declaration D1 --amount 90", 90)
    # 90 - 35 = 55 open, then 55 - 55 = 0.
    check("bond settle --bond B9 --amount 35", 55)
    check("bond settle --bond B9 --amount 55", 0)
    check("bond close B9 --reason done", 0)
    check("bond settle --bond B9 --amount 1", 0, 2)
    assert amounts(database, "SELECT state FROM bonds") == [("closed",)]
    check(add + " --reference B1", 0)
    check(add + " --reference B2", 0)
    check("bond defer --bond B1 --declaration D1 --amount 60", 60)
    check("bond defer --bond B1 --declaration D2 --amount 40", 100)
    check("bond adjust --bond B1 --limit 100 --reason revised", 100)
    check("bond transfer --from B1 --to B2 --declaration D1 --amount 17", 100)
    check("bond renew --bond B2 --reference B3 --valid-until 2027-05-01T00:00:00Z", 100)
    # D1 had 43 + 17 on two bonds. Only D2's 40 may survive its void.
    check("declaration void --declaration D1 --reason cancelled", 40)
    check("bond deferrals B1", 40)
    check("bond settle --bond B1 --amount 41", 40, 2)
    check("bond settle --bond B1 --amount 40", 0)
    check("bond expire", 0)


def test_unswept_lapse(desk: Command, database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lodge(desk)
    desk(
        "bond add --trader FOX --kind guarantee --limit 120 --valid-until 2027-02-01T00:00:00Z --reference B1"
    )
    tid = desk("bond transit-open --declaration D1 --bond B1 --destination PORT --days 1")["transit"]
    # 1 calendar day + 1 minute, still stored as open before the sweep.
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-12-31T10:01:00Z")
    desk(f"bond transit-close --transit {tid} --dry-run", 2)
    desk(f"bond transit-close --transit {tid}", 2)
    assert tid in str(desk("bond transit-overdue"))
    desk("data sweep")
    assert amounts(database, "SELECT state, closed_at FROM transit_movements") == [("expired", None)]
    desk(f"bond transit-close --transit {tid}", 2)


@pytest.mark.parametrize("kind", ["declarations", "lines", "payments", "documents"])
def test_export_into_new_book(
    kind: str, desk: Command, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    costs = "--freight 120 --insurance 11.15 --other-costs 3.90"
    draft(desk, costs=costs)
    desk("declaration attach --declaration D1 --kind invoice --reference INV7 --issued 2026-12-13")
    path = tmp_path / f"{kind}.csv"
    if kind in ("declarations", "documents"):
        desk(f"data export-{kind} '{path}'")
    original = desk("declaration lodge --declaration D1")
    # (1000 + 120 + 11.15 + 3.90) x 0.10 = 113.505, half up to 113.51.
    assert original["assessment"]["total"] == "$113.51"
    if kind == "lines":
        desk(f"data export-lines '{path}'")
    if kind == "payments":
        pay(desk, 31)
        pid = pay(desk, 25, reference="VOID")
        desk(f"payment reverse --payment {pid} --reason bounced")
        desk(f"data export-payments '{path}'")
    monkeypatch.setenv("DUTYLOOM_DB_PATH", str(tmp_path / "fresh.db"))
    seed(desk)
    if kind == "declarations":
        desk(f"data import-declarations '{path}'")
        line(desk, "D1", 1000)
    elif kind == "lines":
        desk(f"declaration create --number D1 --shipment S-FOX --currency USD {costs}")
        desk(f"data import-lines --declaration D1 '{path}'")
    else:
        draft(desk, costs=costs)
        if kind == "documents":
            desk(f"data import-documents '{path}'")
            papers = desk("declaration documents D1")["rows"]
            assert len(papers) == 1
            assert papers[0]["reference"] == "INV7"
            assert papers[0]["issued_on"] == "2026-12-13"
    assert desk("declaration lodge --declaration D1")["assessment"]["total"] == "$113.51"
    if kind == "payments":
        desk(f"data import-payments '{path}'")
        # 113.51 - 31 - 25 + 25 = 82.51.
        assert desk("trader duty FOX")["outstanding_total"] == "$82.51"
        assert desk("report cash --month 2026-12")["net"] == "$31.00"


def test_readme_backup(desk: Command, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lodge(desk)
    monkeypatch.chdir(tmp_path)
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    commands = [
        s.split("#")[0].strip().removeprefix("dutyloom ")
        for s in readme.splitlines()
        if s.startswith(("dutyloom data backup", "dutyloom data verify"))
    ]
    assert len(commands) == 2
    for command in commands:
        desk(command)
    pay(desk, 50)
    # Restoring the pre-payment snapshot takes $50 back to $100 outstanding.
    assert desk("trader duty FOX")["outstanding_total"] == "$50.00"
    desk(f"data restore {commands[1].split()[-1]} --yes")
    assert desk("trader duty FOX")["outstanding_total"] == "$100.00"


@pytest.mark.parametrize(
    ("at", "total"), [("2026-12-14T23:59:59Z", "$6.87"), ("2026-12-15T00:00:00Z", "$7.87")]
)
def test_lodgement_quote(
    desk: Command, at: str, total: str, database: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    desk("config set-fee 0.37")
    desk("fx record --currency JPY --rate 0.0065 --effective-from 2026-12-01T00:00:00Z")
    draft(desk, price=10000, currency="JPY")
    desk("fx record --currency JPY --rate 0.0075 --effective-from 2026-12-15T00:00:00Z")
    command = "declaration lodge --declaration D1 --lodged-at "
    desk(command + "2026-11-30T23:59:59Z", 2)
    # 10,000 whole yen x .0065 or .0075 x 10%, plus 37 cents.
    preview = desk(command + at + " --dry-run")["charge"]
    assert preview["totals"]["total"] == total
    if total == "$7.87":
        for view in ("table", "kv", "csv"):
            assert main(["--format", view, *shlex.split(command + at + " --dry-run")]) == 0
            output = capsys.readouterr().out
            assert "0.006500" in output
            assert "0.007500" in output
    assert amounts(database, "SELECT fx_rate_micro FROM declarations") == [(6500,)]
    result = desk(command + at)
    assert result["assessment"]["total"] == total
    assert amounts(database, "SELECT fx_rate_micro FROM declarations") == [
        (7500 if total == "$7.87" else 6500,)
    ]
    if total == "$7.87":
        for notices in (preview["notices"], result["notices"]):
            assert "0.0065" in str(notices)
            assert "0.0075" in str(notices)


def test_all_filtered_reports(desk: Command) -> None:
    # FOX has 100 - 24 = 76 open. Every view must stay identical after adding OWL.
    now = "2026-12-30T08:00:00Z"
    lodge(desk, at=now)
    pay(desk, 24, now)
    commands = []
    for name, cmd in cast(click.Group, root.commands["report"]).commands.items():
        options = {o for p in cmd.params for o in p.opts}
        if "--trader" not in options:
            continue
        base = f"report {name} --trader FOX"
        if "--month" in options:
            base += " --month 2026-12"
        commands.append(base)
        commands.extend(f"{base} {o}" for o in sorted(options) if o.startswith("--by-"))
    assert sum(" --by-" not in command for command in commands) >= 37
    assert len(commands) >= 58
    before = {cmd: desk(cmd) for cmd in commands}
    trader(desk, "OWL")
    aid = lodge(desk, "O1", 1000, "OWL", now)
    desk("declaration write-off --declaration O1 --amount 20 --reason shortage")
    pay(desk, 95, now, "OWL", "OTHER")
    refund(desk, aid, 5)
    give_back(desk, 3, "OWL")
    pid = pay(desk, 7, now, "OWL", "RETURN")
    desk(f"payment reverse --payment {pid} --reason bounced")
    desk(f"declaration recover --declaration O1 --amount 4 --method cash --received-at {now} --reference REC")
    # A separate paid file provides an inspection, certificate, release and re-export award.
    desk(
        "program add --code JPX --name Japan --agreement JP --reduced-rate 5% --origins JP "
        "--valid-from 2026-01-01 --valid-to 2027-01-01"
    )
    desk("declaration create --number O5 --shipment S-OWL --currency USD")
    desk(
        "declaration add-line --declaration O5 --heading 8517.12 --description Radio --quantity 1 "
        "--unit-price 300 --origin JP --program JPX --certificate JP01"
    )
    desk("declaration attach --declaration O5 --kind invoice --reference V5")
    reexport = desk("declaration lodge --declaration O5")["assessment"]["id"]
    desk("declaration assess --declaration O5")
    desk("declaration hold --declaration O5 --reason inspection")
    desk("declaration clear --declaration O5")
    pay(desk, 15, now, "OWL", "EXP5")
    desk("declaration release --declaration O5")
    desk("config set-drawback --rate 50% --window-days 90")
    cid = desk(f"drawback open --assessment {reexport} --export-reference EX5")["claim"]
    for step in ("submit", "approve", "pay"):
        desk(f"drawback {step} --claim {cid}")
    aid = lodge(desk, "O2", 850, "OWL", now)
    desk(f"payment plan-open --assessment {aid} --instalments 2 --first-due 2027-01-15")
    desk(
        "bond add --trader OWL --kind guarantee --reference B1 --limit 250 --valid-until 2027-03-01T00:00:00Z"
    )
    desk("bond defer --bond B1 --declaration O2 --amount 60")
    desk(
        "licence add --trader OWL --heading 8517.12 --authority Port --reference L1 "
        "--from 2026-01-01 --to 2027-01-01"
    )
    lodge(desk, "O3", 450, "OWL", now)
    desk("declaration waive-interest --declaration O3 --reason appeal")
    desk("dispute open --declaration O3 --reason quantity")
    lodge(desk, "O4", 600, "OWL", now)
    desk("declaration void --declaration O4 --reason withdrawn")
    desk("tariff add --code 8528.72 --description TV --unit pcs --basis ad_valorem --ad-valorem 9%")
    desk("quota open --heading 8528.72 --limit 99 --rate 4% --from 2026-12-01 --to 2026-12-31")
    desk("declaration create --number O6 --shipment S-OWL --currency USD")
    desk(
        "declaration add-line --declaration O6 --heading 8528.72 --description TV --quantity 1 "
        "--unit-price 650 --origin JP"
    )
    desk("declaration lodge --declaration O6")
    desk("declaration assess --declaration O6")
    desk("declaration amend --declaration O6 --reason correction")
    desk("declaration set-costs --declaration O6 --freight 45")
    desk("declaration lodge --declaration O6")
    draft(desk, "O7", 80, "OWL")
    assert desk("report capacity --trader OWL")["open_quotas"] == 1
    assert "correction" in str(desk("report amendments --trader OWL --by-reason"))
    assert desk("data invariants")["holds"]
    differences = {
        cmd: [key for key in set(old) | set(new) if old.get(key) != new.get(key)]
        for cmd, old in before.items()
        if (new := desk(cmd)) != old
    }
    assert not differences, str(differences)


def test_event_dates_and_retry(
    desk: Command, database: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lodge(desk)
    draft(desk, "D2")
    desk("declaration write-off --declaration D1 --amount 20 --reason insolvency")
    pay(desk, 95)
    tomorrow = "2026-12-30T22:00:00Z"
    today = "2026-12-30T21:59:59Z"
    bank = tmp_path / "bank.csv"
    bank.write_text(
        f"trader,amount,method,reference,received_at\nFOX,23,transfer,OK,{today}\nFOX,4,transfer,NO,{tomorrow}\n",
        encoding="utf-8",
    )
    record = f"payment record --trader FOX --amount 4 --method cash --reference NO --received-at {tomorrow}"

    def snapshot() -> list[str]:
        with closing(sqlite3.connect(database)) as db:
            return list(db.iterdump())

    original = snapshot()
    for cmd in (
        record,
        f"declaration lodge --declaration D2 --lodged-at {tomorrow}",
        f"payment credit-refund --trader FOX --amount 2 --reason spare --received-at {tomorrow}",
        f"declaration recover --declaration D1 --amount 3 --method cash --received-at {tomorrow}",
        f"data import-payments '{bank}'",
    ):
        for suffix in (" --dry-run", ""):
            desk(cmd + suffix, 2)
            err = capsys.readouterr().err
            assert "2026-12-31" in err, cmd
            assert "2026-12-30" in err, cmd
            assert snapshot() == original
    # 95 - 80 + 4 = 19. A refused reference can still be used a second before midnight.
    desk(record.replace(tomorrow, today))
    assert desk("report credit")["total_credit"] == "$19.00"


def test_one_window_convention() -> None:
    """Instant ranges are half open. Only effective dates and inclusive day ranges use <=."""
    src = Path(__file__).resolve().parents[1] / "src" / "dutyloom"
    for path in (src / "store").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"\bBETWEEN\s+\?\s+AND\s+\?", source, re.I), path
        for column in re.findall(r"(\w+)\s*<=\s*\?", source):
            assert column in {"valid_from", "valid_to", "period_start", "effective_from"}, path
    assert "time.max" not in (src / "clock.py").read_text(encoding="utf-8")
    for folder in ("reports", "domain", "store", "io"):
        for path in (src / folder).glob("*.py"):
            code = path.read_text(encoding="utf-8")
            assert "strict_end" not in code, path
            assert not re.search(r"(?:<=|(?<!>)>(?!=))\s*(?:window\.)?(?:until|ends_at)\b", code), path
            assert not re.search(
                r"\b(?:start|starts_at|midnight)\s*\+\s*timedelta\((?:days=1|hours=24)\)", code
            ), path


def test_prior_close_ignores_later_decisions(desk: Command, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-11-25T10:00:00Z")
    desk("config set-late-interest --rate 36.5%")
    lodge(desk, at="2026-11-20T10:00:00Z")
    lodge(desk, "D2", 500, at="2026-11-20T10:00:00Z")
    desk("declaration write-off --declaration D1 --amount 40 --reason insolvent")
    month = "--month 2026-11"
    # (100 - 40 + 50) x .365 x 10 / 365 = 1.10 as of November 30.
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-12-30T10:00:00Z")
    desk("declaration void --declaration D2 --reason duplicate")
    desk("declaration recover --declaration D1 --amount 15 --method cash --received-at 2026-12-02T10:00:00Z")
    pay(desk, 18)
    desk("declaration waive-interest --declaration D1 --reason review")
    close = desk(f"report month-close {month}")
    assert close["assessed"]["total"] == "$150.00"
    # The December void cannot erase November's 100 + 50 in the revenue register.
    assert [(r["month"], r["total"]) for r in desk("report revenue")["rows"]] == [
        ("2026-12", "-$50.00"),
        ("2026-11", "$150.00"),
    ]
    assert close["outstanding"]["total"] == "$110.00"
    assert desk(f"report interest {month}")["accrued"] == "$1.10"
    assert desk("report statement --trader FOX --until 2026-11-30")["closing_balance"] == "$110.00"
    assert desk("report trial-balance --until 2026-11-30")["closing"] == "$110.00"
    # 100 - (40 - 15) - (15 + 18) = 42 today. The recovery is counted once.
    assert desk("report statement --trader FOX")["closing_balance"] == "$42.00"
    assert desk("report trial-balance")["outstanding"] == "$42.00"


def test_reservations_follow_trader(desk: Command) -> None:
    a = lodge(desk)
    b = lodge(desk, "D2", 500)
    pid = pay(desk, 172)
    cid = desk(f"payment refund-open --assessment {a} --amount 16 --reason surplus")["claim"]
    # 172 - 100 - 50 - 16 = 6 spendable across the whole trader.
    desk(f"payment refund-open --assessment {b} --amount 7 --reason duplicate", 2)
    desk(
        "payment credit-refund --trader FOX --amount 7 --reason duplicate --received-at 2026-12-30T11:00:00Z",
        2,
    )
    lodge(desk, "D3", 80)
    desk(f"payment apply --payment {pid} --declaration D3 --amount 7", 2)
    desk(f"payment apply --payment {pid} --declaration D3 --amount 6")
    desk(f"payment refund-submit --claim {cid}")
    desk(f"payment refund-decide --claim {cid} --approve")
    desk(f"payment refund-pay --claim {cid} --reference A7")
    assert desk("report credit")["total_credit"] == "$0.00"
    assert desk("report aging")["total_outstanding"] == "$2.00"
    assert desk("data invariants")["holds"]


def test_return_to_exporter(desk: Command) -> None:
    aid = lodge(desk)
    pay(desk, 100)
    desk("config set-drawback --rate 50% --window-days 90")
    claim = desk(f"drawback open --assessment {aid} --export-reference X3")["claim"]
    for step in ("submit", "approve", "pay"):
        desk(f"drawback {step} --claim {claim}")
    # 100 duty - 100 paid - 50 award + 50 returned = zero. Cash kept = 50.
    assert desk("report cash --month 2026-12")["net"] == "$50.00"
    assert desk("report statement --trader FOX")["closing_balance"] == "$0.00"
    assert desk("data invariants")["holds"]


def test_amendment_preserves_old_close(desk: Command, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-11-22T10:00:00Z")
    draft(desk, costs="--freight 200")
    desk("declaration lodge --declaration D1")
    desk("declaration assess --declaration D1")
    pay(desk, 115, "2026-11-22T10:00:00Z")
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-12-30T10:00:00Z")
    desk("declaration amend --declaration D1 --reason correction")
    desk("declaration set-costs --declaration D1 --freight 10")
    desk("declaration lodge --declaration D1")
    # Nov (1000 + 200) x 10% - 115 = 5. Dec (1000 + 10) x 10% - 115 = -14.
    prev = desk("report trial-balance --until 2026-11-30")
    assert prev["closing"] == prev["outstanding"] == "$5.00"
    # December charges only the correction, 101 - 120 = -19.
    assert [(row["month"], row["total"]) for row in desk("report revenue")["rows"]] == [
        ("2026-12", "-$19.00"),
        ("2026-11", "$120.00"),
    ]
    assert prev["credit"] == "$0.00"
    assert desk("report trial-balance")["closing"] == "-$14.00"
    statement = desk("report statement --trader FOX --since 2026-12-01")
    assert statement["opening_balance"] == prev["closing"]
    assert statement["closing_balance"] == "-$14.00"
    assert [row["amount"] for row in statement["rows"]] == ["-$19.00"]
    assert desk("report credit")["total_credit"] == "$14.00"
    assert desk("data invariants")["holds"]


def test_later_application_of_credit(desk: Command) -> None:
    lodge(desk, at="2026-11-15T12:00:00Z")
    pid = desk(
        "payment record --trader FOX --amount 62 --method cash "
        "--received-at 2026-11-27T10:00:00Z --no-allocate"
    )["payment"]["id"]
    desk(f"payment apply --payment {pid} --declaration D1 --amount 35")
    # Open duty and credit were 100 and 62, then 65 and 27. Net remains 38.
    prev = desk("report trial-balance --until 2026-11-30")
    assert prev["outstanding"] == "$100.00"
    assert prev["credit"] == "$62.00"
    now = desk("report trial-balance")
    assert now["outstanding"] == "$65.00"
    assert now["credit"] == "$27.00"
    assert prev["closing"] == now["closing"] == "$38.00"


def test_release_after_split_settlement(desk: Command, database: Path) -> None:
    lodge(desk)
    desk("declaration assess --declaration D1")
    lodge(desk, "D2")
    desk("declaration assess --declaration D2")
    desk(
        "bond add --trader FOX --kind guarantee --limit 180 --reference B2 --valid-until 2027-06-04T10:00:00Z"
    )
    for number, value in (("D1", 31), ("D1", 39), ("D2", 56)):
        desk(f"bond defer --bond B2 --declaration {number} --amount {value}")
    desk("bond settle --bond B2 --amount 46")
    # 31 + 39 - 46 = 24 for D1. D2 keeps its 56 when the paid D1 is released.
    query = """SELECT d.number,bd.amount_cents,b.used_cents FROM bond_deferrals bd
             JOIN declarations d ON d.id=bd.declaration_id JOIN bonds b ON b.id=bd.bond_id
             WHERE bd.released_at IS NULL ORDER BY d.number"""
    assert amounts(database, query) == [("D1", 2400, 8000), ("D2", 5600, 8000)]
    pay(desk, 200)
    desk("declaration release --declaration D1")
    assert amounts(database, query) == [("D2", 5600, 5600)]
    assert desk("data invariants")["holds"]


def test_repository_dates(desk: Command, database: Path) -> None:
    aid = lodge(desk)
    desk(
        "bond add --trader FOX --kind guarantee --limit 150 --reference B2 --valid-until 2027-06-04T10:00:00Z"
    )
    desk("bond defer --bond B2 --declaration D1 --amount 33")
    tid = desk("bond transit-open --bond B2 --declaration D1 --destination PORT --days 5")["transit"]
    pid = pay(desk, 106)
    claim = desk(f"payment refund-open --assessment {aid} --amount 6 --reason excess")["claim"]
    desk(f"payment refund-submit --claim {claim}")
    desk(f"payment refund-decide --claim {claim} --approve")
    clock = FixedClock(parse_instant("2026-12-30T10:00:00Z"))
    future = parse_instant("2026-12-30T22:00:00Z")
    with (
        Store(database, clock=clock, timezone=ZoneInfo("Africa/Cairo")) as store,
        store.transaction("audit") as session,
    ):
        repos = Repos.of(session)
        bid = repos.billing.require_by_reference("B2").id
        # Tomorrow's $6 return, $33 settlement, $106 reversal and transit close change zero rows.
        previous = session.connection.total_changes
        for attempt in (
            lambda: repos.refunds.transition(claim, RefundState.PAID, at=future),
            lambda: repos.billing.release_bond(bid, Money(3300), at=future),
            lambda: repos.billing.reverse_payment(pid, reason="error", at=future),
            lambda: repos.billing.close_transit(tid, future),
        ):
            with pytest.raises(DutyloomError, match=r"2026-12-31.*2026-12-30"):
                attempt()
            assert session.connection.total_changes == previous


def test_digest_separates_months(desk: Command, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-11-22T10:00:00Z")
    lodge(desk, price=640, at="2026-11-22T10:00:00Z")
    desk("declaration assess --declaration D1")
    desk("declaration hold --declaration D1 --reason inspect")
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-12-30T10:00:00Z")
    desk("declaration clear --declaration D1")
    desk("declaration amend --declaration D1 --reason charges")
    desk("declaration set-costs --declaration D1 --freight 110")
    desk("declaration lodge --declaration D1")
    desk("declaration void --declaration D1 --reason returned")
    # November held 640 x 10% = 64. December added 11, then voided all 75.
    prev = desk("report digest --month 2026-11")
    assert prev["holds"] == 1
    assert prev["holds_outstanding"] == "$64.00"
    assert prev["voids"] == prev["amendments"] == 0
    assert prev["exceptions"] is None
    today = desk("report digest --month 2026-12")
    assert today["voids"] == today["amendments"] == 1
    assert today["holds"] == 0
    assert today["void_charge"] == "$75.00"
    assert today["amendments_delta"] == "$11.00"
    assert desk("report inspections --until 2026-11-30")["open_now"] == 1


def test_typed_last_day(desk: Command, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # At 21:59:59 UTC it is still Nov 30 in Cairo. One second later it is December.
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-11-30T21:59:59Z")
    draft(desk)
    desk("declaration attach --declaration D1 --kind invoice --reference NOV")
    monkeypatch.setenv("DUTYLOOM_NOW", "2026-11-30T22:00:00Z")
    desk("declaration attach --declaration D1 --kind invoice --reference DEC")
    audit = tmp_path / "events.jsonl"
    desk(f"audit export '{audit}' --until 2026-11-30 --limit 1")
    # Apply the end before the page limit. December cannot displace November's last event.
    lines = audit.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2  # one event and its verification trailer
    assert json.loads(lines[-1])["rows"] == 1
    assert json.loads(lines[0])["event"]["at"].startswith("2026-11-30T21:59:59")
    for end in ("2026-11-30", "2026-11-30T22:00:00Z"):
        result = desk(f"report documents --since 2026-11-30 --until {end}")
        assert "NOV" in str(result)
        assert "DEC" not in str(result)
    for name, cmd in cast(click.Group, root.commands["report"]).commands.items():
        options = {o for p in cmd.params for o in p.opts}
        if {"--since", "--until"} <= options:
            arg = " --trader FOX" if name == "statement" else ""
            desk(f"report {name} --since 2026-11-30 --until 2026-11-30{arg}")


@pytest.mark.parametrize("route", ["claim", "credit"])
def test_return_stays_with_its_receipt(desk: Command, route: str) -> None:
    aid = lodge(desk, price=300)
    first = pay(desk, 70)
    if route == "claim":
        refund(desk, aid, 40)
    else:
        give_back(desk, 40)
    # 70 - 30 - 40 = 0 on BANK. A back-entered 40 belongs entirely to BACK.
    second = pay(desk, 40, "2026-12-21T12:00:00Z", reference="BACK")
    lodge(desk, "D2", 400)
    assert [row["payment"] for row in desk("report unapplied")["rows"]] == [second]
    desk(f"payment apply --payment {first} --declaration D2 --amount 40", 2)
    desk(f"payment apply --payment {second} --declaration D2 --amount 40")
    assert desk("report statement --trader FOX")["closing_balance"] == "$0.00"
    assert desk("data invariants")["holds"]


def test_same_day_cash_export(desk: Command, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fx = "fx record --currency JPY --rate 0.007 --effective-from 2026-01-02T00:00:00Z"
    desk(fx)
    draft(desk, price=10000, currency="JPY", costs="--freight 730 --insurance 200 --other-costs 70")
    # (10,000 + 730 + 200 + 70) yen x 0.007 x 10% = $7.70 on each book.
    assert desk("declaration lodge --declaration D1")["assessment"]["total"] == "$7.70"
    for hour in (10, 12):
        desk(f"payment record --trader FOX --method cash --amount 3 --received-at 2026-12-27T{hour}:00:00Z")
    for kind in ("declarations", "lines", "payments"):
        desk(f"data export-{kind} '{tmp_path / kind}.csv'")
    monkeypatch.setenv("DUTYLOOM_DB_PATH", str(tmp_path / "second.db"))
    seed(desk)
    desk(fx)
    desk(f"data import-declarations '{tmp_path / 'declarations.csv'}'")
    desk(f"data import-lines --declaration D1 '{tmp_path / 'lines.csv'}'")
    assert desk("declaration lodge --declaration D1")["assessment"]["total"] == "$7.70"
    path = tmp_path / "payments.csv"
    duplicate = tmp_path / "duplicate.csv"
    text = path.read_text(encoding="utf-8")
    duplicate.write_text(text.rstrip() + "\n" + text.splitlines()[-1] + "\n", encoding="utf-8")
    desk(f"data import-payments '{duplicate}'", 2)
    assert desk("trader duty FOX")["outstanding_total"] == "$7.70"
    assert desk(f"data import-payments '{path}' --dry-run")["would_record"] == 2
    assert desk(f"data import-payments '{path}'")["recorded"] == 2
    desk(f"data import-payments '{path}'", 2)
    # Two separate $3 receipts, once each. 7.70 - 3 - 3 = 1.70.
    assert desk("trader duty FOX")["outstanding_total"] == "$1.70"
