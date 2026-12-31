"""The schema history from the seventh migration on.

Split from :mod:`dutyloom.store.schema` by era, not by subject: the first six blocks
build the ledger, and every block after them answers a question the ledger raised
later. The order inside this file is the order of the history.
"""

from __future__ import annotations

from dutyloom.store.schema_types import Migration

MIGRATION_0007 = Migration(
    version=7,
    name="a payment plan can be cancelled",
    statements=(
        "ALTER TABLE payment_plans ADD COLUMN cancelled_at TEXT",
        "ALTER TABLE payment_plans ADD COLUMN cancel_reason TEXT",
    ),
)

MIGRATION_0008 = Migration(
    version=8,
    name="refund claims for overpaid duty",
    statements=(
        """
        CREATE TABLE refund_claims (
            id            TEXT PRIMARY KEY,
            assessment_id TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            trader_id     TEXT NOT NULL REFERENCES traders (id),
            amount_cents  INTEGER NOT NULL,
            reason        TEXT NOT NULL,
            state         TEXT NOT NULL,
            reference     TEXT,
            opened_at     TEXT NOT NULL,
            submitted_at  TEXT,
            decided_at    TEXT,
            paid_at       TEXT,
            decision_note TEXT,
            CHECK (amount_cents > 0)
        )
        """,
        "CREATE INDEX refund_claims_assessment_idx ON refund_claims (assessment_id)",
        "CREATE INDEX refund_claims_state_idx ON refund_claims (state, opened_at)",
    ),
)

MIGRATION_0009 = Migration(
    version=9,
    name="deferrals, so bond room can be given back",
    statements=(
        """
        CREATE TABLE bond_deferrals (
            id             TEXT PRIMARY KEY,
            bond_id        TEXT NOT NULL REFERENCES bonds (id) ON DELETE CASCADE,
            declaration_id TEXT NOT NULL REFERENCES declarations (id) ON DELETE CASCADE,
            amount_cents   INTEGER NOT NULL,
            created_at     TEXT NOT NULL,
            released_at    TEXT,
            CHECK (amount_cents > 0)
        )
        """,
        "CREATE INDEX bond_deferrals_declaration_idx ON bond_deferrals (declaration_id, released_at)",
        "CREATE INDEX bond_deferrals_bond_idx ON bond_deferrals (bond_id, released_at)",
    ),
)

MIGRATION_0010 = Migration(
    version=10,
    name="writing off a balance nobody will pay",
    statements=(
        """
        CREATE TABLE write_offs (
            id            TEXT PRIMARY KEY,
            assessment_id TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            trader_id     TEXT NOT NULL REFERENCES traders (id),
            amount_cents  INTEGER NOT NULL,
            reason        TEXT NOT NULL,
            written_at    TEXT NOT NULL,
            actor         TEXT NOT NULL,
            CHECK (amount_cents > 0)
        )
        """,
        "CREATE INDEX write_offs_assessment_idx ON write_offs (assessment_id)",
        "CREATE INDEX write_offs_written_idx ON write_offs (written_at)",
    ),
)

MIGRATION_0011 = Migration(
    version=11,
    name="money that arrives after a debt was abandoned",
    statements=(
        """
        ALTER TABLE write_offs ADD COLUMN recovered_cents INTEGER NOT NULL DEFAULT 0
        """,
    ),
)

MIGRATION_0012 = Migration(
    version=12,
    name="undoing a write-off that should not have happened",
    statements=(
        """
        ALTER TABLE write_offs ADD COLUMN restored_at TEXT
        """,
        """
        ALTER TABLE write_offs ADD COLUMN restore_reason TEXT
        """,
    ),
)


MIGRATION_0013 = Migration(
    version=13,
    name="a second pair of eyes on a large write-off",
    statements=(
        """
        ALTER TABLE write_offs ADD COLUMN approved_by TEXT
        """,
    ),
)


MIGRATION_0014 = Migration(
    version=14,
    name="giving back money the broker was holding",
    statements=(
        """
        CREATE TABLE credit_refunds (
            id           TEXT PRIMARY KEY,
            trader_id    TEXT NOT NULL REFERENCES traders (id),
            amount_cents INTEGER NOT NULL,
            reason       TEXT NOT NULL,
            reference    TEXT,
            paid_at      TEXT NOT NULL,
            actor        TEXT NOT NULL,
            CHECK (amount_cents > 0),
            CHECK (length(trim(actor)) > 0)
        )
        """,
        "CREATE INDEX credit_refunds_trader_idx ON credit_refunds (trader_id, paid_at)",
    ),
)


