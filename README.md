# Dutyloom

A customs declaration and duty assessment ledger for freight brokers and importers.

Dutyloom turns a shipment into a declaration, a declaration into an assessment,
and an assessment into money received. It keeps the tariff schedule, preference
programs, quotas, bonds and drawback claims in one SQLite database with an audit
trail on every write, and it computes duty exactly - integer cents, integer
basis points, integer milli-units - so an assessment can be reconciled to the
penny.

Nothing in the tool is specific to one country. The schedule, the rates, the
preference programs, the quotas and the drawback terms are all imported or
configured data, so the same build serves any customs regime whose rules fit the
shapes described in `docs/architecture.md`.

## Install

With `uv`, which is what the CI and the container use:

```bash
uv sync --extra dev          # exact versions from uv.lock
uv run dutyloom --help
```

Or with pip, if you would rather not install a tool:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## First run

```bash
export DUTYLOOM_ACTOR=your.name            # recorded on every write
export DUTYLOOM_DB_PATH=./dutyloom.db

dutyloom fx record --currency EUR --rate 1.10 --effective-from 2026-01-01T00:00:00Z
dutyloom trader add --code ACME --name "Acme Imports Ltd"
dutyloom tariff add --code 8471.30 --description "Portable computers" \
    --unit pcs --basis ad_valorem --ad-valorem 8%
dutyloom shipment add --reference SHP-1 --trader ACME --mode sea --port ALEX \
    --arrival 2026-03-01T09:00:00Z
dutyloom declaration create --number DECL-1 --shipment SHP-1 --currency EUR \
    --freight 100 --insurance 20
dutyloom declaration add-line --declaration DECL-1 --heading 8471.30 \
    --description "Laptops" --quantity 10 --unit-price 900 --origin DE
dutyloom declaration lodge --declaration DECL-1 --lodged-at 2026-03-15T10:00:00Z
```

Every run accepts `--format table|kv|json|csv` before the command group, as in
`dutyloom --format json declaration lodge`. `kv` prints one record as a column of field
and value, and a report whose fields are themselves records prints that way by default: a cell
holding a JSON document wraps into shards in an eighty-column terminal. Exit statuses are `0` for a
complete answer, `1` for a negative or partial one, `2` for unusable input.

## What it does

| Area | Commands |
| --- | --- |
| Traders | `trader add`, `list`, `show`, `hold`, `release`, `update`, `duty` |
| Tariff | `tariff add`, `list`, `show`, `set-duty` |
| Programs | `program add`, `list`, `activate`, `deactivate` |
| Quotas | `quota open`, `list`, `close` |
| Rates | `fx record`, `list`, `show` |
| Shipments | `shipment add`, `list`, `arrive`, `show` |
| Declarations | `declaration create`, `add-line`, `remove-line`, `set-costs`, `lodge`, `assess`, `amend`, `release`, `void`, `show`, `list` |
| Payments | `payment record`, `apply`, `reverse`, `reconcile`, `list`, `show` |
| Bonds | `bond add`, `list`, `defer`, `settle`, `transit-open`, `transit-close`, `transit-list` |
| Drawback | `drawback open`, `submit`, `approve`, `reject`, `pay`, `list`, `expiring` |
| Licences | `licence add`, `list` |
| Reports | `report duty-by-heading`, `duty-by-declaration`, `duty-by-rule`, `revenue`, `statement`, `quota-utilization`, `aging`, `exceptions`, `drift`, `shipment-cost`, `month-close`, `pipeline`, `clearance`, `plans`, `drawback`, `fx` |
| Data | `data import-tariff`, `import-lines`, `export-declarations`, `export-lines`, `export-payments`, `backup`, `verify`, `restore`, `sweep`, `health`, `integrity`, `metrics` |
| Audit | `audit list`, `export`, `verify` |
| Settings | `config show`, `set-tax-rate`, `set-fee`, `set-drawback` |

Coverage is measured in CI (`pytest --cov`), and the suite holds 95.5% of the package: the
figure is a result of the tests being written with the features, not a target of its own.

Tax starts at zero because the rate is a jurisdiction's, not a default: set it before the first
lodgement with `dutyloom config set-tax-rate 14%`, and a lodge that runs without one says so in
its notices.

