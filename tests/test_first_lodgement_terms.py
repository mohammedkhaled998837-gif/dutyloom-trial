"""Check corrections against the original invoice and the schedule at first lodgement."""

from __future__ import annotations

import shlex
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from dutyloom.store import migrations
from tests.conftest import CliResult

Run = Callable[[str], dict[str, Any]]


@pytest.fixture
def desk(cli: Callable[..., CliResult], monkeypatch: pytest.MonkeyPatch) -> Run:
    monkeypatch.setenv("DUTYLOOM_NOW", "2027-03-10T09:00:00Z")
    monkeypatch.setenv("DUTYLOOM_TZ", "Africa/Cairo")

    def run(command: str) -> dict[str, Any]:
        result = cli(*shlex.split(command))
        assert result.code == 0, (command, result.text)
        return result.payload

    run("trader add --code ACME --name Acme")
    run("shipment add --reference S1 --trader ACME --mode sea --port ALEX --arrival 2027-03-01T09:00:00Z")
    run("tariff add --code 8471.30 --description PC --unit pcs --basis ad_valorem --ad-valorem 10%")
    return run


def _later(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUTYLOOM_NOW", "2027-04-02T09:00:00Z")


def _draft(
    run: Run,
    *,
    number: str = "D1",
    currency: str = "USD",
    count: int = 10,
    price: int = 1000,
    more: str = "",
) -> str:
    run(f"declaration create --number {number} --shipment S1 --currency {currency}")
    added = run(
        f"declaration add-line --declaration {number} --heading 8471.30 --description PC "
        f"--quantity {count} --unit-price {price} --origin DE {more}"
    )
    return str(added["rows"][0]["id"])


def _edit(run: Run, line: str, change: str = "--description Other") -> None:
    run("declaration amend --declaration D1 --reason correction")
    run(f"declaration edit-line --declaration D1 --line {line} {change}")


def _charge(run: Run, expected: str) -> dict[str, Any]:
    quote = run("declaration quote --declaration D1")
    preview = run("declaration lodge --declaration D1 --dry-run")["charge"]
    actual = run("declaration lodge --declaration D1")
    assert actual["totals"] == preview["totals"] == quote["totals"]
    assert actual["totals"]["total"] == expected
    return actual


def test_only_the_description_changes_twice(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    # 10 x 1,000 x 10% = 1,000. Tax and fee were both zero.
    line = _draft(desk)
    _charge(desk, "$1,000.00")
    _later(monkeypatch)
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    _edit(desk, line)
    _charge(desk, "$1,000.00")
    desk("config set-tax-rate 14%")
    _edit(desk, line, "--description Computers")
    assert _charge(desk, "$1,000.00")["totals"]["tax"] == "$0.00"


def test_fx_change_only(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    # 10 x 1,000 x 1.30 x 10% = 1,300 on both versions.
    desk("fx record --currency EUR --rate 1.30 --effective-from 2027-03-01T00:00:00Z")
    line = _draft(desk, currency="EUR")
    _charge(desk, "$1,300.00")
    _later(monkeypatch)
    desk("fx record --currency EUR --rate 1.00 --effective-from 2027-04-01T00:00:00Z")
    _edit(desk, line)
    assert _charge(desk, "$1,300.00")["declaration"]["fx_rate"] == "1.300000"


def test_corrected_count_and_price(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk("fx record --currency EUR --rate 1.10 --effective-from 2027-03-01T00:00:00Z")
    line = _draft(desk, currency="EUR")
    _charge(desk, "$1,100.00")
    _later(monkeypatch)
    desk("fx record --currency EUR --rate 1.30 --effective-from 2027-04-01T00:00:00Z")
    desk("tariff set-duty 8471.30 --basis ad_valorem --ad-valorem 20%")
    _edit(desk, line, "--quantity 9")
    _charge(desk, "$990.00")  # 9 x 1,000 x 1.10 x 10%.
    _edit(desk, line, "--unit-price 100")
    _charge(desk, "$99.00")  # 9 x 100 x 1.10 x 10%.


def test_four_changes_together(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk("fx record --currency EUR --rate 1.10 --effective-from 2027-03-01T00:00:00Z")
    desk("config set-fee 0.37")
    line = _draft(desk, currency="EUR")
    first = _charge(desk, "$1,100.37")  # 11,000 x 10% + 0.37.
    _later(monkeypatch)
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    desk("config set-tax-rate 14%")
    desk("config set-fee 50")
    desk("fx record --currency EUR --rate 1.30 --effective-from 2027-04-01T00:00:00Z")
    _edit(desk, line)
    # 1,100.37 - 1,100.37 = 0.00 across all components.
    assert _charge(desk, "$1,100.37")["totals"] == first["totals"]
    _draft(desk, number="D2", currency="EUR")
    # A new filing uses 13,000 x 20% + 15,600 x 14% + 50 = 4,834.
    assert desk("declaration lodge --declaration D2")["totals"]["total"] == "$4,834.00"


def test_march_quota_after_expiry(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    quota = desk("quota open --heading 8471.30 --limit 100 --rate 2% --from 2027-03-01 --to 2027-03-31")
    line = _draft(desk, count=30, price=100)
    _charge(desk, "$60.00")  # 30 x 100 x 2%.
    _later(monkeypatch)
    desk("quota open --heading 8471.30 --limit 100 --rate 0% --from 2027-04-01 --to 2027-04-30")
    _edit(desk, line, "--quantity 40")
    key = quota["quota"]
    assert desk("declaration preview --declaration D1")["totals"]["total"] == "$80.00"
    assert desk(f"quota show --quota {key}")["used_quantity"] == "30"
    _charge(desk, "$80.00")  # 30 x 2 + 10 x 2. The April quota stays untouched.
    used = desk(f"quota usage --quota {key}")
    assert (used["used_quantity"], used["limit_quantity"]) == ("40", "100")


def test_demand_does_not_steal_or_expand_an_existing_draw(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    key = desk("quota open --heading 8471.30 --limit 100 --rate 2% --from 2027-03-01 --to 2027-03-31")[
        "quota"
    ]
    _draft(desk, number="D2", count=60, price=100)
    desk("declaration lodge --declaration D2")
    line = _draft(desk, count=60, price=100)
    _charge(desk, "$280.00")  # 40 x 2 + 20 x 10.
    desk("declaration void --declaration D2 --reason duplicate")
    desk(f"quota close {key}")
    _later(monkeypatch)
    _edit(desk, line)
    _charge(desk, "$280.00")  # The freed 60 do not reprice the old 20.
    _edit(desk, line, "--quantity 130")
    _charge(desk, "$500.00")  # 40 retained + 60 extra at 2, remaining 30 at 10.
    quota = desk(f"quota show --quota {key}")
    assert (quota["used_quantity"], quota["state"]) == ("100", "closed")


def test_reclassification_and_imported_line_use_the_old_schedule(
    desk: Run, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tariff = tmp_path / "tariff.csv"
    tariff.write_text(
        "code,description,unit,basis,ad_valorem_rate,min_duty,max_duty\n"
        "9403.60,Desk,pcs,ad_valorem,20%,50,1000\n",
        encoding="utf-8",
    )
    desk(f'data import-tariff "{tariff.as_posix()}"')
    line = _draft(desk, price=100)
    _charge(desk, "$100.00")
    _later(monkeypatch)
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    desk("tariff set-duty 9403.60 --ad-valorem 10% --min-duty 100 --max-duty 300")
    _edit(desk, line, "--heading 9403.60")
    _charge(desk, "$200.00")  # 10 x 100 x the second heading's original 20%.
    _edit(desk, line, "--unit-price 1000")
    lines = tmp_path / "lines.csv"
    lines.write_text(
        "heading,description,quantity,unit_price,origin\n9403.60,Desk,1,100,DE\n", encoding="utf-8"
    )
    desk(f'data import-lines --declaration D1 "{lines.as_posix()}"')
    # 2,000 capped at 1,000 plus 20 raised to 50.
    assert [row["duty"] for row in _charge(desk, "$1,050.00")["rows"]] == ["$1,000.00", "$50.00"]


def test_same_instant_and_manual_fx(desk: Run) -> None:
    desk("fx record --currency EUR --rate 1.10 --effective-from 2027-03-01T00:00:00Z")
    line = _draft(desk, currency="EUR")
    _charge(desk, "$1,100.00")
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    _edit(desk, line)
    desk("declaration set-costs --declaration D1 --fx-rate 1.30")
    second = _charge(desk, "$1,300.00")  # 10,000 x explicit 1.30 x original 10%.
    reason = second["assessment"]["reason"]
    assert "set-costs" in reason
    assert "1.300000" in reason
    _edit(desk, line, "--description Updated")
    assert _charge(desk, "$1,300.00")["assessment"]["reason"] is None
    assert desk("declaration history D1")["versions"][1]["reason"] == reason


def test_expired_and_inactive_preference(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk(
        "program add --code P1 --name Preferred --agreement A1 --origins DE --reduced-rate 2% "
        "--valid-from 2027-03-01 --valid-to 2027-03-31"
    )
    line = _draft(desk, more="--program P1 --certificate C1")
    _charge(desk, "$200.00")  # 10 x 1,000 x 2%.
    _later(monkeypatch)
    desk("program deactivate P1")
    _edit(desk, line, "--quantity 9")
    _charge(desk, "$180.00")  # 9 x 1,000 x 2% despite expiry and deactivation.


def test_backdated_first_lodgement_and_unset(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk("config set-tax-rate 14%")
    desk("config set-fee 0.37")
    _later(monkeypatch)
    desk("config unset --all")
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    line = _draft(desk)
    stamp = "--lodged-at 2027-03-11T12:00:00Z"
    # 1,000 + 11,000 x 14% + 0.37 = 2,540.37.
    assert desk(f"declaration lodge --declaration D1 {stamp}")["totals"]["total"] == "$2,540.37"
    _edit(desk, line, "--quantity 9")
    _charge(desk, "$2,286.37")  # 900 + 9,900 x 14% + 0.37.


@pytest.mark.parametrize("resolution", ["replace", "pay"])
def test_plan_needed_until_resolved(desk: Run, monkeypatch: pytest.MonkeyPatch, resolution: str) -> None:
    def needed() -> list[tuple[str, str]]:
        return [
            (r["reference"], r["amount"])
            for r in desk("report actions")["rows"]
            if r["kind"] == "plan_needed"
        ]

    line = _draft(desk, count=9)
    first = _charge(desk, "$900.00")
    plan = desk(
        f"payment plan-open --assessment {first['assessment']['id']} --instalments 3 "
        "--first-due 2027-03-11 --interval-days 30"
    )["plan"]
    _later(monkeypatch)
    assert needed() == []
    payment = desk(
        "payment record --trader ACME --amount 300 --method transfer --no-allocate "
        "--received-at 2027-04-02T08:00:00Z --reference PL-1"
    )["payment"]["id"]
    desk(f"payment plan-pay --plan {plan} --next --payment {payment} --amount 300")
    _edit(desk, line, "--quantity 6")
    _charge(desk, "$600.00")
    monkeypatch.setenv("DUTYLOOM_NOW", "2027-05-20T09:00:00Z")
    assert needed() == [("D1", "$300.00")]  # 6 x 1,000 x 10% less 300.
    _edit(desk, line, "--description Updated")
    latest = _charge(desk, "$600.00")
    assert needed() == [("D1", "$300.00")]
    if resolution == "replace":
        desk(
            f"payment plan-open --assessment {latest['assessment']['id']} --instalments 3 "
            "--first-due 2027-05-21 --interval-days 30"
        )
    else:
        desk(
            "payment record --trader ACME --amount 300 --method transfer "
            "--received-at 2027-05-20T08:00:00Z --reference PL-2"
        )
    assert needed() == []


def test_upgrade_preserves_known_amounts_and_marks_missing_history(
    cli: Callable[..., CliResult], database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUTYLOOM_NOW", "2027-03-10T09:00:00Z")

    def run(command: str) -> dict[str, Any]:
        result = cli(*shlex.split(command))
        assert result.code == 0, result.text
        return result.payload

    with monkeypatch.context() as before:
        before.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS[:26])
        run("trader add --code ACME --name Acme")
        run("shipment add --reference S1 --trader ACME --mode sea --port ALEX --arrival 2027-03-01T09:00:00Z")
        run("tariff add --code 8471.30 --description PC --unit pcs --basis ad_valorem --ad-valorem 20%")
        line = _draft(run)
        # The last schedule says 20%, but the old bill records 10,000 x 10% = 1,000.
        with closing(sqlite3.connect(database)) as db:
            db.executescript("""
                UPDATE declarations SET state = 'lodged', lodged_at = created_at;
                INSERT INTO assessments
                    SELECT 'old', id, 1, 'final', 1000000, 100000, 0, 0, 100000, NULL, created_at
                    FROM declarations;
                INSERT INTO assessment_lines
                    SELECT 'item', 'old', id, '8471.30', description, quantity_milli,
                           1000000, 100000, 0, 'ad_valorem', 1000, 0, NULL, NULL, NULL
                    FROM declaration_lines;
                INSERT INTO settings VALUES ('assessment.fee_per_line_cents', '37', '2027-03-10T09:00:00Z');
            """)
    _later(monkeypatch)
    run("tariff set-duty 8471.30 --ad-valorem 10%")
    run("config set-fee 50")
    _edit(run, line)
    result = _charge(run, "$1,000.00")
    assert "before migration are unknown" in str(result["notices"])
    _edit(run, line, "--description Again")
    _charge(run, "$1,000.00")
    _edit(run, line, "--quantity 9")
    # The only available terms at upgrade were 20% and 0.37. 9,000 x 20% + 0.37.
    _charge(run, "$1,800.37")


def test_two_lines_share_the_room_left_after_existing_draws(desk: Run) -> None:
    key = desk("quota open --heading 8471.30 --limit 100 --rate 2% --from 2027-03-01 --to 2027-03-31")[
        "quota"
    ]
    first = _draft(desk, count=30, price=100)
    desk(
        "declaration add-line --declaration D1 --heading 8471.30 --description Second "
        "--quantity 60 --unit-price 100 --origin DE"
    )
    _charge(desk, "$180.00")  # (30 + 60) x 100 x 2%.
    _edit(desk, first, "--quantity 60")
    # The first keeps 30, draws 10 more and owes 40 x 2 + 20 x 10.
    # The second keeps all 60 at 2 each. Total 280 + 120 = 400.
    rows = _charge(desk, "$400.00")["rows"]
    assert [row["duty"] for row in rows] == ["$280.00", "$120.00"]
    assert desk(f"quota show --quota {key}")["used_quantity"] == "100"


def test_heading_first_added_after_lodgement_is_not_backfilled(
    desk: Run, cli: Callable[..., CliResult], monkeypatch: pytest.MonkeyPatch
) -> None:
    line = _draft(desk)
    _charge(desk, "$1,000.00")  # 10,000 x 10%.
    _later(monkeypatch)
    desk("tariff add --code 9403.60 --description Desk --unit pcs --basis ad_valorem --ad-valorem 20%")
    _edit(desk, line, "--heading 9403.60")
    for command in ("quote", "lodge"):
        assert cli("declaration", command, "--declaration", "D1").code == 2
    versions = desk("declaration history D1")["versions"]
    assert [row["total"] for row in versions] == ["$1,000.00"]


def test_draft_override_and_change_of_basis(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk("fx record --currency EUR --rate 1.10 --effective-from 2027-03-01T00:00:00Z")
    line = _draft(desk, currency="EUR")
    desk("declaration set-costs --declaration D1 --fx-rate 1.30")
    first = _charge(desk, "$1,300.00")  # Manual 1.30 x 10,000 x 10%.
    assert "1.300000" in first["assessment"]["reason"]
    _later(monkeypatch)
    desk("tariff set-duty 8471.30 --basis specific --specific 50")
    _edit(desk, line, "--quantity 9")
    _charge(desk, "$1,170.00")  # 9 x 1,000 x 1.30 x 10%.
    _draft(desk, number="D2")
    assert desk("declaration lodge --declaration D2")["totals"]["total"] == "$500.00"  # 10 x 50.


def test_quota_and_preference_use_the_original_local_day(desk: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    desk(
        "program add --code P1 --name Preferred --agreement A1 --origins DE --reduced-rate 2% "
        "--valid-from 2027-03-11 --valid-to 2027-03-11"
    )
    desk("quota open --heading 8471.30 --limit 10 --rate 0% --from 2027-03-11 --to 2027-03-11")
    monkeypatch.setenv("DUTYLOOM_NOW", "2027-03-10T23:30:00Z")  # 11 March in Cairo.
    line = _draft(desk, count=30, price=100, more="--program P1 --certificate C1")
    first = _charge(desk, "$40.00")  # 10 free, 20 x 100 x 2%.
    _later(monkeypatch)
    desk("program deactivate P1")
    desk("tariff set-duty 8471.30 --ad-valorem 20%")
    desk("config set-tax-rate 14%")
    desk("config set-fee 50")
    _edit(desk, line)
    assert _charge(desk, "$40.00")["totals"] == first["totals"]
