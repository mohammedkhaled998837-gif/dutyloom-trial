"""Exports: the same rows the reports show, written as CSV.

Exports never re-derive money. They read the stored assessment lines, so what a
client receives matches what the tool charged, including the rule that produced
each duty amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.io.csv_io import write_rows
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.reports import certificate_register, inspections
from dutyloom.spec.common import int_of, optional_text_of, text_of
from dutyloom.store.declarations_repo import DeclarationFilter

DECLARATION_COLUMNS = (
    "number",
    "state",
    "trader_code",
    "shipment_reference",
    "currency",
    "fx_rate",
    "freight",
    "insurance",
    "other_costs",
    "notes",
    "lodged_at",
    "released_at",
    "customs_value_usd",
    "duty",
    "tax",
    "fees",
    "total",
    "version",
)
LINE_COLUMNS = (
    "declaration",
    "line_no",
    "heading",
    "description",
    "quantity",
    "origin",
    "unit_price",
    "program",
    "certificate",
    "licence",
    "customs_value_usd",
    "duty",
    "tax",
    "rule",
    "rate",
    "note",
)
PAYMENT_COLUMNS = (
    "id",
    "trader_code",
    "amount",
    "method",
    "reference",
    "received_at",
    "allocated",
    "notes",
    "reversed_at",
    "reversal_reason",
)
DOCUMENT_COLUMNS = ("kind", "reference", "declaration", "trader_code", "issued_on", "filed_at", "notes")
DISPUTE_COLUMNS = (
    "id",
    "declaration",
    "trader_code",
    "state",
    "reason",
    "opened_at",
    "opened_by",
    "notes",
    "resolved_at",
    "resolution",
)


@dataclass(frozen=True)
class ExportResult:
    """Where an export went and how many rows it holds."""

    path: Path
    rows: int

    def to_dict(self) -> dict[str, object]:
        return {"path": str(self.path), "rows": self.rows}


def export_declarations(repos: Repos, path: Path, *, limit: int = 1000, force: bool = False) -> ExportResult:
    declarations = repos.declarations.all(DeclarationFilter(limit=limit))
    rows = []
    for declaration in declarations:
        trader = repos.traders.get(declaration.trader_id)
        shipment = repos.shipments.get(declaration.shipment_id)
        assessment = repos.assessments.current_for_declaration(declaration.id)
        rows.append(
            {
                "number": declaration.number,
                "state": declaration.state.value,
                "trader_code": trader.code,
                "shipment_reference": shipment.reference,
                "currency": declaration.currency,
                "freight": declaration.freight.format(),
                "insurance": declaration.insurance.format(),
                "other_costs": declaration.other_costs.format(),
                "notes": declaration.notes or "",
                "fx_rate": f"{declaration.fx_rate_micro / 1_000_000:.6f}",
                "lodged_at": declaration.lodged_at.isoformat() if declaration.lodged_at else "",
                "released_at": declaration.released_at.isoformat() if declaration.released_at else "",
                "customs_value_usd": assessment.customs_value.format() if assessment else "",
                "duty": assessment.duty.format() if assessment else "",
                "tax": assessment.tax.format() if assessment else "",
                "fees": assessment.fees.format() if assessment else "",
                "total": assessment.total.format() if assessment else "",
                "version": assessment.version if assessment else "",
            }
        )
    written = write_rows(path, force=force, columns=DECLARATION_COLUMNS, rows=rows)
    repos.session.record("declaration", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


def export_lines(repos: Repos, path: Path, *, limit: int = 5000, force: bool = False) -> ExportResult:
    rows = repos.session.query(
        """
        SELECT d.number               AS declaration,
               COALESCE(dl.line_no, 0) AS line_no,
               al.heading_code        AS heading,
               dl.unit_price_cents    AS unit_price_cents,
               pr.code                AS program,
               dl.certificate_ref     AS certificate,
               dl.licence_ref         AS licence,
               al.description         AS description,
               al.quantity_milli      AS quantity_milli,
               COALESCE(dl.origin_country, '') AS origin,
               al.customs_value_cents AS value_cents,
               al.duty_cents          AS duty_cents,
               al.tax_cents           AS tax_cents,
               al.basis               AS basis,
               al.rate_bp             AS rate_bp,
               al.note                AS note
          FROM assessment_lines al
          JOIN assessments a        ON a.id = al.assessment_id AND a.state = 'final'
          JOIN declarations d       ON d.id = a.declaration_id
          LEFT JOIN declaration_lines dl ON dl.id = al.declaration_line_id
          LEFT JOIN preference_programs pr ON pr.id = dl.preference_program_id
         ORDER BY d.number, dl.line_no
         LIMIT ?
        """,
        (limit,),
    )
    payload = [
        {
            "declaration": text_of(row, "declaration"),
            "line_no": int(row["line_no"]),
            "heading": text_of(row, "heading"),
            "description": text_of(row, "description"),
            "quantity": str(Quantity(int_of(row, "quantity_milli")).to_decimal()),
            "unit_price": Money(int_of(row, "unit_price_cents")).format(),
            "program": optional_text_of(row, "program") or "",
            "certificate": optional_text_of(row, "certificate") or "",
            "licence": optional_text_of(row, "licence") or "",
            "origin": text_of(row, "origin"),
            "customs_value_usd": f"{int(row['value_cents']) / 100:.2f}",
            "duty": f"{int(row['duty_cents']) / 100:.2f}",
            "tax": f"{int(row['tax_cents']) / 100:.2f}",
            "rule": text_of(row, "basis"),
            "rate": f"{int(row['rate_bp']) / 100:.2f}%",
            "note": optional_text_of(row, "note") or "",
        }
        for row in rows
    ]
    written = write_rows(path, force=force, columns=LINE_COLUMNS, rows=payload)
    repos.session.record("assessment_line", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


def export_payments(repos: Repos, path: Path, *, limit: int = 1000, force: bool = False) -> ExportResult:
    rows = repos.session.query(
        """
        SELECT p.id            AS id,
               t.code          AS trader_code,
               p.amount_cents  AS amount_cents,
               p.method        AS method,
               p.reference     AS reference,
               p.received_at   AS received_at, p.notes, p.reversed_at, p.reversal_reason,
               COALESCE((SELECT SUM(pa.amount_cents) FROM payment_allocations pa
                          WHERE pa.payment_id = p.id), 0) AS allocated_cents
          FROM payments p
          JOIN traders t ON t.id = p.trader_id
         ORDER BY p.received_at DESC
         LIMIT ?
        """,
        (limit,),
    )
    payload = [
        {
            "id": text_of(row, "id"),
            "trader_code": text_of(row, "trader_code"),
            "amount": str(Money(int_of(row, "amount_cents")).to_decimal()),
            "notes": optional_text_of(row, "notes") or "",
            "reversed_at": optional_text_of(row, "reversed_at") or "",
            "reversal_reason": optional_text_of(row, "reversal_reason") or "",
            "method": text_of(row, "method"),
            "reference": optional_text_of(row, "reference") or "",
            "received_at": text_of(row, "received_at"),
            "allocated": str(Money(int_of(row, "allocated_cents")).to_decimal()),
        }
        for row in rows
    ]
    written = write_rows(path, force=force, columns=PAYMENT_COLUMNS, rows=payload)
    repos.session.record("payment", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


def export_documents(repos: Repos, path: Path, *, limit: int = 5000, force: bool = False) -> ExportResult:
    """Every document filed against a declaration, as the register shows it.

    The audit pack asks for the papers behind the entries, and the answer is this list: the
    kind, the reference as written on the face of the document, the declaration and trader it
    was filed with, the day it was issued and the instant it was filed.
    """
    rows = repos.session.query(
        """
        SELECT doc.kind        AS kind,
               doc.reference   AS reference,
               d.number        AS declaration,
               t.code          AS trader_code,
               doc.issued_on   AS issued_on,
               doc.created_at  AS filed_at, doc.notes
          FROM declaration_documents doc
          JOIN declarations d ON d.id = doc.declaration_id
          JOIN traders t ON t.id = d.trader_id
         ORDER BY doc.created_at ASC, doc.id ASC
         LIMIT ?
        """,
        (limit,),
    )
    payload = [
        {
            "kind": text_of(row, "kind"),
            "reference": text_of(row, "reference"),
            "declaration": text_of(row, "declaration"),
            "trader_code": text_of(row, "trader_code"),
            "issued_on": optional_text_of(row, "issued_on") or "",
            "filed_at": text_of(row, "filed_at"),
            "notes": optional_text_of(row, "notes") or "",
        }
        for row in rows
    ]
    written = write_rows(path, force=force, columns=DOCUMENT_COLUMNS, rows=payload)
    repos.session.record("declaration_document", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


def export_disputes(repos: Repos, path: Path, *, limit: int = 5000, force: bool = False) -> ExportResult:
    """Every dispute with the argument behind it, as one row per dispute.

    A dispute is settled by an argument, and an audit pack has to carry it: the reason it
    opened with, how many notes were added while it was open, and the words that closed it.
    The note count is what tells a reader whether the file has anything to check.
    """
    rows = repos.session.query(
        """
        SELECT d.id            AS id,
               dc.number       AS declaration,
               t.code          AS trader_code,
               d.state         AS state,
               d.reason        AS reason,
               d.opened_at     AS opened_at,
               d.opened_by     AS opened_by,
               (SELECT COUNT(*) FROM dispute_notes n WHERE n.dispute_id = d.id) AS notes,
               d.resolved_at   AS resolved_at,
               d.resolution    AS resolution
          FROM disputes d
          JOIN assessments a ON a.id = d.assessment_id
          JOIN declarations dc ON dc.id = a.declaration_id
          JOIN traders t ON t.id = d.trader_id
         ORDER BY d.opened_at ASC, d.id ASC
         LIMIT ?
        """,
        (limit,),
    )
    payload = [
        {
            "id": text_of(row, "id"),
            "declaration": text_of(row, "declaration"),
            "trader_code": text_of(row, "trader_code"),
            "state": text_of(row, "state"),
            "reason": text_of(row, "reason"),
            "opened_at": text_of(row, "opened_at"),
            "opened_by": text_of(row, "opened_by"),
            "notes": int_of(row, "notes"),
            "resolved_at": optional_text_of(row, "resolved_at") or "",
            "resolution": optional_text_of(row, "resolution") or "",
        }
        for row in rows
    ]
    written = write_rows(path, force=force, columns=DISPUTE_COLUMNS, rows=payload)
    repos.session.record("dispute", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


CERTIFICATE_COLUMNS = (
    "certificate",
    "trader_code",
    "programs",
    "mixed_programs",
    "headings",
    "declarations",
    "lines",
    "duty",
    "customs_value",
    "first_used",
    "last_used",
)
INSPECTION_COLUMNS = (
    "declaration",
    "trader_code",
    "reason",
    "held_at",
    "released_at",
    "days",
    "open",
)


def export_certificates(
    repos: Repos,
    path: Path,
    *,
    since: datetime | None = None,
    limit: int = 5000,
    force: bool = False,
) -> ExportResult:
    """The preference certificates claimed on, one row per certificate.

    The register an authority asks for when it questions a preference claim: which certificate,
    for which programs, on which headings, and how much duty the claims carried.
    """
    register = certificate_register.build(repos, since=since, limit=limit)
    rows = [
        {
            "certificate": row.reference,
            "trader_code": row.trader,
            "programs": ";".join(sorted(row.programs)),
            "mixed_programs": "yes" if row.mixed_programs else "no",
            "headings": ";".join(sorted(row.headings)),
            "declarations": ";".join(sorted(row.declarations)),
            "lines": row.lines,
            "duty": row.duty_cents / 100,
            "customs_value": row.value_cents / 100,
            "first_used": row.first_used.isoformat() if row.first_used else "",
            "last_used": row.last_used.isoformat() if row.last_used else "",
        }
        for row in register.certificates
    ]
    written = write_rows(path, force=force, columns=CERTIFICATE_COLUMNS, rows=rows)
    repos.session.record("certificate", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)


def export_inspections(
    repos: Repos,
    path: Path,
    *,
    since: datetime | None = None,
    limit: int = 5000,
    force: bool = False,
) -> ExportResult:
    """Every hold for inspection, one row per episode, with how long it lasted.

    A stopped consignment is the trader's question and the authority's record, so the pack
    carries the episode rather than the declaration's current state.
    """
    report = inspections.build(repos, since=since, limit=limit)
    now = repos.session.clock.now()
    rows = [
        {
            "declaration": row["declaration"],
            "trader_code": row["trader"],
            "reason": row["reason"],
            "held_at": row["held_at"],
            "released_at": row["released_at"] or "",
            "days": row["days"],
            "open": "yes" if row["open"] else "no",
        }
        for row in (episode.to_dict(now=now) for episode in report.episodes)
    ]
    written = write_rows(path, force=force, columns=INSPECTION_COLUMNS, rows=rows)
    repos.session.record("declaration", "export", "export", {"path": str(path), "rows": written})
    return ExportResult(path=path, rows=written)
