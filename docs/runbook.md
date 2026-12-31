# Runbook

## Daily

1. `dutyloom report exceptions` - the morning list: stale declarations, expired
   bonds, overdue bonded movements, closing drawback windows.
2. `dutyloom report aging` - outstanding duty by age, oldest first.
3. `dutyloom data integrity` - a clean SQLite integrity check.

## Before a new tariff period

```bash
dutyloom data backup /var/backups/dutyloom-$(date +%F).sqlite
dutyloom data verify /var/backups/dutyloom-$(date +%F).sqlite
```

Then, after the schedule is published:

```bash
dutyloom data import-tariff schedule-2027-q1.csv
dutyloom tariff list --limit 5
```

The import is all-or-nothing: a bad row aborts the file and nothing is written.
Rows whose code already exists are skipped and reported; the command exits `1`
to say the answer was partial.

## Closing a quota period

`dutyloom quota close <id>` when the period ends. The sweep that runs with
`SweepService` also closes finished periods; nothing else needs to happen.

## Recovering from a bad change

1. `dutyloom data backup now.sqlite` - take a snapshot of the current state
   first, even if it is wrong, so the mistake can be examined later.
2. `dutyloom audit list --entity declaration --entity-id <id>` - read what
   happened and who did it.
3. `dutyloom data restore backup.sqlite --yes` - replace the database with a
   verified backup. The restore verifies the checksum and runs an integrity
   check before touching the live file.

A void declaration is never deleted: `dutyloom declaration void` records the
reason and keeps the history.

## When the exchange rate is wrong

Rates are never rewritten. Record the corrected rate with a later
`--effective-from`; declarations already lodged keep the rate they used, and new
declarations pick up the correction.

## Exit statuses in a script

```bash
if dutyloom declaration lodge --declaration D-1; then
  echo lodged
elif [ $? -eq 1 ]; then
  echo "lodged with notices"
else
  echo "refused: check the error code"
fi
```

`--format json` prints one object; on failure it prints an `error` envelope with
a stable `code` to stderr.

## Monitoring surfaces and who consumes them

| Surface | Consumer |
| --- | --- |
| `dutyloom data health` | the container `HEALTHCHECK`, the compose service command, and the CI monitoring smoke step |
| `dutyloom data metrics --output prometheus` | a scraper (see below) and the CI smoke step, which fails if the exposition loses its `# TYPE` line |
| the `command.started` / `command.finished` log lines | `docker logs`, or whatever collects stderr |

CI checks the JSON `healthy` flag and looks for a line beginning with
`# TYPE dutyloom_` in the Prometheus output. The container health check reports
status. Restart policy belongs to the deployment.

### Scraping database health

Point the job at an existing database and set `DUTYLOOM_ACTOR` for the account
running it. A scrape reads one snapshot without applying migrations. It emits
the following gauges even in a new process on an initialized, empty ledger.

| Gauge | Meaning |
| --- | --- |
| `dutyloom_healthy` | 1 when `data health` finds no errors, otherwise 0. Warnings alone leave this at 1. |
| `dutyloom_health_check_ok` | One sample per finding, labelled by `check` and `severity`. Only `ok` scores 1. Warnings and errors score 0. |
| `dutyloom_schema_version` | Highest applied migration, or 0 if none have run. |
| `dutyloom_open_declarations` | Declarations in `lodged`, `assessed` or `paid` state. |
| `dutyloom_expiring_bonds` | Active bonds valid until at most seven days from now, including those already past that date. |

An unmigrated file has no workload tables, so the last two gauges are absent.
Any command counters follow the gauges. Counters live only in the process that
recorded them. A new cron invocation cannot count earlier commands.

For the node exporter textfile collector, replace the example database path
and publish the file only after the command succeeds.

```cron
DUTYLOOM_ACTOR=monitor
DUTYLOOM_DB_PATH=/var/lib/dutyloom/ledger.db
* * * * * cd /var/lib/node_exporter/textfile && dutyloom data metrics --output prometheus > dutyloom.prom.$$ && mv dutyloom.prom.$$ dutyloom.prom
```

Run `node_exporter` with `--collector.textfile.directory=/var/lib/node_exporter/textfile`.
If the job fails, the previous file remains in place. Monitor its age as well.

## The security scan

CI runs the S rule selection through the linter the project already ships:
`ruff check --select S --ignore S608 src/`. Any finding fails the build. The one
ignored rule is S608 (string-built SQL), because this codebase binds every value
and builds every predicate from a constant fragment; `dutyloom.store.sql` is
where that discipline lives, and the ignore carries its reason in
`pyproject.toml`. The same rules run as part of the ordinary lint step, so a new
finding fails a local run before it reaches CI.

## When a plan and the write disagree

Every write offers `--dry-run`, and the plan runs the same call inside a savepoint. If a plan and
the write ever answer differently, the plan is wrong, not the write: it is the surface a broker
reads before deciding, and a plan that promises a refusal the write does not give (or the other way
round) costs somebody a phone call with a client.

The first thing to check is whether the plan is reading a second rule. `declaration lodge --dry-run`
reports `would_lodge`, which is the readiness checks and nothing else; a short quota is the warning
`quota_short`, because the lodge charges the part that fits inside the quota and the rest at the
heading's own rate. When a plan needs a fact the write also needs, the fact belongs in the domain
object both of them call, not in the plan.

The second thing to check is the money. `store.assessments_repo.REMAINING_CENTS` and
`ledger.balances.balance_for` are the two readers of what is left on a charge, and they have to
count the same rows: a write-off that was undone is not a write-off, and a restored one owes the
debt again.
