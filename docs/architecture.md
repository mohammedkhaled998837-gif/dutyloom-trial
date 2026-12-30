# Architecture

Dutyloom is one process, one SQLite database and four layers. The layers only
ever import downwards, and a guard test enforces it.

```
spec/     declarations: dataclasses, enums, row mapping. No behaviour.
store/    SQLite: schema, migrations, sessions, repositories, audit writes.
domain/   rules: valuation, duty, declaration lifecycle, payments, bonds, drawback.
cli/      argument parsing, output formatting, exit statuses.
```

`reports/` and `io/` sit beside `domain/`: they read through the store and never
hold a rule of their own.

## Data model

| Table | What it holds |
| --- | --- |
| `traders` | the parties a declaration is made for, with credit terms and a status |
| `headings` | the tariff schedule: code, unit, duty basis, rates, restrictions |
| `preference_programs` | origin-based reductions, their certificate rule and validity |
| `quotas` | a quantity-limited reduced rate for one heading inside a period |
| `fx_rates` | exchange rates into USD, as integers scaled by one million |
| `shipments` | a consignment, its carrier, port and arrival |
| `declarations` | the legal statement: trader, shipment, currency, costs, state |
| `declaration_lines` | the goods: heading, quantity, unit price, origin, references |
| `assessments` | one version of the computed totals per declaration |
| `assessment_lines` | the computed line: value, duty, tax, rule, rate, quota used |
| `payments` / `payment_allocations` | money received, and what it settled |
| `bonds` / `transit_movements` | deferred duty and bonded journeys |
| `drawback_claims` | duty claimed back on re-export |
| `licences` | a trader's permission to import a restricted heading |
| `transit` | a bonded movement from one office to another, with a deadline |
| `programs` | a reduced rate a claim has to ask for, and what it carried |
| `write-off reason` | the words typed when a balance was abandoned, folded for grouping |
| `dispute outcome` | how a closed argument ended, and how many days it took |
| `punctuality` | days from a charge being raised to the payment that covered it |
| `reason index` | the free-text reasons from holds, voids, write-offs and disputes in one list |
| `scorecard` | one trader's whole picture, read through the same rules as the reports it summarises |
| `deadlines` | the dated obligations from four tables in one horizon |
| `cover` | how much of what is owed no active bond stands behind |
| `duty by trader` | charged, collected and outstanding per trader, in the statement's own rules |
| `audit_events` | who changed what, when, with the actor required non-blank |
| `settings` | the tax rate, per-line fee and drawback terms that change money |

### Why assessment lines are snapshots

An assessment line stores the heading code, description and quantity it was
computed from, and only references the declaration line. A declaration may be
amended, and an amendment may delete a line; the superseded assessment must
still be readable exactly as it was issued. The snapshot columns are what make
that true, and they are why deleting a line cannot corrupt history.

### Amendments carry the money

When an amendment is lodged, the payments allocated to the superseded assessment
move onto the new version, up to its total. Whatever does not fit becomes
unallocated credit on the payment, and a declaration whose new total is fully
covered is marked paid at lodgement. An amendment can therefore raise or lower
the bill without ever losing track of what was already received.

### Money, quantities and rates

- Money is integer cents, in `Money`. A fraction of a cent refuses.
- Quantities are integer milli-units, in `Quantity` (three decimals).
- Ad valorem rates are integer basis points, in `Rate` (1 bp = 0.01%).
- Exchange rates are integers scaled by one million.

Nothing that touches money uses a float. Freight and insurance are apportioned
across lines by value with largest-remainder rounding, so the line values always
add back to the declaration total to the cent.

## Duty precedence

1. A heading's `de_minimis` threshold charges nothing at or below it.
2. An open quota charges its rate on the part of the quantity that still fits,
   and the normal rate on the remainder. The value is split in the same
   proportion as the quantity.
3. A preference program replaces the normal rate on whatever the quota did not
   cover, and never increases the duty.
4. Minimum and maximum duty clamp the normal duty only.

## Transactions

Every command opens at most one `BEGIN IMMEDIATE` transaction. Check-then-write
rules - quota consumption, bond limits, payment allocation - re-read inside that
transaction and write conditionally, so two concurrent lodgements cannot both
take the last of a quota. Nested repository calls join the outer transaction.

## The audit trail

`Session.record` is the only writer to `audit_events`, and every mutation path
calls it inside the same transaction as the change. A write that rolls back
leaves no audit event, and a write that commits always leaves one.