MIGRATION_0015 = Migration(
    version=15,
    name="a charge the client is arguing about",
    statements=(
        """
        CREATE TABLE disputes (
            id            TEXT PRIMARY KEY,
            assessment_id TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            trader_id     TEXT NOT NULL REFERENCES traders (id),
            reason        TEXT NOT NULL,
            state         TEXT NOT NULL,
            opened_at     TEXT NOT NULL,
            opened_by     TEXT NOT NULL,
            resolved_at   TEXT,
            resolution    TEXT,
            CHECK (length(trim(opened_by)) > 0)
        )
        """,
        "CREATE INDEX disputes_assessment_idx ON disputes (assessment_id, state)",
        "CREATE INDEX disputes_state_idx ON disputes (state, opened_at)",
    ),
)


MIGRATION_0016 = Migration(
    version=16,
    name="interest waivers",
    statements=(
        """
        CREATE TABLE interest_waivers (
            id             TEXT PRIMARY KEY,
            declaration_id TEXT NOT NULL REFERENCES declarations (id) ON DELETE CASCADE,
            assessment_id  TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            reason         TEXT NOT NULL,
            waived_at      TEXT NOT NULL,
            waived_by      TEXT NOT NULL,
            revoked_at     TEXT,
            revoke_reason  TEXT,
            CHECK (length(trim(reason)) > 0),
            CHECK (length(trim(waived_by)) > 0)
        )
        """,
        "CREATE INDEX interest_waivers_assessment_idx ON interest_waivers (assessment_id, revoked_at)",
        "CREATE INDEX interest_waivers_declaration_idx ON interest_waivers (declaration_id)",
    ),
)


MIGRATION_0017 = Migration(
    version=17,
    name="waiver expiry",
    statements=(
        "ALTER TABLE interest_waivers ADD COLUMN expires_on TEXT",
        "CREATE INDEX interest_waivers_expiry_idx ON interest_waivers (expires_on)",
    ),
)


MIGRATION_0018 = Migration(
    version=18,
    name="licence revocation",
    statements=(
        "ALTER TABLE licences ADD COLUMN revoked_at TEXT",
        "ALTER TABLE licences ADD COLUMN revoke_reason TEXT",
    ),
)


MIGRATION_0019 = Migration(
    version=19,
    name="a bond renewed onto a successor",
    statements=(
        "ALTER TABLE bonds ADD COLUMN renews_id TEXT",
        "ALTER TABLE bonds ADD COLUMN renewed_by_id TEXT",
    ),
)


MIGRATION_0020 = Migration(
    version=20,
    name="a shipment that will not arrive",
    statements=(
        "ALTER TABLE shipments ADD COLUMN cancelled_at TEXT",
        "ALTER TABLE shipments ADD COLUMN cancel_reason TEXT",
    ),
)


MIGRATION_0021 = Migration(
    version=21,
    name="a ceiling on the duty a trader may owe",
    statements=("ALTER TABLE traders ADD COLUMN credit_limit_cents INTEGER",),
)


MIGRATION_0022 = Migration(
    version=22,
    name="a licence renewed from an earlier one",
    statements=("ALTER TABLE licences ADD COLUMN renews_id TEXT",),
)


MIGRATION_0023 = Migration(
    version=23,
    name="the licence an assessed line was lodged under",
    statements=("ALTER TABLE assessment_lines ADD COLUMN licence_ref TEXT",),
)


MIGRATION_0024 = Migration(
    version=24,
    name="the documents a declaration is lodged with",
    statements=(
        """
        CREATE TABLE declaration_documents (
            id             TEXT PRIMARY KEY,
            declaration_id TEXT NOT NULL REFERENCES declarations (id) ON DELETE CASCADE,
            kind           TEXT NOT NULL,
            reference      TEXT NOT NULL,
            issued_on      TEXT,
            notes          TEXT,
            created_at     TEXT NOT NULL
        )
        """,
        "CREATE INDEX declaration_documents_declaration_idx ON declaration_documents (declaration_id)",
    ),
)


