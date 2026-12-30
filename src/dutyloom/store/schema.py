"""The schema history up to the sixth migration.

The history is data: this module is one long list of numbered blocks and
:mod:`dutyloom.store.migrations` is the twenty lines of logic that decide whether a
database is up to date. Nothing here executes anything. The seventh block onward
lives in :mod:`dutyloom.store.schema_later`, and the two halves make one list.
"""

from __future__ import annotations

from dutyloom.store.schema_later import (
    MIGRATION_0007,
    MIGRATION_0008,
    MIGRATION_0009,
    MIGRATION_0010,
    MIGRATION_0011,
    MIGRATION_0012,
    MIGRATION_0013,
    MIGRATION_0014,
    MIGRATION_0015,
    MIGRATION_0016,
    MIGRATION_0017,
    MIGRATION_0018,
    MIGRATION_0019,
    MIGRATION_0020,
    MIGRATION_0021,
    MIGRATION_0022,
    MIGRATION_0023,
    MIGRATION_0024,
    MIGRATION_0025,
    MIGRATION_0026,
    MIGRATION_0027,
)
from dutyloom.store.schema_types import SCHEMA_TABLE, Migration

MIGRATION_0001 = Migration(
    version=1,
    name="initial schema",
    statements=(
        SCHEMA_TABLE,
        """
        CREATE TABLE traders (
            id                TEXT    PRIMARY KEY,
            code              TEXT    NOT NULL UNIQUE,
            name              TEXT    NOT NULL,
            kind              TEXT    NOT NULL,
            status            TEXT    NOT NULL,
            tax_id            TEXT,
            email             TEXT,
            credit_terms_days INTEGER NOT NULL DEFAULT 0,
            notes             TEXT,
            created_at        TEXT    NOT NULL,
            updated_at        TEXT    NOT NULL
        )
        """,
        "CREATE INDEX traders_status_idx ON traders (status)",
        "CREATE INDEX traders_name_idx ON traders (name)",
        """
        CREATE TABLE headings (
            id                  TEXT    PRIMARY KEY,
            code                TEXT    NOT NULL UNIQUE,
            description         TEXT    NOT NULL,
            unit                TEXT    NOT NULL,
            basis               TEXT    NOT NULL,
            ad_valorem_bp       INTEGER NOT NULL DEFAULT 0,
            specific_rate_cents INTEGER NOT NULL DEFAULT 0,
            min_duty_cents      INTEGER,
            max_duty_cents      INTEGER,
            restricted          INTEGER NOT NULL DEFAULT 0,
            licence_authority   TEXT,
            de_minimis_cents    INTEGER,
            created_at          TEXT    NOT NULL,
            updated_at          TEXT    NOT NULL
        )
        """,
        "CREATE INDEX headings_basis_idx ON headings (basis)",
        """
        CREATE TABLE preference_programs (
            id                   TEXT    PRIMARY KEY,
            code                 TEXT    NOT NULL UNIQUE,
            name                 TEXT    NOT NULL,
            agreement            TEXT    NOT NULL,
            reduced_rate_bp      INTEGER NOT NULL,
            requires_certificate INTEGER NOT NULL DEFAULT 1,
            origin_countries     TEXT    NOT NULL,
            valid_from           TEXT    NOT NULL,
            valid_to             TEXT    NOT NULL,
            active               INTEGER NOT NULL DEFAULT 1,
            created_at           TEXT    NOT NULL,
            updated_at           TEXT    NOT NULL
        )
        """,
        """
        CREATE TABLE quotas (
            id             TEXT    PRIMARY KEY,
            program_id     TEXT    REFERENCES preference_programs (id),
            heading_id     TEXT    NOT NULL REFERENCES headings (id),
            period_start   TEXT    NOT NULL,
            period_end     TEXT    NOT NULL,
            limit_milli    INTEGER NOT NULL,
            used_milli     INTEGER NOT NULL DEFAULT 0,
            in_quota_bp    INTEGER NOT NULL,
            state          TEXT    NOT NULL,
            created_at     TEXT    NOT NULL,
            updated_at     TEXT    NOT NULL,
            CHECK (used_milli >= 0),
            CHECK (limit_milli > 0)
        )
        """,
        "CREATE INDEX quotas_heading_idx ON quotas (heading_id, period_start, period_end)",
        """
        CREATE TABLE fx_rates (
            id             TEXT PRIMARY KEY,
            currency       TEXT NOT NULL,
            rate_micro     INTEGER NOT NULL,
            effective_from TEXT NOT NULL,
            source         TEXT,
            created_at     TEXT NOT NULL,
            UNIQUE (currency, effective_from),
            CHECK (rate_micro > 0)
        )
        """,
        """
        CREATE TABLE shipments (
            id         TEXT PRIMARY KEY,
            reference  TEXT NOT NULL UNIQUE,
            trader_id  TEXT NOT NULL REFERENCES traders (id),
            mode       TEXT NOT NULL,
            carrier    TEXT,
            vessel     TEXT,
            port_code  TEXT NOT NULL,
            arrival_at TEXT NOT NULL,
            status     TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX shipments_trader_idx ON shipments (trader_id, arrival_at)",
        """
        CREATE TABLE declarations (
            id              TEXT PRIMARY KEY,
            number          TEXT NOT NULL UNIQUE,
            shipment_id     TEXT NOT NULL REFERENCES shipments (id),
            trader_id       TEXT NOT NULL REFERENCES traders (id),
            state           TEXT NOT NULL,
            currency        TEXT NOT NULL,
            fx_rate_micro   INTEGER NOT NULL,
            freight_cents   INTEGER NOT NULL DEFAULT 0,
            insurance_cents INTEGER NOT NULL DEFAULT 0,
            other_costs_cents INTEGER NOT NULL DEFAULT 0,
            lodged_at       TEXT,
            released_at     TEXT,
            void_reason     TEXT,
            notes           TEXT,
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL,
            CHECK (fx_rate_micro > 0)
        )
        """,
        "CREATE INDEX declarations_state_idx ON declarations (state, created_at)",
        "CREATE INDEX declarations_trader_idx ON declarations (trader_id)",
        """
        CREATE TABLE declaration_lines (
            id                   TEXT PRIMARY KEY,
            declaration_id       TEXT NOT NULL REFERENCES declarations (id) ON DELETE CASCADE,
            line_no              INTEGER NOT NULL,
            heading_id           TEXT NOT NULL REFERENCES headings (id),
            description          TEXT NOT NULL,
            quantity_milli       INTEGER NOT NULL,
            unit_price_cents     INTEGER NOT NULL,
            origin_country       TEXT NOT NULL,
            preference_program_id TEXT REFERENCES preference_programs (id),
            certificate_ref      TEXT,
            licence_ref          TEXT,
            created_at           TEXT NOT NULL,
            updated_at           TEXT NOT NULL,
            UNIQUE (declaration_id, line_no),
            CHECK (quantity_milli > 0),
            CHECK (unit_price_cents >= 0)
        )
        """,
        "CREATE INDEX declaration_lines_declaration_idx ON declaration_lines (declaration_id)",
        """
        CREATE TABLE assessments (
            id                  TEXT PRIMARY KEY,
            declaration_id      TEXT NOT NULL REFERENCES declarations (id) ON DELETE CASCADE,
            version             INTEGER NOT NULL,
            state               TEXT NOT NULL,
            customs_value_cents INTEGER NOT NULL,
            duty_cents          INTEGER NOT NULL,
            tax_cents           INTEGER NOT NULL,
            fees_cents          INTEGER NOT NULL,
            total_cents         INTEGER NOT NULL,
            superseded_by       TEXT,
            created_at          TEXT NOT NULL,
            UNIQUE (declaration_id, version)
        )
        """,
        "CREATE INDEX assessments_declaration_idx ON assessments (declaration_id, version)",
        """
        CREATE TABLE assessment_lines (
            id                    TEXT PRIMARY KEY,
            assessment_id         TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            declaration_line_id   TEXT NOT NULL REFERENCES declaration_lines (id),
            customs_value_cents   INTEGER NOT NULL,
            duty_cents            INTEGER NOT NULL,
            tax_cents             INTEGER NOT NULL,
            basis                 TEXT NOT NULL,
            rate_bp               INTEGER NOT NULL,
            quota_quantity_milli  INTEGER NOT NULL DEFAULT 0,
            quota_id              TEXT REFERENCES quotas (id),
            note                  TEXT
        )
        """,
        "CREATE INDEX assessment_lines_assessment_idx ON assessment_lines (assessment_id)",
        """
        CREATE TABLE payments (
            id            TEXT PRIMARY KEY,
            trader_id     TEXT NOT NULL REFERENCES traders (id),
            amount_cents  INTEGER NOT NULL,
            method        TEXT NOT NULL,
            reference     TEXT,
            received_at   TEXT NOT NULL,
            notes         TEXT,
            created_at    TEXT NOT NULL,
            CHECK (amount_cents > 0)
        )
        """,
        "CREATE INDEX payments_trader_idx ON payments (trader_id, received_at)",
        """
        CREATE TABLE payment_allocations (
            id            TEXT PRIMARY KEY,
            payment_id    TEXT NOT NULL REFERENCES payments (id) ON DELETE CASCADE,
            assessment_id TEXT NOT NULL REFERENCES assessments (id),
            amount_cents  INTEGER NOT NULL,
            created_at    TEXT NOT NULL,
            UNIQUE (payment_id, assessment_id),
            CHECK (amount_cents > 0)
        )
        """,
        "CREATE INDEX payment_allocations_assessment_idx ON payment_allocations (assessment_id)",
        """
        CREATE TABLE bonds (
            id           TEXT PRIMARY KEY,
            trader_id    TEXT NOT NULL REFERENCES traders (id),
            reference    TEXT NOT NULL UNIQUE,
            kind         TEXT NOT NULL,
            limit_cents  INTEGER NOT NULL,
            used_cents   INTEGER NOT NULL DEFAULT 0,
            valid_until  TEXT NOT NULL,
            state        TEXT NOT NULL,
            created_at   TEXT NOT NULL,
            updated_at   TEXT NOT NULL,
            CHECK (limit_cents > 0),
            CHECK (used_cents >= 0)
        )
        """,
        "CREATE INDEX bonds_trader_idx ON bonds (trader_id, state)",
        """
        CREATE TABLE transit_movements (
            id             TEXT PRIMARY KEY,
            declaration_id TEXT NOT NULL REFERENCES declarations (id),
            bond_id        TEXT NOT NULL REFERENCES bonds (id),
            destination    TEXT NOT NULL,
            deadline_at    TEXT NOT NULL,
            state          TEXT NOT NULL,
            closed_at      TEXT,
            created_at     TEXT NOT NULL,
            updated_at     TEXT NOT NULL
        )
        """,
        "CREATE INDEX transit_state_idx ON transit_movements (state, deadline_at)",
        """
        CREATE TABLE drawback_claims (
            id                 TEXT PRIMARY KEY,
            trader_id          TEXT NOT NULL REFERENCES traders (id),
            declaration_id     TEXT NOT NULL REFERENCES declarations (id),
            assessment_id      TEXT NOT NULL REFERENCES assessments (id),
            duty_paid_cents    INTEGER NOT NULL,
            claim_rate_bp      INTEGER NOT NULL,
            claim_amount_cents INTEGER NOT NULL,
            window_end         TEXT NOT NULL,
            state              TEXT NOT NULL,
            export_reference   TEXT,
            decided_at         TEXT,
            created_at         TEXT NOT NULL,
            updated_at         TEXT NOT NULL
        )
        """,
        "CREATE INDEX drawback_state_idx ON drawback_claims (state, window_end)",
        """
        CREATE TABLE licences (
            id         TEXT PRIMARY KEY,
            trader_id  TEXT NOT NULL REFERENCES traders (id),
            heading_id TEXT NOT NULL REFERENCES headings (id),
            authority  TEXT NOT NULL,
            reference  TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_to   TEXT NOT NULL,
            notes      TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (trader_id, heading_id, reference)
        )
        """,
        """
        CREATE TABLE audit_events (
            id        TEXT PRIMARY KEY,
            entity    TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            action    TEXT NOT NULL,
            actor     TEXT NOT NULL,
            at        TEXT NOT NULL,
            payload   TEXT,
            CHECK (length(trim(actor)) > 0)
        )
        """,
        "CREATE INDEX audit_entity_idx ON audit_events (entity, entity_id, at)",
        "CREATE INDEX audit_actor_idx ON audit_events (actor, at)",
    ),
)

MIGRATION_0002 = Migration(
    version=2,
    name="settings table",
    statements=(
        """
        CREATE TABLE settings (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
    ),
)

MIGRATION_0003 = Migration(
    version=3,
    name="assessment lines become immutable snapshots",
    statements=(
        """
        CREATE TABLE assessment_lines_new (
            id                   TEXT PRIMARY KEY,
            assessment_id        TEXT NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
            declaration_line_id  TEXT REFERENCES declaration_lines (id) ON DELETE SET NULL,
            heading_code         TEXT NOT NULL DEFAULT '',
            description          TEXT NOT NULL DEFAULT '',
            quantity_milli       INTEGER NOT NULL DEFAULT 0,
            customs_value_cents  INTEGER NOT NULL,
            duty_cents           INTEGER NOT NULL,
            tax_cents            INTEGER NOT NULL,
            basis                TEXT NOT NULL,
            rate_bp              INTEGER NOT NULL,
            quota_quantity_milli INTEGER NOT NULL DEFAULT 0,
            quota_id             TEXT REFERENCES quotas (id),
            note                 TEXT
        )
        """,
        """
        INSERT INTO assessment_lines_new (id, assessment_id, declaration_line_id,
                                          customs_value_cents, duty_cents, tax_cents, basis,
                                          rate_bp, quota_quantity_milli, quota_id, note)
        SELECT id, assessment_id, declaration_line_id, customs_value_cents, duty_cents,
               tax_cents, basis, rate_bp, quota_quantity_milli, quota_id, note
          FROM assessment_lines
        """,
        "DROP TABLE assessment_lines",
        "ALTER TABLE assessment_lines_new RENAME TO assessment_lines",
        "CREATE INDEX assessment_lines_assessment_idx ON assessment_lines (assessment_id)",
        "CREATE INDEX assessment_lines_heading_idx ON assessment_lines (heading_code)",
    ),
)

MIGRATION_0004 = Migration(
    version=4,
    name="payments can be reversed",
    statements=(
        "ALTER TABLE payments ADD COLUMN reversed_at TEXT",
        "ALTER TABLE payments ADD COLUMN reversal_reason TEXT",
        "CREATE INDEX payments_reversed_idx ON payments (reversed_at)",
    ),
)

MIGRATION_0005 = Migration(
    version=5,
    name="declarations record an inspection hold",
    statements=(
        "ALTER TABLE declarations ADD COLUMN held_at TEXT",
        "ALTER TABLE declarations ADD COLUMN hold_reason TEXT",
        "ALTER TABLE declarations ADD COLUMN resume_state TEXT",
        "CREATE INDEX declarations_held_idx ON declarations (held_at)",
    ),
)

MIGRATION_0006 = Migration(
    version=6,
    name="payment plans split an assessment over instalments",
    statements=(
        """
        CREATE TABLE payment_plans (
            id            TEXT PRIMARY KEY,
            assessment_id TEXT NOT NULL UNIQUE REFERENCES assessments (id) ON DELETE CASCADE,
            created_at    TEXT NOT NULL,
            closed_at     TEXT
        )
        """,
        """
        CREATE TABLE plan_instalments (
            id           TEXT PRIMARY KEY,
            plan_id      TEXT NOT NULL REFERENCES payment_plans (id) ON DELETE CASCADE,
            sequence     INTEGER NOT NULL,
            due_on       TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            paid_cents   INTEGER NOT NULL DEFAULT 0,
            UNIQUE (plan_id, sequence),
            CHECK (amount_cents > 0),
            CHECK (paid_cents >= 0 AND paid_cents <= amount_cents)
        )
        """,
        "CREATE INDEX plan_instalments_due_idx ON plan_instalments (due_on)",
    ),
)

MIGRATIONS: tuple[Migration, ...] = (
    MIGRATION_0001,
    MIGRATION_0002,
    MIGRATION_0003,
    MIGRATION_0004,
    MIGRATION_0005,
    MIGRATION_0006,
    MIGRATION_0007,
    MIGRATION_0008,
    MIGRATION_0009,
    MIGRATION_0010,
    MIGRATION_0011,
    MIGRATION_0012,
    MIGRATION_0013,
    MIGRATION_0014,
    MIGRATION_0015,
    MIGRATION_0016,
    MIGRATION_0017,
    MIGRATION_0018,
    MIGRATION_0019,
    MIGRATION_0020,
    MIGRATION_0021,
    MIGRATION_0022,
    MIGRATION_0023,
    MIGRATION_0024,
    MIGRATION_0025,
    MIGRATION_0026,
    MIGRATION_0027,
)

__all__ = ["MIGRATIONS", "SCHEMA_TABLE", "Migration"]
