# Security

## What the tool trusts

Dutyloom trusts the operating system for identity. `DUTYLOOM_ACTOR` names the
person a change is attributed to; the tool records it faithfully and does not
authenticate it. **The audit trail is attribution, not authentication.** If two
people share one shell account they share one actor name, and the trail cannot
tell them apart. Run one actor per person, or front the CLI with your own
authentication.

## Files and permissions

- The database file is created `0600`.
- Backups are written `0600`, with a `.sha256.json` beside them.
- A restore verifies the checksum and runs `PRAGMA integrity_check` before it
  replaces the live database, and refuses a backup with no checksum file.

## Secrets

Dutyloom needs no credentials and holds none. It reads configuration from the
environment only: `DUTYLOOM_DB_PATH`, `DUTYLOOM_ACTOR`, `DUTYLOOM_LOG_LEVEL`,
`DUTYLOOM_PAGE_SIZE`, `DUTYLOOM_OUTPUT`, `DUTYLOOM_JSON_LOGS`,
`DUTYLOOM_BACKUP_DIR`. None of them is a secret, and nothing secret belongs in
them. `.env` files are git-ignored and a guard test fails the build if one is
committed.

## SQL

Every value is a bound parameter. An `IN`-list is passed as one JSON array and
expanded with `json_each`. Identifiers (a sort column, a table name) come only
from a closed allowlist and raise a typed error otherwise. There is no string
interpolation of user input into SQL anywhere in the store.

## Input handling

- Money, quantities and rates are parsed exactly; anything the tool cannot
  represent is refused rather than rounded.
- `LIKE` searches escape `%`, `_` and the escape character.
- CSV imports validate the header, refuse unknown columns and abort the whole
  file on the first bad row.
- Unparseable dates, unknown enum values and unknown references all fail with a
  stable error code and exit status `2`.

## Separation of duties

Every write carries an actor, and the audit trail keeps the entity, the action
and a payload. Segregation of duties is therefore **auditable but not enforced**:
the tool will let one actor both lodge and pay. If you need enforcement, put it
in the process around the tool and use the audit trail to prove it was followed.