MIGRATION_0025 = Migration(
    version=25,
    name="what was said while a dispute was open",
    statements=(
        """
        CREATE TABLE dispute_notes (
            id         TEXT PRIMARY KEY,
            dispute_id TEXT NOT NULL REFERENCES disputes (id) ON DELETE CASCADE,
            body       TEXT NOT NULL,
            actor      TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX dispute_notes_dispute_idx ON dispute_notes (dispute_id, created_at)",
    ),
)


MIGRATION_0026 = Migration(
    version=26,
    name="one document reference per kind on a declaration",
    statements=(
        "CREATE UNIQUE INDEX declaration_documents_unique_ref "
        "ON declaration_documents (declaration_id, kind, reference)",
    ),
)


def _history(table: str, columns: str, when: str = "") -> tuple[str, ...]:
    """Keep the initial schedule and each change, including changes made by imports."""
    fields = ", ".join(f"'{name}', NEW.{name}" for name in columns.split())
    insert = f"""
        INSERT INTO pricing_terms (kind, subject, effective_from, terms)
        VALUES ('{table}', NEW.id, NEW.updated_at, json_object({fields}));
    """
    return (
        f"""INSERT INTO pricing_terms (kind, subject, effective_from, terms)
            SELECT '{table}', NEW.id, NULL, json_object({fields}) FROM {table} AS NEW""",
        f"CREATE TRIGGER {table}_initial AFTER INSERT ON {table} BEGIN {insert} END",
        f"CREATE TRIGGER {table}_change AFTER UPDATE ON {table} {when} BEGIN {insert} END",
    )


MIGRATION_0027 = Migration(
    version=27,
    name="first lodgement terms and reassessment decisions",
    statements=(
        """
        CREATE TABLE pricing_terms (
            revision INTEGER PRIMARY KEY,
            kind TEXT NOT NULL,
            subject TEXT NOT NULL,
            effective_from TEXT,
            terms TEXT NOT NULL
        )
        """,
        "CREATE INDEX pricing_terms_lookup ON pricing_terms (kind, subject, revision)",
        *_history(
            "headings",
            "id code description unit basis ad_valorem_bp specific_rate_cents min_duty_cents "
            "max_duty_cents restricted licence_authority de_minimis_cents created_at updated_at",
        ),
        *_history(
            "preference_programs",
            "id code name agreement reduced_rate_bp requires_certificate origin_countries "
            "valid_from valid_to active created_at updated_at",
        ),
        *_history(
            "quotas",
            "id program_id heading_id period_start period_end limit_milli used_milli in_quota_bp "
            "state created_at updated_at",
            "WHEN OLD.period_start <> NEW.period_start OR OLD.period_end <> NEW.period_end "
            "OR OLD.in_quota_bp <> NEW.in_quota_bp OR OLD.limit_milli <> NEW.limit_milli "
            "OR (OLD.state = 'closed') <> (NEW.state = 'closed')",
        ),
        """
        INSERT INTO pricing_terms (kind, subject, effective_from, terms)
        SELECT 'settings', key, NULL, value FROM settings
         WHERE key IN ('assessment.tax_rate_bp', 'assessment.fee_per_line_cents')
        """,
        "ALTER TABLE assessments ADD COLUMN terms_revision INTEGER",
        "ALTER TABLE assessments ADD COLUMN terms_day TEXT",
        "ALTER TABLE assessments ADD COLUMN reason TEXT",
        "ALTER TABLE assessments ADD COLUMN legacy_inputs TEXT",
        """
        CREATE VIEW declaration_pricing_inputs AS
        SELECT d.id, json_array(d.fx_rate_micro, d.freight_cents, d.insurance_cents, d.other_costs_cents,
            (SELECT json_group_array(json_array(id, heading_id, quantity_milli, unit_price_cents,
                                                origin_country, preference_program_id, certificate_ref))
             FROM (SELECT * FROM declaration_lines WHERE declaration_id = d.id ORDER BY line_no))
        ) AS inputs FROM declarations d
        """,
        """
        UPDATE assessments SET legacy_inputs = (
            SELECT inputs FROM declaration_pricing_inputs WHERE id = assessments.declaration_id
        ) WHERE state = 'final' AND superseded_by IS NULL
        """,
        "ALTER TABLE assessments ADD COLUMN fx_rate_micro INTEGER",
        "ALTER TABLE declarations ADD COLUMN manual_fx INTEGER NOT NULL DEFAULT 0",
        "UPDATE assessments SET terms_revision = (SELECT COALESCE(MAX(revision), 0) FROM pricing_terms)",
        "ALTER TABLE payment_plans ADD COLUMN reassessed INTEGER NOT NULL DEFAULT 0",
        """
        UPDATE payment_plans SET reassessed = 1
         WHERE cancelled_at IS NOT NULL AND cancel_reason = (
            SELECT 'the charge was reassessed on ' || d.number || '; agree a new plan'
              FROM assessments a JOIN declarations d ON d.id = a.declaration_id
             WHERE a.id = payment_plans.assessment_id AND a.superseded_by IS NOT NULL
         )
        """,
    ),
)


__all__ = [
    "MIGRATION_0007",
    "MIGRATION_0008",
    "MIGRATION_0009",
    "MIGRATION_0010",
    "MIGRATION_0011",
    "MIGRATION_0012",
    "MIGRATION_0013",
    "MIGRATION_0014",
    "MIGRATION_0015",
    "MIGRATION_0016",
    "MIGRATION_0017",
    "MIGRATION_0018",
    "MIGRATION_0019",
    "MIGRATION_0020",
    "MIGRATION_0021",
    "MIGRATION_0022",
    "MIGRATION_0023",
    "MIGRATION_0024",
    "MIGRATION_0025",
    "MIGRATION_0026",
    "MIGRATION_0027",
]