## Concurrency and retries

Two CLI processes on one database are expected. The write path opens
`BEGIN IMMEDIATE` under a bounded retry policy (`dutyloom.retry`): exponential
backoff with jitter, injected sleep and injected randomness, so a test walks the
whole schedule without waiting. Only SQLite's busy/locked failure is retried; any
other error is re-raised untouched, because a bug that is retried is a bug that
is hidden.

## Logging

`dutyloom.logging` owns the only structlog configuration. `main` logs one start
and one finish line per invocation, both carrying a request id, and a failed
command logs its error code and details. Table mode writes answers to stdout and
logs to stderr, so a log line never contaminates a piped CSV.

## Reconciliation

`payment reconcile` compares a bank statement to the payments the ledger holds
for one trader. References are folded to their alphanumeric characters before
comparison, and a pairing is only reported when the evidence is unambiguous:
reference plus amount, or amount with exactly one candidate in the date window.
Everything else is an exception with a reason, never a guess.

## Audit export

`audit export` writes JSON Lines oldest first. Each record carries the hash of
its predecessor and a hash of its own event, and the file ends with a manifest
naming the root hash and the row count. `audit verify` re-walks the chain and
names the first record that does not fit. The chain proves the export is
unedited; it does not protect the database, and the manifest says so.

## Days, instants and the desk's calendar

Instants are stored in UTC and are never stored as a day. A day only exists where somebody is
working, so every question about a day goes through `dutyloom.clock`:

- `day_of(instant, tz)` is the calendar day an instant falls on, in the desk's timezone. The
  timezone comes from `DUTYLOOM_TZ` and is carried on the session, so a report and a command
  running at the same moment agree about what day it is.
- `day_window(day, tz)` turns a day back into the two instants that bound it, for a query that
  has to compare instants.
- `elapsed_days(start, end, tz)` counts whole desk days between two instants and never returns a
  negative: a wait measured on the UTC calendar is a wait measured on the wrong one, and a clock
  that stepped backwards would otherwise pull an average down.
- `Session.today()` and `Repos.today()` are the desk's day right now.

A stored instant is turned into a day with `day_of`, never with `instant.date()`: a shipment that
landed at 22:00 in Cairo is a day old the next morning, and `instant.date()` would say it is still
the day before. This is the bug the reports and the readiness check each carried before the rule
moved into `clock`.

## One rule for a balance

What a declaration still owes is defined once, in `dutyloom/ledger/balances.py` and
in the `REMAINING_CENTS` SQL beside the assessments repository:

    outstanding = max(0, assessment total - allocations - unrecovered active write-offs)

A voided charge owes zero. Reversing a receipt removes its allocations. A refund uses
credit already left on the account, so it does not settle duty a second time.

`PaymentQueries.unapplied_all` works from each unreversed receipt less its allocations.
New payouts record cents per receipt in the payout audit event. A later entry cannot
move that money onto another receipt. For old unlinked payouts it uses free receipts in
receipt order, breaking ties by insertion order. The statement includes the original
receipt and the money paid out, each on its own date. The credit list shows cash still
held. Allocation and new payouts also reserve open, submitted and approved claims.
An approved re-export award funds its own payout when paid.

### The two readers have to count the same rows

The rule above is written twice, once as SQL for the reports that sum many charges and once as
Python for the ones that read a single charge. That is two chances to disagree, and they have:
`REMAINING_CENTS` subtracted every write-off on a charge, while `balance_for` subtracted only the
ones still standing, so `declaration restore` put a debt back on the record and the ageing report
went on treating it as abandoned.

The rule for keeping them together is that both read the same columns with the same conditions. A
write-off counts while `restored_at` is null; a paid refund reduces free credit. A reversed
payment counts for nothing because its allocations are gone. `tests/test_remaining_cents_parity.py`
walks a payment, a write-off, a restore and a recovery through both readers, and
`tests/test_duty_rows_parity.py` checks that the rows `trader duty` lists add up to the total it
quotes.

## Store layout

`store/assessments_repo.py` holds the writes and the single-row reads for assessments;
the queries that span many of them (`monthly_totals`, `heading_totals`, `program_totals`,
`settlement_rows`) live in `store/assessment_totals.py` as `AssessmentTotalsQueries`, mixed
into `AssessmentsRepo`. The split is invisible to callers: `Repos.assessments` exposes both.