## Closing a month

Four commands answer the questions a broker asks at month end, and each states the
window or the rule it used, because a figure without its basis cannot be checked.

```bash
# What did we assess, collect, and take back, and what is still owed?
dutyloom report month-close --month 2026-03

# Does the bank agree with the ledger?  Nothing is written either way.
dutyloom payment reconcile --trader ACME --file march-statement.csv

# Has the schedule moved since these declarations were assessed?
dutyloom report drift --declaration DECL-1

# Hand an auditor a trail they can verify without trusting us.
dutyloom audit export audit-2026-03.jsonl --since 2026-03-01T00:00:00Z
dutyloom audit verify audit-2026-03.jsonl
```

`--lodged-at` is the instant the paperwork says the file went in. Leave it out and the desk's
clock is used; give it and the assessment carries the same instant, so a March file typed up in
December lands in March and the month close reports the charge beside the money.

A payment the bank returns is not deleted: `payment reverse` keeps it, records the
reason, undoes its allocations, and puts the declarations it paid back to owing.
The month-close report counts the receipt when it arrived and the return when it happened.

## Loading a schedule safely

A schedule downloaded from an authority is validated before it is loaded:

```bash
dutyloom data import-tariff schedule-2026.csv --dry-run   # nothing is written
dutyloom data import-tariff schedule-2026.csv             # all or nothing
```

The dry run parses and validates every row exactly as the real import does. For
declaration lines the dry run goes further: it runs the real import inside a
savepoint and rolls it back, so its report describes what would actually have
happened rather than what a second validator believes would happen.

## Operating it

```bash
dutyloom data health                                  # is this database trustworthy?
dutyloom data metrics --output prometheus             # for a scraper
dutyloom data backup backups/dutyloom-20260301.db    # give the output filename
dutyloom data verify backups/dutyloom-20260301.db     # checksum before you rely on it
```

The container health check runs `data health`, so a full volume or a schema behind
restarts the container instead of sitting there healthy-looking. `docs/runbook.md`
says who consumes each of these surfaces.

## Reports at a glance

```bash
dutyloom report actions                  # everything waiting, most urgent first
dutyloom report forecast --weeks 8       # when the owed duty actually arrives
dutyloom report exceptions               # declarations the ledger cannot settle
dutyloom report month-close --month 2026-02
dutyloom report cash --month 2026-02     # what crossed the bank, in both directions
```

`report actions` is the morning view: a licence or bond running out, an instalment
past its date, a refund approved and unpaid, a declaration held for inspection, a
declaration that has not moved in a fortnight, an interest waiver that ran out before
anybody renewed it. Every row carries its priority, the
date it bites and the amount at stake, so nothing depends on remembering which of
six reports to open first.

`report forecast` answers a different question from "how much is owed": instalments
are dated, so they land in the week they fall due, while money owed on an
assessment with no payment plan keeps its own undated line rather than borrowing a
schedule the trader never agreed to.

### Two families of report

The reports split along one line, and knowing which side a question is on saves
opening four of them:

| Question | Reports | Reads |
| --- | --- | --- |
| What has to be done next? | `actions`, `pipeline`, `holds`, `clearance`, `licences`, `transit`, `programs`, `volume`, `voids`, `amendments`, `capacity`, `disputes`, `dispute-outcomes`, `reason-index`, `deadlines` | the declaration tables: states, dates, holds, amendments |
| Where is the money? | `month-close`, `cash`, `collections`, `interest`, `refunds`, `credit`, `exposure`, `trial-balance`, `bad-debt`, `write-offs`, `punctuality`, `recoveries`, `forecast` | payments, allocations, refunds, write-offs, interest |

Both families read the same "what is owed" rule, so a balance in `exposure` and the
same balance in `statement` cannot disagree. The operational reports are the ones a
desk opens on a Monday; the money reports are the ones a month-end close needs.

