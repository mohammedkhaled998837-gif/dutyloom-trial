"""A health check that answers the question an operator actually asks.

Not "is the process up" but "can this database be trusted today": is the schema
at the expected version, does SQLite's integrity check pass, are foreign keys
intact, when was the last backup taken, and how much work is still open. Every
finding carries a severity, so a monitoring loop can alert on `error` and ignore
`warning`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from dutyloom.ledger import invariants
from dutyloom.store.db import Session, Store
from dutyloom.store.migrations import applied_versions, latest_version

BOND_WARNING_DAYS = 7


@dataclass(frozen=True)
class HealthFinding:
    """One check and what it found."""

    check: str
    severity: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return {"check": self.check, "severity": self.severity, "detail": self.detail}


@dataclass
class HealthReport:
    """The result of every check, plus the rollup an alert rule reads."""

    findings: list[HealthFinding] = field(default_factory=list)
    schema_version: int = 0
    open_declarations: int | None = None
    expiring_bonds: int | None = None

    @property
    def healthy(self) -> bool:
        return not any(finding.severity == "error" for finding in self.findings)

    @property
    def errors(self) -> list[HealthFinding]:
        return [finding for finding in self.findings if finding.severity == "error"]

    @property
    def warnings(self) -> list[HealthFinding]:
        return [finding for finding in self.findings if finding.severity == "warning"]

    def add(self, check_name: str, severity: str, detail: str) -> None:
        self.findings.append(HealthFinding(check=check_name, severity=severity, detail=detail))

    def to_dict(self) -> dict[str, object]:
        return {
            "healthy": self.healthy,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "rows": [finding.to_dict() for finding in self.findings],
        }


def check(store: Store, *, now: datetime | None = None) -> HealthReport:
    """Run every check and return the report; a bad finding never raises."""
    report = HealthReport()
    moment = now or store.clock.now()
    session = store.session("health")

    applied = applied_versions(store)
    expected = latest_version()
    if not applied:
        report.add("schema", "error", "the schema has never been migrated")
        report.add("tables", "error", "the data checks cannot run without the schema")
        return report
    report.schema_version = max(applied)
    if report.schema_version != expected:
        report.add(
            "schema",
            "warning",
            f"schema is at version {report.schema_version} of {expected}; a migration is pending",
        )
    else:
        report.add("schema", "ok", f"schema is at version {expected}")

    problems = store.integrity_check()
    if problems:
        report.add("integrity", "error", "; ".join(problems[:3]))
    else:
        report.add("integrity", "ok", "SQLite integrity check passed")

    _check_ledger(session, report)

    broken = session.query("PRAGMA foreign_key_check")
    if broken:
        report.add("foreign_keys", "error", f"{len(broken)} broken foreign key reference(s)")
    else:
        report.add("foreign_keys", "ok", "no broken foreign key references")

    backups = session.count("SELECT COUNT(*) FROM audit_events WHERE action = 'backup'")
    if backups == 0:
        report.add("backup", "warning", "no backup has ever been recorded")
    else:
        latest = session.query_one(
            "SELECT at FROM audit_events WHERE action = 'backup' ORDER BY at DESC LIMIT 1"
        )
        last_at = str(latest["at"]) if latest is not None else ""
        report.add("backup", "ok", f"last backup recorded at {last_at}")

    report.open_declarations = session.count(
        "SELECT COUNT(*) FROM declarations WHERE state IN ('lodged', 'assessed', 'paid')"
    )
    report.add("workload", "ok", f"{report.open_declarations} declaration(s) still open")

    _check_write_offs(session, report)

    report.expiring_bonds = session.count(
        "SELECT COUNT(*) FROM bonds WHERE state = 'active' AND valid_until <= ?",
        (_format(moment + timedelta(days=BOND_WARNING_DAYS)),),
    )
    if report.expiring_bonds:
        report.add("bonds", "warning", f"{report.expiring_bonds} bond(s) expire within a week")
    else:
        report.add("bonds", "ok", "no bond expires within a week")
    return report


def _format(instant: datetime) -> str:
    return instant.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _check_write_offs(session: Session, report: HealthReport) -> None:
    """How much of the ledger has been given up on, and how much of that came back."""
    abandoned = session.count("SELECT COUNT(*) FROM write_offs")
    if not abandoned:
        report.add("write_offs", "ok", "nothing has been written off")
        return
    unrecovered = session.count("SELECT COALESCE(SUM(amount_cents - recovered_cents), 0) FROM write_offs")
    report.add(
        "write_offs",
        "ok",
        f"{abandoned} balance(s) written off, {unrecovered} cent(s) still abandoned",
    )


def _check_ledger(session: Session, report: HealthReport) -> None:
    """Fold the accounting identities into the one health answer.

    Kept out of :func:`check` so the sequence of checks stays readable: this is one
    more line in the report, not another branch in the story.
    """
    ledger = invariants.check(session)
    if ledger.holds:
        report.add("ledger", "ok", f"{len(ledger.checks)} accounting identities hold")
        return
    first = ledger.violations[0]
    report.add(
        "ledger",
        "error",
        f"{len(ledger.violations)} accounting violation(s); first: {first.check} on {first.entity}",
    )
