# Security

Dutyloom keeps a customs ledger on one machine, usually on a broker's laptop or a
single small server. That shape decides what the threats actually are.

## Assets

- **The ledger itself.** Declarations, payments and assessments are commercially
  sensitive: they name clients, values, duty paid and bank references.
- **The audit trail.** Its value depends entirely on nobody having edited it.
- **Credentials.** There are none in the database by design: no passwords, no API
  keys, no bank credentials. The tool never asks for them.

## Threats and what answers them

| Threat | Answer |
| --- | --- |
| Another local user reads the database | The file is created `0600`, and the container runs as a non-root user with a dedicated volume |
| SQL injection through a reference, a note or an imported CSV | Every value is a bound parameter and every predicate is a constant fragment; `dutyloom.store.sql` is the only place a statement is assembled, and the importers validate row by row before anything is written |
| A crafted CSV or backup file | Imports parse strictly and refuse the whole file on the first bad row; a restore verifies the checksum before it replaces anything |
| Someone edits history after the fact | Every mutation writes an audit event in the same transaction as the change; `audit export` writes a hash chain and `audit verify` re-walks it |
| Two writers corrupt each other | One `BEGIN IMMEDIATE` transaction per command, with a bounded retry when the write race is lost |
| A wrong number reaches a client | Money is integer cents, rates are integer basis points, quantities are integer milli-units, and nothing in the package uses a float for value |
| Secrets in the repository | CI fails on a committed `.env` file and on a hardcoded-secret pattern; the scanner in CI fails the build on a medium finding |

## What this tool deliberately does not do

- It does not store bank credentials, and it cannot move money. Payments are
  records of money that moved elsewhere.
- It does not talk to a customs authority. Tariff schedules, rates, preference
  programs and quotas are imported data, so a wrong schedule is a data problem
  the operator can see and correct, not a hidden rule in the code.
- It has no secret manager integration, because it holds no secrets to manage.

## Dependency audit

CI audits the **runtime** dependency set - the requirements installed with a plain
`pip install dutyloom` - using `scripts/audit_runtime.py`, which reads them from the
package metadata (or `pyproject.toml` on a tree that is not installed) and refuses to
run if a development tool has leaked into the set. The development toolchain
(pytest, hypothesis, mypy, ruff, pip-audit and their own dependencies) is not audited
as ours: none of it is installed on a broker's machine, so an advisory there is not a
vulnerability in what we ship, and a permanently red build teaches people to ignore
the gate.

A dev-only advisory that is worth knowing about is recorded here, with the package,
the advisory id and the reason it does not reach a user. A finding in the runtime set
is never recorded here as an excuse: it is fixed by upgrading, or it blocks the build.

| Package | Advisory | Why it does not ship |
| --- | --- | --- |
| _(none recorded)_ | | |

## Reporting a problem

Open an issue describing the impact and the smallest reproduction, or email the
maintainer for anything that should not be public yet. Please do not include a
real client's declaration or bank details in a report; a synthetic example with
the same shape is enough.

## Supported versions

The latest released minor version receives fixes. Older tags stay published so an
audit can see what was deployed, and they are never moved or deleted.
