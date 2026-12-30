# Data, logging and what leaves the machine

## What is stored

Everything Dutyloom knows lives in one SQLite file: the schedule, programs,
quotas, traders, shipments, declarations, assessments, payments, bonds,
drawback claims, licences, settings and the audit trail. There is no external
service, no telemetry and no network call of any kind.

Personal data in the database is limited to what a customs declaration needs:
a trader's name, tax identifier and optional contact email, and the name of the
actor recorded on each write.

## Retention

The tool never deletes a declaration. Voiding records a reason and keeps the
row, because a customs record that can disappear is not a record. Backups are
files you own; rotate them yourself.

## Replaying a moment

`DUTYLOOM_NOW=2026-03-02T09:30:00+00:00` pins the instant the process believes it is. Every command
that asks the clock - what is late, what a month closes at, what a backup file is called - answers
from that instant instead of the machine's, so a month can be reproduced exactly as it looked on the
day. The value needs an explicit offset; without one the tool refuses rather than guessing a zone.
Leave it unset in normal use.

## Logging

Logging goes to stderr through structlog. `DUTYLOOM_LOG_LEVEL` sets the level;
`DUTYLOOM_JSON_LOGS=1` switches to one JSON object per line. Logs carry the
event name, the level and any bound context such as the actor. They never carry
money amounts in bulk, and they are not the audit trail: the audit trail is in
the database and is transactional.

## Exports

`dutyloom data export-*` writes CSV to a path you choose. Those files are outside
the database and outside its permissions; treat them as you would any other
financial extract.

## What leaves the machine

Nothing. Dutyloom makes no outbound connection, resolves no hostname and has no
dependency that phones home.