```bash
dutyloom report pipeline                 # open files by stage, and what stopped moving
dutyloom report clearance --slowest 5    # the files that took longest to clear
dutyloom report licences --expiring-days 45
dutyloom report collections --month 2026-02   # receipts by payment method
dutyloom report plans                    # which instalments are actually late
dutyloom report drawback                 # claim windows that are closing
dutyloom report fx                       # the rate in force, and how old it is
dutyloom report exceptions --min-interest 25   # late interest worth chasing
dutyloom report interest --month 2026-02 # what that month added to the interest
dutyloom report waivers                 # the decisions not to charge, and what lapsed
dutyloom report waivers --by-trader     # whose goodwill is worth the most, account by account
dutyloom report statements              # every account with a balance, and the book total
dutyloom audit list --action hold       # every inspection hold ever placed
dutyloom report actions --by-kind       # the morning list, folded into kinds of work
dutyloom report bonds --expiring-days 45  # which facility stops answering, and when
dutyloom report transit --closing-days 7  # bonded movements about to run out of time
dutyloom report programs                  # duty per preference program, idle ones included
dutyloom report write-offs --month 2026-03 --by-reason  # why the money was abandoned
dutyloom report holds --by-reason         # which reason is holding the most goods
dutyloom report scorecard --trader ACME   # one trader: lodged, owed, argued, paid
dutyloom report shipments --by-port       # which gate the consignments are piling up at
dutyloom report refunds --by-reason       # why the overpayments keep happening
dutyloom report waivers --by-authority    # who is giving the interest away
dutyloom report amendments --by-trader    # whose paperwork keeps changing
dutyloom report drawback --by-trader      # whose claim windows are closing
dutyloom report quota-utilization --closing-only  # which reduced rate is nearly gone
dutyloom audit summary --by-day           # what happened, and on which afternoon
dutyloom report collections --month 2026-03 --by-trader  # who actually paid
dutyloom report exceptions --by-trader    # whose calls the morning list is
dutyloom report clearance --by-port       # which gate clears the slowest
dutyloom report volume --by-trader        # who kept the desk busy
dutyloom report digest --month 2026-03    # the whole month on one page
dutyloom report shipments                # what is at the port with nothing lodged
dutyloom trader letters --by-reason     # the pile, split by why each letter exists
```

## When something goes wrong

Every command logs one start line and one finish line with the same request id, so
two brokers sharing a database stay readable in one log file. Set the level with
`DUTYLOOM_LOG_LEVEL` (`debug`, `info`, `warning`, `error`) and `DUTYLOOM_LOG_JSON=1`
for one JSON object per line.

An unexpected failure never leaves a bare traceback on a scrolling terminal:

```bash
dutyloom errors list                # recent crashes, newest first
dutyloom errors list --counts       # grouped by fingerprint
dutyloom errors show <fingerprint>  # the traceback behind one of them
```

The ledger is a JSON Lines file beside the database (`<database>.errors.jsonl`, or
`DUTYLOOM_ERROR_LOG`). Crashes are grouped by a fingerprint built from the
exception type, the message with ids and numbers masked, and the innermost frame, so
two reports of one bug match. The crashing command prints that fingerprint and the
ledger path on its way out.

Set `DUTYLOOM_SENTRY_DSN` to forward the same event to a Sentry-compatible
collector; the event id is the fingerprint, and the environment comes from
`DUTYLOOM_SENTRY_ENVIRONMENT`. Forwarding is best effort - an unreachable collector
is counted and swallowed, because a broken command must not become a hung one.

## Development

```bash
uv sync --extra dev
uv run pytest                 # the suite, with the coverage gate
uv run ruff check .           # lint, including the security rules
uv run ruff format --check .  # formatting
uv run mypy                   # strict, every file
```

`CONTRIBUTING.md` describes the gates and the review checklist; `.editorconfig`
keeps editors from reformatting the tree into a diff nobody meant to send.

## Documentation

- `docs/architecture.md` - layers, data model, and where each rule lives
- `docs/commands.md` - every command with its flags and exit status
- `docs/runbook.md` - day-to-day operation and recovery
- `docs/security.md` - the trust model, permissions, and what the audit trail proves
- `docs/data-and-logging.md` - what is stored, what is logged, what leaves the machine
- `CONTRIBUTING.md` - the gates a change has to pass

## Licence

MIT. See `LICENSE`.
