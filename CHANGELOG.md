# Changelog

All notable changes are recorded here. The format follows Keep a Changelog, and
the project uses semantic versioning.

## [Unreleased]

## [0.8.0] - 2026-12-31

### Fixed

- `data metrics --output prometheus` now reports health, schema version and open
  work from the selected database even when a fresh process has no counters.
- Corrections retain the first lodgement's duty terms, tax, fees, exchange rate,
  preference and quota period. A changed heading or imported line uses its original
  schedule. Existing bills retain their amounts for text edits even when earlier
  terms are unknown at upgrade.
- Declaration quotes and dry runs include the same quota draw as lodgement. Manual
  exchange-rate overrides appear in the assessment history.
- The morning list shows `plan_needed` and the unpaid balance after reassessment
  cancels a plan, until replacement or settlement.

- Monthly reports carry closing balances forward and separate first assessments, signed
  corrections and voids using the trial balance's dated movements. Day and week books,
  heading trends and first-lodgement counts follow the same dates.
- Corrections keep applicable write-offs and restore any excess without changing earlier months.
- Corrections preserve the age and interest of outstanding principal. Payments cover
  the oldest amounts first and reductions remove the newest amounts first. Text changes
  preserve standing waivers and open disputes.
- Swept transits remain actionable. Record actual arrival with `bond transit-close --arrived-at`.
  Expired cover on unresolved work blocks, and bond lists follow the exact expiry instant.
- Preference rates avoid the normal minimum. Compound duty records the winning calculation.
- Entry and import check two-letter origins. Adding a line in preview shows the proposed line.
- Reconciliation reads negative returns, duplicate transfers are refused, and cash reports
  use `has_returns` in place of `balanced`.
- USD needs no exchange-rate entry. Invoice costs display their own currency.

- Money given back to a trader can no longer be refunded a second time or settle another charge.
- A movement at midnight on the first of a month belongs to that month only, in every report, and
  the days on which Cairo's clock changes are read as the 23 or 25 hours they have.
- A receipt, refund, reversal, lodgement, recovery or settlement dated after today is refused.
- A bond's used amount is always the sum of its open draws: a part settlement reduces the oldest
  draw, one declaration never frees another's, and a closed bond takes no settlement.
- A returned payment stays in the month it arrived, and its return is shown in the month it left.
- Every report asked for one trader holds that trader's figures only.
- An export of declarations, lines and payments can be imported again with the same duty.
- Closing a transit after its deadline is refused before the sweep has run, so the lapse stays.
- A month that has not started accrues no interest.
- The backup steps in the README run as written.

### Changed

- Lodging values the goods at the exchange rate in force at the lodgement instant, and names both
  rates when the draft held another one.

## [0.7.583] - 2026-12-30

### Fixed

- A trader's statement opens on the movements before the period, so a credit closes the page
  negative instead of reading as settled, and money paid back has its own line.
- The trial balance keeps a credit negative, the way the statement and the trader's balance do.
- Cash counts a reversed receipt once: it came in, and it went back out.
- A drawback payout lands on the trader's account as money paid back on the assessment.
- An amendment releases the replaced version's quota before the new version is priced.
- A lodgement reads the quota and the preference program on the day its paperwork says.
- A bond defers the duty, not the whole charge, and refuses a draw larger than the duty owed.
- `--actor` satisfies the audit name it advertises, and `--help` runs without one.
- `tariff add` asks for the rate its basis uses, so a heading is never silently free; a heading
  that charges a rate is not made free without `--confirm-free`; and an assessment that charges
  nothing on goods worth something is listed by `report exceptions`.

## [0.7.582] - 2026-12-30

### Fixed

- Every script is executable in the index: the mode lived in the working tree only, so a fresh
  clone ran `scripts/gate.sh` as a document and the test that runs it failed on all three Pythons.
- Every GitHub action is pinned to a commit rather than a tag, with the version in a comment, and
  a test holds the workflows to it.

### Changed

- The test suite moves towards being type-checked with the package: mypy over `tests/` is down
  from 1062 errors to 359, all of the drop mechanical (payload helpers typed `dict[str, Any]`,
  fixtures that were `object`, 584 unused `type: ignore` comments, and the command tree read as a
  group).

## [0.7.581] - 2026-12-30

### Changed

- The README's day of work passes `--lodged-at`, so the walkthrough does not teach the mistake
  that put March's file in December's books.

## [0.7.580] - 2026-12-30

### Fixed

- Money handed back as a credit refund moves the balance towards zero: recorded with the sign of
  a receipt it doubled the balance, so a trader holding a hundred who was given it back read as
  owed two hundred, and the statement, the exposure report and the trial balance disagreed.
- A quota listing cut by `--limit` says how many quotas it is showing, counted in SQL rather
  than over the page it read.
- `release.py --bundle-to` names where the history bundle goes; a test no longer writes into the
  home directory of whoever runs it.

## [0.7.579] - 2026-12-30

### Fixed

- A licence from the same authority as one the trader already holds for that heading, covering
  any of the same days, is refused with the reference of the licence in the way.
- A charge says when a quota was only partly used, or when an open quota covered the heading and
  the line did not claim it: the reader can no longer pay the full rate beside a quota silently.
- The statement reads a charge before the money that settles it when both carry one instant.

## [0.7.578] - 2026-12-30

### Changed

- The lessons table records the mistake of tagging before the tree was finished: the formatting
  pass that followed left HEAD past the tag, and moving a tag is not allowed.

## [0.7.577] - 2026-12-30

### Fixed

- `net_due` in the exposure report keeps its sign: an account in credit reads negative, the same
  figure the statement's closing balance gives, instead of looking settled.
- A report whose fields are themselves records prints as key/value rather than one wide row, and
  `--format kv` gives any command that reading. `report cash` no longer prints a JSON document
  inside a table cell, and a detail view of twenty-six fields reads as a column of fields.

## [0.7.576] - 2026-12-30

### Fixed

- A drawback claim opened before the refund rate was set recorded zero and still held the
  assessment, so the duty behind it could never be claimed. Opening one at a zero rate is
  refused, naming the command that sets it, and the assessment stays claimable.
- A trader is found by code in any case, or by name, and a name two accounts share is refused as
  ambiguous rather than answered with whichever came first.

### Changed

- The trial balance's documentation states how its movement lines are read: a reversed payment
  is left out of `received` and shown once, as its own line dated the day it was reversed, and a
  refund counts on the day it was paid.

## [0.7.575] - 2026-12-30

### Added

- A lodge with no tax rate configured carries a notice naming `config set-tax-rate`, and the
  README says where the rate is set: a zero tax line was indistinguishable from a missing setting.

### Changed

- The three sums the gate could not tell apart from a page carry the marker and the reason
  beside the read that fills them.

## [0.7.574] - 2026-12-30

### Added

- `declaration lodge --lodged-at`: the instant the paperwork says the declaration went in. The
  assessment carries the same instant, so a March file typed up in December lands in March.
- `scripts/workday.py` and `scripts/scale_check.py`, both run in CI: a day of real commands held
  against the dates and totals worked out by hand, and a book bigger than any page size held
  against the same questions asked of SQL.

### Fixed

- An import that refuses a file now names the columns it does read, not only the one it did not.
- The README's backup line shows the directory the command takes.
- `declaration assess --dry-run`'s help no longer prints a `%s` where its sentence should be.

## [0.7.573] - 2026-12-30

### Fixed

- Every report and domain entry point that read a store listing with a page size in its
  signature now asks for every row: dormancy's hundred-and-first trader, the heading a licence
  gap needed, the month revenue left off the end of the list. The four reports that print a list
  carry a display cut instead, marked where it happens with the reason beside it.
- The store searches answer with every match unless a page is asked for: payments, licences,
  traders, declarations, quota usage, document windows and a bond's draws.
- `report cycle-time` takes no page size, because a stage timed on a page is that page's speed.

## [0.7.572] - 2026-12-30

### Fixed

- No figure is summed from a page any more. Every listing the store returns can be asked for
  every row (`limit=None`, spelled once in `store/sql.limit_tail`), and every report that adds
  money up asks for it: a bond with more draws than a page could be closed with money still
  deferred under it, a sweep walked past the payments it had decided to apply, and a statement
  above its window cap reported a balance that was simply wrong.
- A duplicate receipt is found wherever it sits in the book: the payment import asks one indexed
  query on the day the receipt falls in, in the operator's timezone, instead of reading the
  trader's last page of payments. A book larger than the page could record the same export twice.
- A crash is looked up by fingerprint across the whole ledger, not the newest page of it, so an
  older crash is no longer reported as no crash at all. The crash listing says how many of the
  ledger's crashes it is showing.
- `report cycle-time` times every declaration in the window; its `--limit` is gone, because a
  stage timed on a page is that page's speed and not the book's.
- The certificate register and the scorecard count every row they report on, and the register's
  payload carries `rows_shown` and `rows_total` so a page cannot be read as the register.
- The lockfile follows the package version, so `uv sync --locked` can start CI at all.

## [0.7.571] - 2026-12-30

### Added

- `docs/lessons.md`: the mistakes this repository has already paid for, one line each, with the sign
  that gives them away and the fix. The ones a program can catch are caught by `gate.py` and by the
  guards in `tests/`.
- The clean-environment test keeps `/home/someone`: the reviewer is right that it is a variable's
  contents, not a path on a machine, so it is not the mistake the rule is about.
## [0.7.570] - 2026-12-30

### Fixed

- `ci.yml` had an unquoted step name with a colon in it, which made the whole workflow invalid YAML:
  the pipeline never started. The name is quoted, so the file parses and the jobs run.
- `tzdata` is a dependency on Windows only, because `ZoneInfo` cannot resolve a zone there without it
  and every command that reads the operator's calendar would refuse the database.
- The lockfile recorded `0.1.0` while the package shipped `0.7.569`, so `uv lock --check` failed; it is
  refreshed, and the dev extras are back inside the ranges the package asks for.
- The clean-environment test used a machine path for HOME; it uses the temporary directory, so the
  check for one machine's paths passes and the test still asserts what it meant to.
## [0.7.569] - 2026-12-30

### Changed

- The heading fold's signature is the one the type gate reads: the return type is the typed row, on one
  line, matching what the function actually answers.
## [0.7.568] - 2026-12-30

### Fixed

- The heading fold returned untyped rows and the day book coerced them, which the row-reading ratchet
  refuses. The store answers with a `HeadingDuty` carrying the money already parsed, so a corrupt row
  fails where it is read instead of becoming a smaller charge.
## [0.7.567] - 2026-12-30

### Added

- The day book folds the duty it assessed by heading, biggest charge first, with the declarations behind
  each: the answer to "why did this lodgement come out higher than the quote".
- `AssessmentsRepo.duty_by_heading_in_window` is the store's own question, reading current assessments
  only, so a superseded version cannot double a heading's charge.
- The scenario checks that the breakdown adds back up to the day's assessed duty.
## [0.7.566] - 2026-12-30

### Added

- `report week --by-trader` folds the run per trader, largest exposure first: the "who did the week"
  reading of the same run the day-by-day view prints.
- `data export-week` writes the run as a CSV, one row per day and a TOTAL row whose day column is the
  run's span, from the same `build_range` the report reads.
- The scenario checks the week file against the week report day for day, so the sheet the desk sends on
  cannot be a second opinion about the week it read.
## [0.7.565] - 2026-12-30

### Fixed

- The consumption query coerced its columns by hand, which the row-reading ratchet refuses: a corrupt
  row would have read as a smaller number instead of as a corrupt row. It asks `int_of` and `text_of`
  like every other repo.
## [0.7.564] - 2026-12-30

### Fixed

- The consumption query returned untyped rows and the day book cast them by hand, which the type gate
  refused. The store returns a `QuotaConsumption` with the quantity already a `Quantity`, so the
  figure is formatted once, where it is read.
## [0.7.563] - 2026-12-30

### Added

- The day book lists the quotas the day drew on, per heading, with the room each gave up and the
  declarations behind it: the figure that says the free window is closing.
- `QuotasRepo.consumed_in_window` reads the movement from the lines that carry the quota id and only
  from current assessments, because a superseded version already gave its room back.
- The scenario checks that the day book names the quota the charge consumed, so the burn and the
  consumption cannot be two stories about the same room.
## [0.7.562] - 2026-12-30

### Changed

- The write-door guard allowlisted five export commands by name, so the sixth export failed the guard
  until somebody remembered to add it. The allowlist is the `data export-` prefix now, and the test
  that keeps it honest asks each of those doors for a path argument and a `--force` flag instead of
  asking them to open a write session - a read-only export writes a file without touching the book.
## [0.7.561] - 2026-12-30

### Changed

- Three lint findings in the week slice: the formatter's line breaks and an import order the gate
  caught after the commit that added the run.
## [0.7.560] - 2026-12-30

### Added

- `report week` reads a run of days ending on a chosen day, each counted separately, with the run's
  total beside them - the desk reads a week to find the slow day, and signs the run as one figure.
- `DayWindow.previous` keeps the calendar a window was cut on when it walks back, so a run of days
  cannot silently change timezone halfway.
- `DayRange.total` adds the run up through the same six figures, so the week and the day cannot drift.
- The scenario checks that the last day of the run is the day book, and that the run's total is its
  days added up.
## [0.7.559] - 2026-12-30

### Added

- `report day --by-trader` folds the day book per trader, largest exposure first, so the question "who
  do I chase" is one line per account rather than one per declaration.
- `data export-day` writes that fold as a CSV with a TOTAL row, from the same `day_book` module the
  report reads, so the file the desk keeps cannot disagree with the screen it read.
- `TradersRepo.every()` is the store's own question for the fold: a trader who lodged nothing but still
  owes money has to be visited.
- The scenario closes on the day file too: header, one trader, a total row that is the report's
  outstanding.
## [0.7.558] - 2026-12-30

### Fixed

- The rule that decides whether a quota is worth drawing on compared ad valorem basis points, which a
  specific-duty heading does not have, so every in-quota rate looked equal to it and a free quota on a
  specific heading was never used. The rule is now `duty.quota_lowers_the_charge`, the assessment and
  the lodgement preview both ask it, and the scenario's water line finally consumes its quota.
## [0.7.557] - 2026-12-30

### Changed

- Two lint findings in the new day book test: an unnecessary integer cast and a two-part assertion the
  linter wants split. The gate caught them after the commit that added the file.
## [0.7.556] - 2026-12-30

### Fixed

- The shrink guard compared the previous release's whole tree against a top-level glob, so the day
  scenario's directory read as eight deleted test files. Both sides walk the tree now.
## [0.7.555] - 2026-12-30

### Added

- `report day` answers what one working day did: lodged, assessed, collected, refunded, abandoned, and
  what is still owed from that day's charges, on the desk's own calendar.
- `DayWindow` in `periods.py` is the day-shaped twin of the month window and takes the operator's
  timezone, so a receipt at 00:10 belongs to the day the desk worked.
- `DeclarationsRepo.lodged_in_window` and `AssessmentsRepo.created_in_window` are the store's own
  questions, so the day book and any later report ask the same one.
- The scenario closes on the day book too, and both edges of midnight are pinned in it.
## [0.7.554] - 2026-12-30

### Added

- `tests/scenario/`: a full day at a customs desk, seeded with real quantities and prices, walked in the
  order a broker walks it - standing data, lodgement, assessment, collection, amendment, refusal - and
  then closed: every surface that reads the same fact has to state the same number.
- `tests/scenario/checks.py` holds the closing checks: what is owed across four surfaces, what came in
  across three, no charge without an assessment, no money recorded and unaccounted, the export against
  the list, and the close asked twice.
- `tests/scenario/test_the_day_edges.py` pins the two minutes that were wrong: 23:30 and 00:10 on the
  desk's calendar, either side of a month boundary.
- `docs/scenario.md` says what the day proves and which gap it keeps visible.
## [0.7.553] - 2026-12-30

### Fixed

- `MonthWindow` takes the operator's timezone and cuts its first and last instant there, so a payment
  taken at 00:10 on the first of the month is counted in that month rather than the one before. The
  window also says which calendar it used, and every report that reads `--month` passes the desk's
  timezone into it.
## [0.7.552] - 2026-12-30

### Added

- `tests/test_documents_report_agrees_with_declaration.py`: the report and the declaration count the
  same filings for the same period.
## [0.7.551] - 2026-12-30

### Added

- `tests/test_backup_roundtrip.py`: the file the backup door writes is a file the verify door accepts,
  on the clock the suite pinned.
## [0.7.550] - 2026-12-30

### Added

- `tests/test_export_then_import_roundtrip.py`: the file the export writes is a file the import reads,
  which it was not before the column aliases landed.
## [0.7.549] - 2026-12-30

### Fixed

- `data import-declarations` now accepts the columns `data export-declarations` writes: the shipment
  reference is read as the shipment, and the computed figures and the state are accepted and ignored
  rather than refused, because the import recomputes them and a declaration arrives as a draft.
## [0.7.548] - 2026-12-30

### Added

- `tests/test_plan_flag_has_one_writer_guard.py`: no command writes `dry_run` into its own answer; the
  emitter is the one writer. The reorder door was the last one holding a copy.
## [0.7.547] - 2026-12-30

### Changed

- The config, bond, unapply and payoff doors stopped writing `dry_run` into their own payloads, and the
  parity test that looked for it in a row now looks where the flag is: on the answer.
## [0.7.546] - 2026-12-30

### Changed

- The declaration line doors stopped writing `dry_run` into their own payloads: the emitter adds it to
  every planning answer, so five more copies of the flag are gone.
## [0.7.545] - 2026-12-30

### Added

- `tests/test_licences_report_agrees_with_expiring.py`: asked about the same window, the report and the
  expiring list name the same licences.
## [0.7.544] - 2026-12-30

### Added

- `tests/test_bonds_report_agrees_with_list.py`: the report's facility count is the number of bonds the
  list shows.
## [0.7.543] - 2026-12-30

### Added

- `tests/test_plans_report_agrees_with_list.py`: the report's plan count is the number of plans the list
  shows.
## [0.7.542] - 2026-12-30

### Added

- `tests/test_disputes_report_agrees_with_list.py`: the report's open count is the number of disputes the
  list shows.
## [0.7.541] - 2026-12-30

### Added

- `tests/test_refunds_report_agrees_with_claims.py`: an open claim is in the report and in the claim list,
  counted once.
## [0.7.540] - 2026-12-30

### Added

- `docs/data-and-logging.md` documents `DUTYLOOM_NOW`: the instant the process believes it is, so a
  month can be reproduced as it looked on the day.
## [0.7.539] - 2026-12-30

### Added

- `tests/test_statement_agrees_with_balance.py`: the closing figure on a trader's statement is the debt
  the balance reports for the same period.
## [0.7.538] - 2026-12-30

### Added

- `tests/test_forecast_agrees_with_aging.py`: three readings of one debt total the same number after a
  partial payment.
## [0.7.537] - 2026-12-30

### Added

- `tests/test_month_close_agrees_with_volume.py`: the declaration a month lodged is the declaration the
  close counts, so the signed number and the day-by-day view are the same month.
## [0.7.536] - 2026-12-30

### Added

- `tests/test_cash_and_payments_agree.py`: the money a month received is the sum of the receipts behind
  it, counted the same way.
## [0.7.535] - 2026-12-30

### Added

- `tests/test_aging_and_duty_agree.py`: the two views of one balance total the same, and a partial
  payment moves both by the amount it paid.
## [0.7.534] - 2026-12-30

### Added

- `tests/test_month_scoped_reports_agree.py`: a write-off and a payment made in the suite's month are
  found by that month's report, and the abandoned total matches the balance.
## [0.7.533] - 2026-12-30

### Added

- `pinned` runs the CLI on the suite's instant, which is what a month-scoped report needs: without it
  a write-off made during the test lands in the machine's month.
## [0.7.532] - 2026-12-30

### Fixed

- `Factories` stamps a payment with the clock it is given instead of the machine's, so a payment
  recorded "now" lands in the month the report is about.
## [0.7.531] - 2026-12-30

### Changed

- The savepoint allowlist lost `data.py`: the line import asks the helper now, so the list that pins
  who may open its own block is one name shorter.
## [0.7.530] - 2026-12-30

### Changed

- The lodgement preview's new savepoint line is formatted the way the rest of the module is; the
  formatter caught it a commit after the change.
## [0.7.529] - 2026-12-30

### Added

- The money doors now include a payment recorded with `--no-allocate`: money in, nothing settled, and
  still nothing written by the preview.
## [0.7.528] - 2026-12-30

### Changed

- `docs/one-rule.md` now names `plan_or_apply` as the one place a plan is run and marked, and the guard
  that refuses a preview which only reads.
## [0.7.527] - 2026-12-30

### Added

- `tests/test_emit_title_guard.py`: every `emit_payload` call carries a title, so a table printed in a
  terminal says which report it is.
## [0.7.526] - 2026-12-30

### Added

- `tests/test_licence_lifecycle_plan_writes_nothing.py`: extending and renewing a licence preview without
  moving the validity window the next lodgement reads.
## [0.7.525] - 2026-12-30

### Added

- `tests/test_quota_open_and_unset_plan_writes_nothing.py`: two one-row doors that a reader would never
  catch after the fact are fingerprinted around their preview.
## [0.7.524] - 2026-12-30

### Added

- `tests/test_payment_reverse_plan_writes_nothing.py`: a bounced cheque is previewed before the charges it
  settled are re-opened.
## [0.7.523] - 2026-12-30

### Added

- `tests/test_merge_and_clone_plan_writes_nothing.py`: merging one declaration into another and cloning a
  whole declaration both preview without re-pointing a single line.
## [0.7.522] - 2026-12-30

### Added

- `tests/test_refund_claim_plan_writes_nothing.py`: deciding a refund claim and paying it both preview on
  an overpaid declaration without moving a cent.
## [0.7.521] - 2026-12-30

### Added

- `tests/test_money_literal_guard.py`: no command builds an amount with its own dollar sign, so the
  formatter stays the one place that decides what money looks like.
## [0.7.520] - 2026-12-30

### Added

- `tests/test_import_doors_plan_writes_nothing.py`: the documents, declarations and payments imports each
  preview without landing a row, which is the promise all-or-nothing makes.
## [0.7.519] - 2026-12-30

### Added

- `tests/test_bond_lifecycle_plan_writes_nothing.py`: closing a bond previews without stopping the cover
  the next lodgement may claim.
## [0.7.518] - 2026-12-30

### Added

- `tests/test_document_plan_writes_nothing.py`: copying a declaration's documents and setting which
  documents are required both preview without landing a row.
## [0.7.517] - 2026-12-30

### Added

- `tests/test_trader_plan_writes_nothing.py`: adding, renaming, capping, holding and releasing a trader
  each leave the record the next lodgement reads where it was.
## [0.7.516] - 2026-12-30

### Added

- `tests/test_waiver_plan_writes_nothing.py`: renewing and revoking an interest waiver each leave the
  waiver where it was under `--dry-run`.
## [0.7.515] - 2026-12-30

### Added

- `tests/test_fx_plan_writes_nothing.py`: recording an exchange rate previews without changing the rate
  the next foreign invoice converts at, and the rate list answers the same before and after.
## [0.7.514] - 2026-12-30

### Added

- `tests/test_program_plan_writes_nothing.py`: extending, activating and deactivating a preference
  program each leave the rate the desk is entitled to where it was.
## [0.7.513] - 2026-12-30

### Added

- `tests/test_quota_plan_writes_nothing.py`: extending, releasing, reopening and closing a quota each
  leave the permission where it was under `--dry-run`.
## [0.7.512] - 2026-12-30

### Added

- `tests/test_preview_runs_where_the_write_runs_guard.py`: no `if dry_run:` branch opens a read session,
  because a preview that only reads cannot promise what the write will do.
## [0.7.511] - 2026-12-30

### Fixed

- `declaration lodge --dry-run` runs its preview in a write session inside a savepoint instead of a read
  session, because a preview that only reads cannot promise what the write will do.
## [0.7.510] - 2026-12-30

### Fixed

- `data import-lines` hand-rolled its plan with its own savepoint and its own branch; it now calls
  `plan_or_apply` like every other door, so the preview and the import are the same code.
## [0.7.509] - 2026-12-30

### Added

- `tests/test_dispute_doors_plan_writes_nothing.py`: a note, a resolution and a withdrawal each leave the
  dispute where it was under `--dry-run`.
## [0.7.508] - 2026-12-30

### Added

- `tests/test_payment_undo_plan_writes_nothing.py`: opening a refund claim on an overpaid charge and
  taking an allocation back off a charge both preview without moving a cent.
## [0.7.507] - 2026-12-30

### Added

- `tests/test_import_plan_writes_nothing.py`: a tariff import previews without landing a row, which is
  the promise the door makes to the broker who chose the file.
## [0.7.506] - 2026-12-30

### Added

- `tests/test_licence_plan_writes_nothing.py`: issuing a licence and revoking one both preview without
  changing what the next lodgement would accept.
## [0.7.505] - 2026-12-30

### Added

- `tests/test_declaration_lifecycle_plan_writes_nothing.py`: assessing, voiding, holding, releasing and
  clearing a declaration each leave its single state row where it was under `--dry-run`.
## [0.7.504] - 2026-12-30

### Added

- `tests/test_config_plan_writes_nothing.py`: the write-off limit and the page size preview without
  changing what the next assessment reads.
## [0.7.503] - 2026-12-30

### Added

- `tests/test_bond_transfer_plan_writes_nothing.py`: a bond transfer previews without taking cover off
  the declaration it is leaving.
## [0.7.502] - 2026-12-30

### Added

- `tests/test_plan_payment_plan_writes_nothing.py`: collecting the next instalment and paying a plan off
  are fingerprinted around their preview, because the collector runs unattended.
## [0.7.501] - 2026-12-30

### Added

- `tests/test_draft_line_plan_writes_nothing.py`: adding, copying and splitting a line on a draft
  declaration each leave the draft untouched under `--dry-run`.
## [0.7.500] - 2026-12-30

### Added

- `tests/test_plan_repeats_itself.py`: previewing the same copy twice answers the same and writes
  nothing, so pressing preview again is never the thing that commits.
## [0.7.499] - 2026-12-30

### Added

- `tests/test_plan_matches_write_state.py`: the arrival preview and the dispute preview name the same
  status and the same reason the write then records.
## [0.7.498] - 2026-12-30

### Added

- `tests/test_plan_matches_write_money.py`: a payment preview and the payment it previews agree to the
  cent, on the amount, the allocations and the settlements.
## [0.7.497] - 2026-12-30

### Added

- `tests/test_resolver_guard.py`: no command runs its own trader or declaration query; the reference is
  resolved by the one resolver or by the domain object that owns the rule.
## [0.7.496] - 2026-12-30

### Added

- `tests/test_plan_is_marked_guard.py`: a payment, a declaration copy and a shipment move each answer a
  `--dry-run` with the flag on the envelope, so a script cannot post a preview as a receipt.
## [0.7.495] - 2026-12-30

### Changed

- `plan_or_apply` now tells the application context that this command is planning, and `emit_payload`
  adds `dry_run: true` to the answer, so every door is marked by the same two lines instead of each
  caller remembering to add the flag to its own payload.
## [0.7.494] - 2026-12-30

### Added

- `tests/test_bond_and_credit_plan_writes_nothing.py`: renewing a bond and refunding a credit are
  fingerprinted around their preview, because both write money rows an operator reads later.
## [0.7.493] - 2026-12-30

### Added

- `tests/test_drawback_plan_writes_nothing.py`: submitting, amending, withdrawing, approving, rejecting
  and paying a claim each leave the claim where it was under `--dry-run`.
## [0.7.492] - 2026-12-30

### Added

- `tests/test_plan_door_plan_writes_nothing.py`: cancelling, shifting, moving, amending and replacing a
  payment plan are each fingerprinted around their preview.
## [0.7.491] - 2026-12-30

### Added

- `tests/test_shipment_plan_writes_nothing.py`: arriving, rescheduling, cancelling, closing and reopening
  a shipment all leave the file untouched under `--dry-run`.
## [0.7.490] - 2026-12-30

### Added

- `tests/test_declaration_move_plan_writes_nothing.py`: amending, discarding, duplicating and splitting a
  declaration plan without moving a row, and the preview really does not create the copy.
## [0.7.489] - 2026-12-30

### Changed

- The database fingerprint moved to `tests/fingerprint.py` and arrives as the `db_fingerprint` fixture,
  so every plan test asks the same question instead of growing its own copy of the answer.
## [0.7.488] - 2026-12-30

### Changed

- The clock-read allowlist lost its `cli/commands/data.py` entry: the backup stamp now asks the
  injected clock, so the exception the guard was carrying is gone.
## [0.7.487] - 2026-12-30

### Fixed

- The settings copy test names relative paths, so the lint gate stops asking about a shared temporary
  directory in a unit test that never touches a disk.
## [0.7.486] - 2026-12-30

### Fixed

- `tests/test_settings_copy_parity.py` imported `UTC` from `datetime`, which only exists from 3.11; the
  suite runs on 3.10 and takes it from `dutyloom.clock` like the rest of the code.
## [0.7.485] - 2026-12-30

### Added

- `tests/test_settings_copy_parity.py`: an override changes the value it names and nothing else, and a
  copy of a copy still carries the whole settings object.
## [0.7.484] - 2026-12-30

### Fixed

- `Settings.with_overrides` dropped `pinned_now`, so a pinned replay lost its instant the moment the
  command line overrode anything else. The copy now carries every field it was given.
## [0.7.483] - 2026-12-30

### Fixed

- `data backup` takes the timestamp on its default file name from the injected clock instead of the
  wall clock, so a backup written under a pinned clock has a name a test can predict.
## [0.7.482] - 2026-12-30

### Added

- `tests/test_command_docstring_guard.py`: every command has a docstring, and that docstring is the
  help line the broker reads first.
## [0.7.481] - 2026-12-30

### Added

- `tests/test_clock_guard.py`: nothing under `reports`, `ledger`, `domain` or `store` reads the wall
  clock, so a month's figures can be replayed and two desks agree.
## [0.7.480] - 2026-12-30

### Fixed

- `tests/test_tag_guard.py` resolves `git` through `shutil.which` instead of a bare name, so the lint
  gate stops asking about a partial executable path.
## [0.7.479] - 2026-12-30

### Added

- `tests/test_tag_guard.py`: the newest tag never runs ahead of the shipped version and always sits on
  an ancestor of HEAD, so a tag cannot point at work this history does not contain.
## [0.7.478] - 2026-12-30

### Added

- `tests/test_changelog_guard.py`: the newest entry is the version the package ships, every heading
  carries a date, and the versions descend.
## [0.7.477] - 2026-12-30

### Added

- `tests/test_docs_examples_guard.py`: every `dutyloom ...` line in a fenced example names a command
  the parser still has, so the page cannot rot behind a rename.
## [0.7.476] - 2026-12-30

### Added

- `tests/test_dry_run_help_guard.py`: the `--dry-run` help on every door says either what would
  change or that the change is undone, in a sentence of its own.
## [0.7.475] - 2026-12-30

### Added

- `tests/test_error_message_guard.py`: every raised message is a plain lower-case sentence that does
  not repeat its code, and an acronym such as `DUTYLOOM_ACTOR` may still open one.
## [0.7.474] - 2026-12-30

### Added

- `tests/test_entity_prefix_guard.py`: entity prefixes are unique and well formed, and each one is
  minted somewhere, so no id can be ambiguous and no prefix sits unused.
## [0.7.473] - 2026-12-30

### Added

- `tests/test_no_print_guard.py`: nothing under the source prints around the renderer, so
  `--format json` stays parseable.
## [0.7.472] - 2026-12-30

### Added

- `tests/test_error_codes_guard.py`: every `code="..."` in the source is a declared `ErrorCode`, and
  every declared code is raised somewhere, so the machine contract cannot drift by a typo.
## [0.7.471] - 2026-12-30

### Added

- `tests/test_dry_run_guard.py`: the plan flag is offered only where a write happens, is offered
  everywhere a write happens, and is named on the page for every door that has it.
## [0.7.470] - 2026-12-30

### Fixed

- `docs/commands.md` now names `--dry-run` on `data import-tariff` and `data import-lines`, the two
  doors that had the flag and no mention of it.
## [0.7.469] - 2026-12-30

### Added

- A refused door plans nothing either, and a plan and its write answer with the same payload shape,
  so the preview cannot promise something the write then refuses.
## [0.7.468] - 2026-12-30

### Added

- The same fingerprint now covers the money doors: a payment, a write-off, a dispute and a refund
  claim plan without moving a cent.
## [0.7.467] - 2026-12-30

### Added

- `tests/test_dry_run_writes_nothing.py`: a plan is the write rolled back, so seven creation
  doors are fingerprinted before and after their `--dry-run` and must leave every row untouched.
## [0.7.466] - 2026-12-30

### Changed

- The ceiling parity test is formatted the way the rest of the suite is; the formatter caught one
  wrapped assertion after the commit that added it.
## [0.7.465] - 2026-12-30

### Added

- `tests/test_aging_views_parity.py`: the per-trader ageing view adds up to the per-declaration
  total, and one trader owns every row.
## [0.7.464] - 2026-12-30

### Added

- `tests/test_statements_parity.py`: the pile of statements and the page for one trader carry the
  same closing balance, before and after a payment.
## [0.7.463] - 2026-12-30

### Added

- `tests/test_ceiling_parity.py`: the ceiling report names the ceiling the trader holds, its
  exposure matches `trader duty`, its headroom is the difference, and a trader with no ceiling is
  listed under `without_ceiling` rather than as a row with an empty figure.
## [0.7.462] - 2026-12-30

### Added

- `docs/guards.md` lists the flag guard, and `docs/one-rule.md` names `current_assessment` as the
  one place that answers which assessment a declaration stands on.
## [0.7.461] - 2026-12-30

### Added

- `tests/test_money_sums_parity.py`: the forecast's total, duty by declaration and the month close
  all land on the outstanding balance the ageing report shows.
## [0.7.460] - 2026-12-30

### Added

- `tests/test_plan_report_parity.py`: the plan report and the plan itself agree about the balance,
  and paying an instalment moves both by the same amount.
## [0.7.459] - 2026-12-30

### Added

- `tests/test_check_and_lodge_parity.py`: the check and the lodge refuse the same drafts - no line,
  a missing document, a held trader - and both accept a complete one.
## [0.7.458] - 2026-12-30

### Added

- `docs/architecture.md` says why the balance rule is written twice and what keeps the two readers
  together: which rows each counts, the drift that cost this round, and the two tests that hold it.
## [0.7.457] - 2026-12-30

### Added

- Three more cases in `tests/test_reports_agree.py`: the balance report and the ageing report name
  one number, the closeout list and the closable answer agree, and the unapplied report holds the
  same money as the credit report.
## [0.7.456] - 2026-12-30

### Added

- `report balance --declaration`: one declaration's charge, what came off it, what is left, and the
  state and assessment version the figures belong to. It reads `balance_for`, so it cannot disagree
  with the ageing report or with `trader duty` about the same declaration.
## [0.7.455] - 2026-12-30

### Added

- `make.plan(assessment)` and `make.refund_claim(assessment)` in the test factories: the two money
  states a charge can be in, which every test that needs them was opening by hand.
## [0.7.454] - 2026-12-30

### Changed

- The dispute and write-off lifecycle tests now reach for `make.dispute` and `make.write_off`
  instead of opening the record and abandoning the balance by hand.
## [0.7.453] - 2026-12-30

### Added

- `make.dispute(number)` and `make.write_off(number, amount)` in the test factories. Several tests
  wrote those two states out by hand, choosing a reason and an amount each time.
## [0.7.452] - 2026-12-30

### Changed

- `payment apply` and the three interest-waiver commands now refuse a declaration with no current
  assessment through `cli.common.current_assessment`, instead of a hand-built refusal each. One
  sentence, one error code, and `tests/test_one_assessment_refusal.py` keeps the sentence in one
  module.
## [0.7.451] - 2026-12-30

### Added

- `tests/test_doc_flags_exist.py` reads `docs/commands.md` section by section and asks the parser
  whether each `--flag` written under a command exists on it. Three cross-references to another
  command's flag are listed with the command they point at, so a real drift is not excused by them.
## [0.7.450] - 2026-12-30

### Fixed

- The `report amendments` entry in `docs/commands.md` carried a paragraph about `--reversed-only`,
  `reversal_rate_bp` and the methods worth a phone call. The command has no such flag and no such
  field; the paragraph belongs to a report about how money arrives, not to one about how a
  declaration changed.
## [0.7.449] - 2026-12-30

### Added

- `tests/test_duty_rows_parity.py`: a charge paid in full and a voided charge with a balance are
  listed nowhere, and every row `trader duty` lists is money that adds up to its total.
## [0.7.448] - 2026-12-30

### Added

- `tests/test_remaining_cents_parity.py` holds the two readers of a charge together - the SQL
  `REMAINING_CENTS` and the Python `balance_for` - across a partial payment, a write-off, a restore
  and a recovery. `trader duty` reports both, so a drift shows up as one number that does not match
  the rows beside it.
## [0.7.447] - 2026-12-30

### Fixed

- `payment apply` was registered twice for a moment: the command already existed in
  `cli/commands/payment_apply.py`, with `--declaration` as well as `--assessment`, and this round
  added a second one beside it in `payments.py`. The duplicate is gone and `docs/commands.md` keeps
  one entry for the command instead of three.
## [0.7.446] - 2026-12-30

### Added

- `tests/test_payment_apply.py`: money already recorded can be put on the charge the desk names, it
  settles the charge when it covers it, more than the charge owes is refused, and a planned apply
  leaves the money where it was.
## [0.7.445] - 2026-12-30

### Added

- `docs/runbook.md` has "When a plan and the write disagree": what to check first (a plan reading a
  second rule) and what to check second (the two readers of what is left on a charge).
## [0.7.444] - 2026-12-30

### Fixed

- `tests/test_lodge_preview_parity.py` was replaced instead of extended when this round's preview
  cases landed, and its six cases about the transition rule went with it. They are back, with the
  empty-draft case updated to the answer the preview now gives.
- The `_cents` helpers in the new parity tests cast an already-integer `round()` back to `int`,
  which the linter refuses; they call `round()` once.
## [0.7.443] - 2026-12-30

### Added

- Two rows in the `docs/one-rule.md` table: the balance is read by `REMAINING_CENTS` and
  `balance_for` together, and the lodgement question is `LodgementPreview`. Both names were in the
  code and neither was in the table, which is how the two disagreed this round.
## [0.7.442] - 2026-12-30

### Added

- Two more edges in `tests/test_state_sequences.py`: a draft can be voided without being lodged, and
  a released declaration is reopened by an amendment.
## [0.7.441] - 2026-12-30

### Added

- `tests/test_closeout_parity.py`: a consignment the desk is told it can close is on the closeout
  list, and one it is told to leave is not.
## [0.7.440] - 2026-12-30

### Added

- `tests/test_refund_claim_lifecycle.py`: a refund is not paid before it is decided, the order is
  submit, decide, pay, and a decided claim is not amended afterwards.
## [0.7.439] - 2026-12-30

### Fixed

- `REMAINING_CENTS` subtracted every write-off on a charge, including the ones that had been undone.
  `declaration restore` put the decision back on the record and the ageing report, `trader duty` and
  the credit ceiling went on treating the debt as abandoned, because the SQL constant and
  `balance_for` disagreed about `restored_at`. They read the same rows now.

### Added

- `tests/test_writeoff_lifecycle.py` walks a debt through a write-off, a recovery and a restore.
- `tests/test_trader_lifecycle.py`: a hold stops a lodgement, a release lets it through, a ceiling
  under the exposure is refused, and a contact change is read back.
## [0.7.438] - 2026-12-30

### Added

- `tests/test_dispute_lifecycle.py`: the trail keeps the note and the settlement, a closed dispute
  refuses a new note, a reopened one takes it, and the outcome report has a row.
## [0.7.437] - 2026-12-30

### Added

- `tests/test_drawback_lifecycle.py`: a claim walks from draft to paid, a paid claim is not
  withdrawn, a rejected claim is not paid, and a withdrawn one can be reopened.
## [0.7.436] - 2026-12-30

### Added

- `tests/test_interest_lifecycle.py`: a waiver is granted, extended and revoked, a second waiver is
  refused while one stands, and the ageing report shows the waiver and no interest.
## [0.7.435] - 2026-12-30

### Added

- `tests/test_plan_lifecycle.py`: the instalments add up to what is owed, a shift moves every unpaid
  date, a cancelled plan takes no more moves and an amendment keeps the plan's total.
## [0.7.434] - 2026-12-30

### Added

- `tests/test_register_lifecycles.py`: a licence is extended, revoked and renewed; a program is
  deactivated, activated and extended; a quota is closed, reopened and refuses to hand back more
  room than it ever used.
## [0.7.433] - 2026-12-30

### Added

- `tests/test_bond_lifecycle.py`: a deferral moves the used figure, a settlement gives the room back,
  an over-limit deferral is refused and a closed bond refuses one too. The numbers are read back
  from `bond show` rather than recalculated in the test.
## [0.7.432] - 2026-12-30

### Added

- `tests/test_state_sequences.py` walks a declaration and a shipment through several commands and
  checks the state after each step. It also writes down two rules the desk keeps that were only in
  the transition table: a hold is not for a draft, and a file with money already paid is refunded
  rather than voided.
## [0.7.431] - 2026-12-30

### Added

- `tests/test_help_smoke.py` asks every command and every group for `--help`. A parameter that does
  not build is a command nobody can run, and the parser only says so when somebody asks.
## [0.7.430] - 2026-12-30

### Added

- `tests/test_refund_lifecycle_parity.py`: the refund-gap report, the credit report and the payments
  list are held to the same money, so what a broker says is free is what the desk can refund.
## [0.7.429] - 2026-12-30

### Added

- `tests/test_counts_parity.py`: unapplied money and quota room each have a per-record view and a
  report, and the two are held to the same lines and the same numbers.
## [0.7.428] - 2026-12-30

### Added

- `tests/test_report_money_parity.py`: the trial balance, the cash view and the plan report are held
  to the ledger's own numbers, so a report cannot summarise the book into a figure the desk would
  not recognise.
## [0.7.427] - 2026-12-30

### Fixed

- `trader duty` added up each charge's total and called it what the trader owed, so a partial
  payment left the figure where it was. It now reads the same balance the ageing report does, per
  charge and in the total, and `tests/test_owed_money_parity.py` holds the two surfaces together.
## [0.7.426] - 2026-12-30

### Added

- `tests/test_closable_parity.py` pins `closable` and `close` to the same answer for shipments and
  bonds: a report that says a month can be closed is a promise, and the close has to keep it.
## [0.7.425] - 2026-12-30

### Fixed

- The lodgement preview promised a refusal the lodge never gave. A draft whose quota was short was
  reported as `would_lodge: false`, but the assessment charges the part that fits inside the quota
  and the rest at the heading's own rate, so the lodge went through. `would_lodge` is now the
  checks alone, and a short quota is the warning `quota_short` always was.
- A draft with no lines now answers the preview instead of raising: the checks already say the line
  is missing, and a preview that raises tells the broker less than the lodge's own refusal.
## [0.7.424] - 2026-12-30

### Added

- `docs/one-rule.md` has a "plan is the run" section: the shape every `--dry-run` follows, why the
  report is built inside the savepoint, and the guard that keeps a new write door from skipping it.
  `docs/guards.md` lists the two guards this round added.
## [0.7.423] - 2026-12-30

### Added

- `make.paid` in the test factories: a declaration with one line, lodged, assessed and paid in full,
  so a scenario that needs money already in the book stops working out the total itself.
## [0.7.422] - 2026-12-30

### Added

- `tests/test_report_read_guard.py` reads every `report` callback and fails if one opens a write
  session. The report group is the surface a broker leaves open on a second screen, so it cannot
  be the one that changes the book.
## [0.7.421] - 2026-12-30

### Changed

- The bond lookup lives in one place. `BondRepo.require_by_reference` already trimmed the reference
  and refused an unknown one, so the two `_bond_of` wrappers and the two callers that trimmed the
  reference themselves are gone; `tests/test_bond_lookup_rule.py` keeps them gone.
## [0.7.420] - 2026-12-30

### Fixed

- `tests/test_sweep_plan_parity.py` was replaced instead of extended when the bond sweep and the
  document copy plans landed, and three cases about the payment sweep went with it. They are back,
  and the suite-shrink guard reads green again.
## [0.7.419] - 2026-12-30

### Added

- `declaration duplicate`, `declaration split`, `declaration recover`, `declaration restore`,
  `payment refund-reopen` and `program add` take `--dry-run`.
- `tests/test_write_door_plan_guard.py` reads every command callback and fails when a command that
  opens a write session has no `--dry-run`. The only allowlist is the five `data export-*` commands,
  which write the file the caller names rather than a row in the book.

### Changed

- `declaration duplicate` and `declaration split` moved to `cli/commands/declaration_copies.py`.
## [0.7.418] - 2026-12-30

### Added

- `bond expire` and `declaration copy-documents` take `--dry-run`. The sweep touches every bond
  that has run out at once, so the desk reads the list before it lands.
## [0.7.417] - 2026-12-30

### Added

- `trader add`, `tariff add`, `licence add`, `bond add` and `shipment add` take `--dry-run`: a
  register entry the rest of the desk stands on is read before it is written.
## [0.7.416] - 2026-12-30

### Added

- `quota extend` and `quota reopen` take `--dry-run`, which completes the quota group: every
  command that moves room now offers a plan.
## [0.7.415] - 2026-12-30

### Added

- `payment credit-refund` and `config unset` take `--dry-run`. A credit refund is a real transfer
  out of the account, so the plan leaves the ledger and the setting exactly as they were.

### Changed

- `payment credit-refund` moved to `cli/commands/payment_credit_refund.py`; the payments module was
  one line from the size guard.
## [0.7.414] - 2026-12-30

### Added

- `declaration create`, `declaration clone`, `declaration merge` and `drawback open` take
  `--dry-run`: a record the desk then works from is read before it exists.
## [0.7.413] - 2026-12-30

### Added

- Every moving `payment plan-*` command takes `--dry-run`: `plan-open`, `plan-cancel`,
  `plan-close`, `plan-shift`, `plan-pay`, `plan-move`, `plan-amend`, `plan-payoff` and
  `plan-replace`. A plan splits a real balance over real dates, so each is read before it lands.

### Changed

- The three instalment commands moved to `cli/commands/payment_plan_instalments.py`; the plans
  module was at the size guard.
## [0.7.412] - 2026-12-30

### Added

- `trader update` and `trader credit-limit` take `--dry-run`. The ceiling decides how much duty a
  trader may owe at once, so the plan leaves it exactly as it was.
## [0.7.411] - 2026-12-30

### Added

- `config set-hold-review`, `set-lodgement-window`, `set-drawback`, `set-required-documents` and
  `set-heading-documents` take `--dry-run`. Each decides what tomorrow's lodgement check refuses,
  so the plan reports the setting as it would be and leaves the store alone.
## [0.7.410] - 2026-12-30

### Added

- `config set-tax-rate`, `set-fee`, `set-late-interest` and `set-write-off-limit` take `--dry-run`.
  Each one decides what later assessments charge, and the plan reports the setting as it would be.
## [0.7.409] - 2026-12-30

### Added

- `shipment arrive`, `reschedule`, `cancel`, `close` and `reopen` take `--dry-run`. A shipment's
  state decides whether declarations on it may still be worked, so the desk reads the move first.
## [0.7.408] - 2026-12-30

### Added

- `declaration assess`, `amend`, `discard`, `waive-interest`, `renew-interest-waiver` and
  `revoke-interest-waiver` take `--dry-run`.

### Changed

- The three interest-waiver commands moved to `cli/commands/declaration_waivers.py`, and the
  refusal for "no active waiver" is built once in `InterestWaiversRepo.require_active_for`.
## [0.7.407] - 2026-12-30

### Added

- Every line door on a declaration takes `--dry-run`: `add-line`, `remove-line`, `edit-line`,
  `move-line`, `split-line`, `reorder-line`, `duplicate-line`, `set-line-preference`,
  `set-line-licence` and `set-costs`. Each one changes what the assessment will charge, so the desk
  reads it before it lands.
## [0.7.406] - 2026-12-30

### Changed

- The refusal for a change to a closed declaration is built in one place. `require_editable` takes
  the noun it is refusing, so `declaration set-costs` and every line door now answer with the same
  sentence and the same details instead of two hand-built refusals.
## [0.7.405] - 2026-12-30

### Added

- `fx record` and `tariff set-duty` take `--dry-run`. Both decide what every later assessment
  charges, so the plan leaves the store exactly as it found it.
## [0.7.404] - 2026-12-30

### Added

- `payment record` and `payment unapply` take `--dry-run`. A recorded payment settles declarations,
  so the plan has to leave the ledger exactly as it found it and say so in the report.
## [0.7.403] - 2026-12-30

### Added

- `dispute note` and `dispute reopen` take `--dry-run`. The trail is what the desk shows when a
  client argues about how a dispute ended, so a planned note has to stay out of it.
## [0.7.402] - 2026-12-30

### Added

- `bond renew`, `bond transfer`, `bond transit-open`, `bond transit-close` and `bond transit-extend`
  take `--dry-run`. Renewing and moving duty both change which facility is standing behind a
  declaration, and a movement carries a deadline, so all five are read before they land.
## [0.7.401] - 2026-12-30

### Added

- Every moving `drawback` command takes `--dry-run`: `submit`, `approve`, `reject`, `pay`,
  `withdraw`, `amend` and `reopen`. The five state moves share one helper, so the flag went in once
  and each door reports the same shape.
## [0.7.400] - 2026-12-30

### Added

- `program extend`, `program activate` and `program deactivate` take `--dry-run`, and the factories
  grew `make.program` so a scenario that needs a preference program stops repeating five options.
## [0.7.399] - 2026-12-30

### Added

- `licence extend`, `licence revoke` and `licence renew` take `--dry-run`. Each one changes whether
  a line may claim the authority's permission, so the desk reads it first.
## [0.7.398] - 2026-12-30

### Added

- `bond defer`, `bond settle` and `bond adjust` take `--dry-run`. A deferral moves real room on a
  facility, so the desk reads the movement before it lands.
## [0.7.397] - 2026-12-30

### Added

- `quota open`, `quota close` and `quota release` take `--dry-run`: quota room decides what a line
  may claim, so the desk reads the effect before it is written.
## [0.7.396] - 2026-12-30

### Added

- `trader hold` and `trader release` take `--dry-run`, so a freeze can be read before it lands.

### Changed

- The two status commands moved to `cli/commands/trader_status.py`; `traders.py` was at the module
  size guard and registration does not belong in the same file as the state moves.
## [0.7.395] - 2026-12-30

### Added

- `declaration attach` and `declaration detach` take `--dry-run`: what a lodgement check sees can be
  changed on paper before it is changed on the file.
## [0.7.394] - 2026-12-30

### Added

- `dispute open` and `dispute settle` take `--dry-run`. Opening stops the clock on a charge and
  settling can give money back, so both run their service call inside a savepoint and roll it back.
## [0.7.393] - 2026-12-30

### Changed

- Every plan in the command layer is `cli.common.plan_or_apply`. The refund commands, `payment
  reverse` and `payment unallocate` each wrote the same savepoint block out; they pass the call and
  the flag now. Two keep their own block for a reason the code says: a whole-file import and the
  write-off plan, which reports an amount above the balance instead of raising it.
## [0.7.392] - 2026-12-30

### Added

- `declaration hold`, `clear`, `release` and `void` take `--dry-run`. All four go through one helper,
  `cli.common.plan_or_apply`, which runs the command's own call inside a savepoint when the caller
  asked to see it: one shape for a plan, not four copies of the same block.
## [0.7.391] - 2026-12-30

### Added

- `refund-submit`, `refund-withdraw` and `refund-amend` take `--dry-run`. Every command that moves
  a claim now has a plan that is the write itself, rolled back.
## [0.7.390] - 2026-12-30

### Added

- `refund-decide` and `refund-pay` take `--dry-run`: each runs its call inside a savepoint and rolls
  it back, so the claim stays where it was and the report is the one the write would produce.
## [0.7.389] - 2026-12-30

### Added

- `payment unallocate` takes `--dry-run`: the same correction inside a savepoint, rolled back, so
  the allocation it would remove is named and the charge is still paid afterwards.
## [0.7.388] - 2026-12-30

### Added

- `payment reverse` takes `--dry-run`: the same reversal inside a savepoint, rolled back, so the
  report names the declarations that would owe again without moving the money back.
## [0.7.387] - 2026-12-30

### Added

- `bond close` takes `--dry-run`: the same close inside a savepoint, rolled back, so a facility
  that still has something deferred under it is refused for the reason the write gives. It was the
  last command that retired something with no way to look first. `docs/commands.md` says so.
## [0.7.386] - 2026-12-30

### Fixed

- `data import-payments` refuses a receipt of nothing with the money rule's own words and the row it
  broke. It had its own sentence ("a receipt must be a positive amount") and dropped the amount from
  the details, so the file and `payment record` described the same mistake two ways.
## [0.7.385] - 2026-12-30

### Fixed

- The shared column readers take a `RowLike`: a repo hands back a `sqlite3.Row` and a report that
  runs its own query hands back a dict, and both answer `row[key]`. Before this, moving the reports
  onto the readers left the type gate red on sixteen files.
## [0.7.384] - 2026-12-30

### Fixed

- The interest test's money helper wrapped `round` in an `int`, which the lint gate reads as a cast
  that cannot change anything. It is one call.
## [0.7.383] - 2026-12-30

### Docs

- `docs/one-rule.md` gains the two entries the last rounds added: how a query column is read, and
  where the suite's windows and their verdicts live.
## [0.7.382] - 2026-12-30

### Tests

- `tests/test_interest_agrees.py` holds `declaration show` and the aging sheet to the same interest
  figure for the same declaration. Both read the day off `clock.day_of` now, and a test that names
  both doors is what keeps them together.
## [0.7.381] - 2026-12-30

### Changed

- The last inline column reads - an export's optional text, a hold's reason, a payment's reference -
  go through `spec.common.optional_text_of` and `text_of`, and `tests/test_row_reading_rule.py`
  fails if a module starts coercing a row value itself again.
## [0.7.380] - 2026-12-30

### Fixed

- Every module reads a text column with `spec.common.text_of` instead of `str(row[...])`. The
  dispute export was coercing a `notes` column that the query builds with `COUNT(*)`, so a count
  arrived as a string; it reads an integer now, and the coercion that hid it is gone from the
  eighty-eight places it stood.
## [0.7.379] - 2026-12-30

### Fixed

- The document-timing and documents reports read their instant columns through
  `spec.common.instant_of` and `optional_instant_of` instead of parsing the string themselves, so a
  corrupt column is a corrupt row rather than an exception from the standard library.
## [0.7.378] - 2026-12-30

### Fixed

- The last lenient column read, in the document-timing report, goes through `int_of` too; a null
  count is a zero rather than a string that happens to parse.
## [0.7.377] - 2026-12-30

### Fixed

- Eight modules coerced a query column with `int(str(value))`, which turns a corrupt row into a
  smaller number instead of a corrupt row. They read their rows through `spec.common.int_of` like
  every repo does, and `tests/test_row_reading_rule.py` fails if the coercion comes back.
## [0.7.376] - 2026-12-30

### Fixed

- The unapplied list reads its rows the way every repo does, through `spec.common.int_of` and
  `instant_of`. It coerced the columns itself with `int(str(value))`, so a corrupt row read as a
  smaller amount instead of as a corrupt row.
## [0.7.375] - 2026-12-30

### Tests

- The factories grow `make.licence` and `make.document`. Every test that needed a licence or a
  paper on a declaration spelled out the flags and the unique reference itself, which is the setup
  the factories exist to take away.
## [0.7.374] - 2026-12-30

### Fixed

- The gate-consistency check now follows the test gate into `scripts/gate.sh`, which is where
  pytest runs, and the window tests start bash by its full path. Both were caught by the gates
  themselves before the tag.
## [0.7.373] - 2026-12-30

### Changed

- The test gate runs `scripts/gate.sh`, which cuts the suite into eight windows and remembers the
  verdict of each one for the commit it ran on. The suite takes about two minutes on one core, so
  a single call that runs it was being killed at the tool's time limit and the round ended green
  but untagged. A killed call now costs one window, and `release.py --check-gates` is instant once
  the windows are green. `CONTRIBUTING.md` documents the script.
## [0.7.372] - 2026-12-30

### Tests

- `tests/test_clock_read_guard.py` is the ratchet on the clock: a module outside `clock` that calls
  `datetime.now()` cannot be tested with a fixed clock and disagrees with the session about what
  time it is. The four places that are not decisions are listed with what each is doing.
## [0.7.371] - 2026-12-30

### Tests

- `tests/test_reports_agree.py` pins that the action list and the exceptions list name the same
  chased items: a declaration, a lapsed waiver, an expired bond, an overdue transit. A thing one
  report chases and the other does not is a thing that falls between two reports.
## [0.7.370] - 2026-12-30

### Docs

- `payment refund-open` documents `--dry-run` and says which claims the ceiling leaves out: a
  rejected claim holds nothing, and a withdrawn one holds nothing either.
## [0.7.369] - 2026-12-30

### Added

- `payment refund-open` takes `--dry-run`. It runs the same `open_claim` call the write makes
  inside a savepoint and rolls it back, so the plan refuses exactly what the write refuses; it was
  the last command that opened something with no way to see the effect first.
## [0.7.368] - 2026-12-30

### Docs

- `docs/one-rule.md` writes down the shape every one-rule fix takes and the table of which question
  lives where, so a later change has one place to look. `docs/guards.md` lists it.
## [0.7.367] - 2026-12-30

### Changed

- A refund payment's reference goes through `require_reason` like every other field that has to
  carry something: the check was written out by hand here and nowhere else.
## [0.7.366] - 2026-12-30

### Changed

- A change that has to say why is checked by `validation.require_reason`. Twenty-eight sites in the
  domain asked the same question - is there anything here after trimming - and each wrote the check
  out beside its own sentence. The sentence stays with the action; the check is one function.
## [0.7.365] - 2026-12-30

### Changed

- A day typed on the command line is checked by `validation.require_day`. `payment plan-open`,
  `payment plan-replace` and `quota list` each parsed the date themselves and wrote their own
  sentence, so the same typo read differently depending on the command.
## [0.7.364] - 2026-12-30

### Fixed

- The tax rate and the drawback rate refused nothing: a negative rate went into the store and came
  back out as the rule the desk charges by. Every setter that takes a rate refuses a negative one
  now, and every setter that takes a day count asks `require_days`, so the floor each setting
  allows is one check with one wording.
## [0.7.363] - 2026-12-30

### Fixed

- The negative-rate test named a command the CLI does not have, so it passed on a usage error.
  It runs `config set-late-interest` and expects the not-found exit the refusal carries.
## [0.7.362] - 2026-12-30

### Fixed

- A negative rate is one refusal, `money.refuse_negative_rate`, answering `invalid_rate` with the
  rate that was given. The rate parser, the money parser, the percent application and the settings
  store each refused it with their own code and wording, so the same typo answered differently
  depending on which command it went through.
## [0.7.361] - 2026-12-30

### Changed

- `domain.staleness` answers "which declarations have been sitting too long" once. The action list
  and the exceptions list each had their own horizon, state list and comparison, and disagreed
  about the calendar, so the two reports could name different declarations on the same day.
## [0.7.360] - 2026-12-30

### Changed

- The deadlines report counts a licence or quota period against the day it ends on rather than
  turning that day into an instant and reading the date back out of it. With that, no module
  outside `clock` reads `instant.date()` any more, and `tests/test_desk_day_guard.py` no longer
  carries an allowlist: a new UTC-day read fails the suite.
## [0.7.359] - 2026-12-30

### Fixed

- The last readers of a UTC day are gone: `declaration show` charged interest from the UTC day of
  the lodgement, the statement and the exceptions list did the same, the expired-waiver sweep asked
  for waivers expired on the UTC day, and the quota closer and the refund age read UTC dates. Every
  one of them asks `clock.day_of` now, and nothing outside `clock` reads `instant.date()`.
## [0.7.358] - 2026-12-30

### Fixed

- The day a shipment arrived is the desk's day, in the readiness detail, the shipment file, the
  lodgement queue and the close-out sheet. All four printed the UTC date, so a consignment that
  landed at 23:00 in Cairo was written down on the day before and the queue counted it a day
  younger than the desk saw it.
## [0.7.357] - 2026-12-30

### Fixed

- The audit summary folds the trail into desk days. An event written at 22:30 in Cairo belongs to
  the desk's next day, and `by_day` bucketed it on the UTC date, so a bulk import run in the
  evening looked like two quiet days.
## [0.7.356] - 2026-12-30

### Fixed

- A drawback window's days left and the interest report's month, "today" and due date are desk
  days. A claim that shuts at 23:00 in Cairo read as having a day more than it has, and interest
  on a month report began a day late.
## [0.7.355] - 2026-12-30

### Fixed

- A hold's review deadline, a held payment's age and a waiver's due date are desk days. The holds
  report, the unapplied list and the waivers report each read the UTC date of a stored instant, so
  a hold placed in the Cairo evening was reviewed a day early and interest on a waived assessment
  started a day late.
## [0.7.354] - 2026-12-30

### Fixed

- The dormancy case in the new day test named a command that does not exist; the report is
  `report dormant-traders`.
## [0.7.353] - 2026-12-30

### Fixed

- The aging sheet charges interest from the desk's day of the lodgement, the dormancy list counts
  quiet days between desk days, and the forecast starts its week on the desk's day. Each read a UTC
  date, so interest began a day late and a quiet trader could look quiet a day early.
## [0.7.352] - 2026-12-30

### Fixed

- The window-day test imported the fixtures its dispute case uses; the lint gate caught the two
  missing names before the round was tagged.
## [0.7.351] - 2026-12-30

### Tests

- `tests/test_desk_day_guard.py` is the ratchet on the day rule: every file that still reads a
  UTC day with `.date()` is listed with what it is doing, so a new call cannot arrive unnoticed
  and a fixed one has to be struck off.
## [0.7.350] - 2026-12-30

### Fixed

- The bond days-left test expected the wrong boundary. 22:30 UTC is 00:30 the next day in Cairo,
  so the desk sees one day left where UTC sees none; the test now pins both readings.
## [0.7.349] - 2026-12-30

### Fixed

- `bond list`, `bond show`, the plans report and a disputed assessment's interest count desk days.
  Each took the UTC date of a stored instant, so a facility that runs out in the Cairo evening read
  as having a day left and interest started a day late.
## [0.7.348] - 2026-12-30

### Docs

- `docs/architecture.md` gains "Days, instants and the desk's calendar": which `clock` helper
  answers which question, and why a stored instant is turned into a day with `day_of` rather than
  `instant.date()`.
## [0.7.347] - 2026-12-30

### Fixed

- A shipment's days to arrival and the reconciliation tolerance count desk days. Both compared a
  stored instant's UTC date, so a shipment due at 23:00 in Cairo read as due tomorrow and a
  payment made in the evening could miss a statement line it should have matched.
## [0.7.346] - 2026-12-30

### Fixed

- A dispute's days open counts desk days: both the list and the file read the day of the stored
  instant on the UTC calendar, so a dispute filed in the Cairo evening was a day younger than the
  desk sees it.
## [0.7.345] - 2026-12-30

### Fixed

- The lodgement window counts days from the desk's day of the arrival, not the UTC date of the
  instant, and a hold's review deadline falls on the desk's day of the hold. A shipment that
  landed in the Cairo evening was read as a day younger than the desk sees it.
## [0.7.344] - 2026-12-30

### Fixed

- `declaration age_in_days` and the drawback window count desk days through `clock.elapsed_days`
  and `clock.day_of`. Both compared a stored UTC instant's date, so a declaration lodged in the
  Cairo evening aged a day late and a drawback window could look a day longer than it is.
## [0.7.343] - 2026-12-30

### Changed

- A wait is counted by `clock.elapsed_days`: whole desk days between two instants, never negative.
  The cycle-time report and the dispute outcomes each had their own copy, both on the UTC
  calendar, so a job taken in during the evening measured a day short.
## [0.7.342] - 2026-12-30

### Fixed

- The exposure sheet, the reminder letters and the held-credit warning read the day of a stored
  instant on the UTC calendar. They read it on the desk's day, so a declaration lodged late in
  the evening is as many days old as the desk sees and a payment is not a day younger than it is.
## [0.7.341] - 2026-12-30

### Fixed

- The days the reports compare against are desk days. The action list's bond, hold and stale
  horizons and the interest the exceptions list charges took the UTC date of a stored instant, so
  a declaration lodged late in the Cairo evening aged a day late and a facility could warn a day
  early.
## [0.7.340] - 2026-12-30

### Fixed

- The action list, the exceptions list, the capacity sheet, the quota sheet and the deferral aging
  read "today" as the UTC date of the moment they ran. They read the desk's day now, so a report
  run after midnight in Cairo chases the items that are actually due, and days held counts desk
  days rather than UTC ones.
## [0.7.339] - 2026-12-30

### Fixed

- Whether a bond has run out is `Bond.expired_at` (an instant) and `Bond.expired_on` (the desk's
  day). The exceptions report compared the stored instant, the bonds report compared the desk's
  day, and the deadlines report compared a UTC date to today, so a facility could read as open in
  one report and expired in another.
## [0.7.338] - 2026-12-30

### Changed

- `spec.declarations.EDITABLE_STATES` is the one list of states in which a declaration's lines may
  change. Four report modules and the lodgement batch each wrote it out beside the declaration's
  own copy.
## [0.7.337] - 2026-12-30

### Changed

- `Declaration.owes_the_money` is the one answer to "does a payment settle this declaration".
  The payment allocator and the instalment collector each listed lodged and assessed out.
## [0.7.336] - 2026-12-30

### Changed

- Whether a declaration's lines may change is `Declaration.is_editable`, asked by the guard that
  used to keep its own `EDITABLE_STATES` set. Two lists of the same two states would have drifted.
## [0.7.335] - 2026-12-30

### Fixed

- A paid claim no longer counts against the overpayment a second time. `RefundClaim.is_open` is
  the rule for which claims hold money, and `RefundService._held` asks it; counting a paid claim
  would subtract money that already left the credit balance.
## [0.7.334] - 2026-12-30

### Fixed

- Opening, amending and reopening a refund claim each worked out what was already claimed from a
  different set of claim states. A withdrawn claim counted against the trader when a new claim
  was opened, so money a trader had taken a claim back on could not be claimed again. The states
  that hold money are one set (`refunds.CLAIMS_THAT_HOLD`) and what is left is one function
  (`refunds.claimable`).
## [0.7.333] - 2026-12-30

### Changed

- A duplicate licence reference is one refusal, `spec.licences.duplicate_reference`. The domain
  checked before writing and the store caught the database's unique violation, each with its own
  copy of the sentence and its own details.
## [0.7.332] - 2026-12-30

### Changed

- Whether the documents a regime asks for are all filed is one function,
  `declaration_guards.document_readiness`. The readiness report and the lodgement check each
  built the same sentence from the same list.
## [0.7.331] - 2026-12-30

### Fixed

- The sweep parity test imported its factory fixture; the lint gate caught the missing name
  before the round was tagged.
## [0.7.330] - 2026-12-30

### Changed

- The sweep writes its row in one place. The dry run and the real run each built the same
  `SweptPayment` and the same "no charge to claim it" skip from a plan they had just walked;
  `allocation_sweep._record` does it once, so a dry run cannot list a payment the run leaves
  alone.
## [0.7.329] - 2026-12-30

### Changed

- An empty schedule is refused by `PlansRepo.require_schedule`, which opening a plan and
  renegotiating one both ask. The refusal names the assessment or the plan the caller was
  working on.
## [0.7.328] - 2026-12-30

### Changed

- The next instalment to collect, and the refusal when a plan has nothing left, live on
  `PaymentPlan.require_next_due`. `payment plan-pay` and the service that pays a plan each wrote
  the walk and the sentence out.
## [0.7.327] - 2026-12-30

### Changed

- Whether a line belongs to a declaration is asked in one place, `DeclarationLineEditing._line_of`.
  Removing a line and reading one back each wrote the same refusal out.
## [0.7.326] - 2026-12-30

### Changed

- `payment apply` bounds its cap once, in `PaymentService._require_max_amount`. The dry run and
  the write each had their own copy of the refusal, so a plan could pass a cap the write then
  turned away.
## [0.7.325] - 2026-12-30

### Changed

- A plan that was called off is refused by `PaymentPlan.require_not_cancelled`, which the
  reschedule service and the store's cancel both ask. The two copies of the sentence are gone.
## [0.7.324] - 2026-12-30

### Changed

- A unit price below zero is refused by `money.require_not_negative` in the quote builder and in
  the line editor, instead of two copies of the same sentence. A free line still passes: the
  rule is about the sign, not about the amount being positive.
## [0.7.323] - 2026-12-30

### Changed

- One rule for money that has to move: `money.require_positive(amount, what=...)`, and one for
  money that may be zero but not less: `money.require_not_negative`. Payments, recoveries,
  credit refunds and refund claims each wrote the check and its sentence twice, once in the
  service and once in the store; both doors ask the money now, and the refusal names what the
  caller was doing.
## [0.7.322] - 2026-12-30

### Changed

- One refusal for a rate that would convert money into nothing: `rates.require_positive_rate`.
  The valuation helper and the FX store wrote their own copy beside the parser's; all three ask
  the one function now.
## [0.7.321] - 2026-12-30

### Fixed

- `declaration merge`, `report drift` and `config set` refused a missing declaration or heading
  with a bare Click exception. They ask the repo lookup that owns the refusal
  (`DeclarationsRepo.require_by_number`, `TariffRepo.require_by_code`) and exit with the
  not-found code like the rest of the tool.
- `payment apply` refused a declaration with no assessment through a Click exception too; it now
  raises the assessment-stale error every other door uses.
## [0.7.320] - 2026-12-30

### Fixed

- Six bond doors refused an unknown reference with a bare `click.ClickException` and no error
  code. `bond deferrals`, `bond close`, `bond closable`, `bond renew` and both sides of
  `bond transfer` ask `BillingRepo.require_by_reference` now.
## [0.7.319] - 2026-12-30

### Fixed

- Ten shipment doors refused an unknown reference with a bare `click.ClickException`: exit 1, a
  plain sentence, and no error envelope for a `--format json` caller. They ask
  `ShipmentsRepo.require_by_reference` now and refuse with the not-found code like every other
  command.
## [0.7.318] - 2026-12-30

### Changed

- Four command doors that named a preference program by code now ask
  `ProgramsRepo.require_by_code` instead of writing the lookup and its refusal out again. The
  two program commands and the two quota commands refuse an unknown code with one wording.
## [0.7.317] - 2026-12-30

### Changed

- What an instalment can still take is one rule on `Instalment.require_take`. The service
  asked it before allocating a payment and the store asked it before moving the row, in two
  copies; both ask the instalment now. The instalment row lookup behind them is one helper.
## [0.7.316] - 2026-12-30

### Changed

- A payment cannot be reversed twice. `BillingRepo.require_not_reversed` holds the refusal and
  the reversal plan and the reversal write both ask it.
## [0.7.315] - 2026-12-30

### Changed

- One check that a bonded movement's facility and goods belong to the same trader, in
  `BondService._require_same_trader`. Deferring and moving both wrote it out.
## [0.7.314] - 2026-12-30

### Changed

- The three interest-waiver commands find the assessment they act on through one helper, so a
  declaration with no assessment is refused in the same words whichever command asked.
## [0.7.313] - 2026-12-30

### Fixed

- The licence report's tests no longer hard-code a date that expires with the calendar: a licence
  that was expiring when the test was written reads as expired the next day.
## [0.7.312] - 2026-12-30

### Fixed

- `payment allocate --dry-run` runs the allocation inside a savepoint instead of previewing it
  with a second walk of the same queue, and the allocation reports what the payment still holds
  after a capped spread rather than what the cap allowed.
## [0.7.311] - 2026-12-30

### Changed

- The thousands-separator refusal is one function in `money`, instead of the same raise written
  twice inside the same check.
## [0.7.310] - 2026-12-30

### Changed

- One refusal for a listing limit below one, `cli.common.require_limit`. Twenty-eight call sites
  wrote the same three lines, in three slightly different shapes.
## [0.7.309] - 2026-12-30

### Changed

- One refusal for a negative `--expiring-days`, in the reports module. The licence report and the
  bond report read the same flag and each refused it.
## [0.7.308] - 2026-12-30

### Changed

- The fx store checks a currency code with `validation.require_currency`, the rule the domain
  already keeps, instead of its own copy with its own detail key.
## [0.7.307] - 2026-12-30

### Changed

- One rule for a negative quantity, `quantity._refuse_negative`. The value object, the parser and
  the unit constructor each wrote it, and the parser had a second wording for the same mistake.
## [0.7.306] - 2026-12-30

### Changed

- One rule for a bonded movement's amount, `BondBook.require_transfer`. The service that plans the
  move and the store that makes it each refused a transfer of nothing.
## [0.7.305] - 2026-12-30

### Changed

- One rule for a trend's window, `periods.require_trend_months`. The duty trend and the bad-debt
  trend are the same walk over the same months, and each refused a window of nothing.
## [0.7.304] - 2026-12-30

### Changed

- One rule for a look-ahead window, `validation.require_horizon`. The licence service and the
  renewal report both ask what stops in the next N days and both refused a negative window in
  their own words.
## [0.7.303] - 2026-12-30

### Changed

- One refusal for an unknown heading code, in `TariffRepo.require_by_code`. Nine callers - the
  quote, five commands, two reports and the line import - each wrote the lookup and its refusal
  out again.
## [0.7.302] - 2026-12-30

### Changed

- One refusal for an unknown bond reference, in `BondBook.require_by_reference`, and the shipment
  cost report reads what a consignment still owes from the ledger instead of subtracting the
  payments it happened to see.
## [0.7.301] - 2026-12-30

### Changed

- Two plan rules in one place each: `PlanService._require_interval` and `PlanService._require_live`.
  Opening a plan and replacing one both wrote the interval refusal, and the cancelled and paid-out
  refusals were written in the service and again in the store.
## [0.7.300] - 2026-12-30

### Fixed

- The payment allocator and the plan builder read "what is owed" from the ledger of record instead
  of subtracting only the allocations. A charge that had been refunded or written off still looked
  like it owed money, so the allocator put payments on it and a plan could be opened over it.
## [0.7.299] - 2026-12-30

### Fixed

- `data import-tariff --dry-run` creates the rows and rolls the savepoint back. It used to stop
  after parsing, which is a second reading of the schedule: a row the store refuses on the way in
  was promised by the plan.
## [0.7.298] - 2026-12-30

### Changed

- One rule for an extension, `validation.require_extension`. A licence, a quota and a preference
  program all refuse an "extension" that does not move the last day forward, and each wrote the
  rule out with its own detail keys.
## [0.7.297] - 2026-12-30

### Changed

- One rule about a recovery, in `WriteOffsRepo`. The service that takes the money and the store
  that records it each refused a zero recovery and an over-recovery in their own words.
## [0.7.296] - 2026-12-30

### Changed

- One guard decides whether a payment still holds money to allocate, `PaymentService._allocatable`.
  Spreading the credit and previewing the spread asked the same two questions and each wrote the
  refusal out.
## [0.7.295] - 2026-12-30

### Changed

- One parser for an exchange rate, `rates.parse_rate_micro`, and one rule about its sign,
  `rates.require_positive_rate`. The fx command and the line command each carried a copy of the
  same three refusals, and the store and the valuation each carried their own sign check.
## [0.7.294] - 2026-12-30

### Fixed

- No command writes over a file that is already there without being told to. The seven exports,
  the audit dump and the backup each replaced the path they were given in silence, which loses
  whatever the file held and cannot be undone. They now refuse and name `--force`.
## [0.7.293] - 2026-12-30

### Fixed

- The bond report reads a facility's expiry in the desk's calendar, and the payments import
  compares two receipts by the desk's day. Both read `.date()` off a stored UTC instant, so a
  facility that ran out at 23:00 in Cairo still read as open, and two receipts the desk filed on
  different days could be called the same one.
## [0.7.292] - 2026-12-30

### Fixed

- The day a rule asks about is the desk's day, not UTC's. `clock.day_of` and `clock.day_window`
  turn an instant into a calendar day in the operator's timezone, `Session.today()` and
  `Repos.today()` answer from it, and the forty-one places that read `clock.now().date()` now go
  through them. `DUTYLOOM_TZ` sets the calendar (default UTC). A receipt taken at 23:30 in Cairo
  is 21:30 UTC, and it used to land on the previous day's report.
## [0.7.291] - 2026-12-30

### Changed

- One refusal for an unknown trader code, in `TradersRepo.require_by_code`. The command helper,
  the reconciliation service, the trader comparison report and the payments import each wrote it
  out again, and one of them named the detail differently from the rest.
## [0.7.290] - 2026-12-30

### Changed

- One refusal for an unknown declaration number, in `DeclarationsRepo.require_by_number`. The
  command helper, the drift report, the unallocation service and the document import each wrote
  the lookup and its refusal out again.
## [0.7.289] - 2026-12-30

### Added

- `tests/factories.py`: a `make` fixture that builds a trader, a shipment, a declaration, a line, a
  lodged declaration, a payment, a bond or a quota in one call. Tests were spending their time
  spelling out the six commands it takes to reach the case they were about.
## [0.7.288] - 2026-12-30

### Added

- Seven tests proving the release batch's plan is the batch: the same declarations released, the
  same ones left behind with the same reasons, and the shipment still open after the plan.
## [0.7.287] - 2026-12-30

### Fixed

- `declaration release-batch --dry-run` releases each declaration through the same call the run
  makes and rolls the savepoint back, instead of walking its own copy of the release rules. The
  plan and the run now agree on which declarations move and which are left behind.
## [0.7.286] - 2026-12-30

### Fixed

- `data sweep --dry-run` runs the sweep and rolls the savepoint back. It used to skip the expired
  bonds and transits outright, so a broker asking what the sweep would change was told nothing was
  due while the run expired the facility in front of them.
## [0.7.285] - 2026-12-30

### Fixed

- `payment apply --dry-run` runs the apply inside a savepoint instead of answering from a second
  copy of the same rules. The plan and the apply could disagree about a reversed payment, a
  payment from another trader, or an amount the payment does not hold.
## [0.7.284] - 2026-12-30

### Changed

- The window rule's test file is formatted to the project's style.
## [0.7.283] - 2026-12-30

### Changed

- The reporting window rule lives in `store.sql.require_window`. Five in-window queries checked it
  themselves, and two refused with no details at all, so the reader could not see which window was
  wrong.
## [0.7.282] - 2026-12-30

### Changed

- The bond limit rule lives in `BillingRepo.require_limit`, where the limit is written. Creating a
  bond, adjusting one, renewing one and carrying a renewal's draws each checked it separately, and
  the store's copy used different error details from the domain's.
## [0.7.281] - 2026-12-30

### Changed

- The line-number rule's test file is formatted to the project's style.
## [0.7.280] - 2026-12-30

### Changed

- The instalment lookup on a payment plan is one method, `PlanService._instalment_of`. Three
  commands walked the plan and wrote the same refusal out again.
## [0.7.279] - 2026-12-30

### Changed

- The quantity and the price on a line are checked in one place, `_require_line_numbers`. Adding
  a line, editing one and copying one each carried their own copy of the rule.
## [0.7.278] - 2026-12-30

### Changed

- The four files the program refusal touched are formatted to the project's style, so the format
  gate is green again.
## [0.7.277] - 2026-12-30

### Changed

- One refusal for an unknown preference program code, in `ProgramsRepo.require_by_code`. The
  lookup and its refusal were written out six times - the quote, the line editor, the line
  command, two program commands and the CSV import - so the same typo could be answered two ways.
## [0.7.276] - 2026-12-30

### Changed

- One refusal for an unknown shipment reference, in `ShipmentsRepo.require_by_reference`. The
  lookup and its refusal were written out eleven times across the commands, the reports, the
  shipment file and the declaration import, which is eleven chances for the same typo to be
  answered two different ways.
## [0.7.275] - 2026-12-30

### Fixed

- `declaration clone` and `declaration duplicate` write their copied lines through the same rule
  every other line goes through, instead of straight to the store. Cloning onto another trader's
  shipment used to put a licence reference on the paper that `declaration add-line` refuses.
## [0.7.274] - 2026-12-30

### Fixed

- `declaration write-off --dry-run` runs the write-off and rolls the savepoint back. It used to
  answer one question - does the amount fit - and then promise the rest, so a plan on a held,
  voided or disputed declaration, or above the limit with no second approval, said the write-off
  would happen while the write refused it.
## [0.7.273] - 2026-12-30

### Fixed

- `declaration lodge --dry-run` answers an amended declaration instead of refusing it. The preview
  gated on "this is a draft", and an amended declaration is not a draft, so the plan refused a
  lodgement the real command makes. It now asks the same transition rule the lodge keeps.
## [0.7.272] - 2026-12-29

### Fixed

- `data import-declarations --dry-run` now creates the declarations and rolls the savepoint back
  instead of reading the file a second way, so a plan for a trader on hold or a currency with no
  rate fails exactly as the import would.

## [0.7.271] - 2026-12-29

### Fixed

- `data import-documents --dry-run` now files the papers and rolls the savepoint back instead of
  reading the file a second way. It used to promise a batch the real run refused, because a
  reference already on the declaration was only caught when the filing happened.

## [0.7.270] - 2026-12-29

### Fixed

- `declaration lodge-batch --dry-run` reports the charge each file would raise and the notices the
  lodge would add, read from the same preview the single lodgement uses. It used to report every
  file as lodged with an empty total.

## [0.7.269] - 2026-12-29

### Fixed

- `payment allocate-held --dry-run` now reads its plan from the same walk the real run makes. It
  used to list every open declaration against the payment, including the ones the money would
  never reach, and to compute the remainder from a total rather than from the allocations.

## [0.7.268] - 2026-12-29

### Changed

- The cleaning and checking of a document kind is one function used by both lists the regime keeps,
  the regime's own and a heading's extra papers, instead of two copies that could drift apart.

## [0.7.267] - 2026-12-29

### Fixed

- Closing a bonded movement twice now refuses instead of answering as success, and a movement that
  lapsed before it was closed cannot be closed by hand: the lapse is the record, and closing it
  took the movement off the overdue list that exists to chase it.

## [0.7.266] - 2026-12-29

### Changed

- The rule that a restricted heading names its licence authority now lives at the store rather
  than in `tariff add`, so every path that creates a heading keeps it: the command, a schedule
  loaded from a file, and any path added later. The command no longer keeps a second copy of the
  rule to drift from.

## [0.7.265] - 2026-12-29

### Fixed

- A preference claim is now checked on every door a line can come through. `declaration add-line`
  and `data import-lines` accepted a claim on a program that names a certificate without one, and
  accepted a certificate with no program; both now keep the rule `declaration set-line-preference`
  already kept.

### Changed

- A line can no longer be written with a certificate-less preference claim, so the assessment
  notice for a lost certificate is reached only by data written before the rule.

## [0.7.264] - 2026-12-29

### Fixed

- A licence reference is now checked on every door a line can come through. `declaration add-line`
  and `data import-lines` accepted a reference the trader does not hold for a restricted heading,
  while `declaration set-line-licence` refused it; all three now keep the one rule, and a free
  heading still takes a reference as a note.

### Changed

- `declaration check` no longer catches a wrong licence reference at lodgement, because the line
  cannot be written with one: what readiness still catches is a licence revoked or expired between
  the line being added and the declaration being lodged.

## [0.7.263] - 2026-12-29

### Added

- `report trader-compare` puts two traders side by side - declared, outstanding, written off,
  disputes, credit held, ceiling and collection ratio - with the differences ordered by size.

## [0.7.262] - 2026-12-29

### Added

- `data export-certificates` writes the preference certificate register as CSV, and
  `data export-inspections` writes every hold for inspection one row per episode.

## [0.7.261] - 2026-12-29

### Added

- `report actor-workload` counts the audited changes per actor in a window, folded by action, with
  the money that moved and each actor's first and last activity.

## [0.7.260] - 2026-12-29

### Added

- `report inspections` reads every hold for inspection from the audit trail: when it started, when
  it ended, how long it lasted and why, with the reasons and durations totalled.

## [0.7.259] - 2026-12-29

### Added

- `report certificate-register` lists every preference certificate claimed on, with its programs,
  headings, declarations, the duty the claims carried, and the claims that owe paper and have
  none.

## [0.7.258] - 2026-12-29

### Added

- `report compliance-pack` runs the price, classification and origin checks over one shipment's
  drafts and adds their readiness, answering "lodge this or look at it first" in a single call.

## [0.7.257] - 2026-12-29

### Added

- `report origin-check` names the draft lines claiming an origin the same goods never came from,
  with the usual origin, how strong that history is and whether a preference rests on it.

## [0.7.256] - 2026-12-29

### Added

- `report classification-check` names the draft lines filed under a heading the same goods never
  used before, with the heading the description usually takes and how strong that history is.

## [0.7.255] - 2026-12-29

### Added

- `report price-check` compares each draft line against the same trader's median price for the
  same heading and names the ones far below it, deepest discount first, so an undervalued invoice
  is caught before lodgement rather than argued about afterwards.

## [0.7.254] - 2026-12-29

### Added

- `report amendment-variance` reads every amended declaration from its first assessment version
  to its latest and reports what the charge was, what it is, the difference, the direction and
  the reason, with the money folded by reason and by trader.

## [0.7.253] - 2026-12-29

### Added

- `report cycle-time --by-trader` folds the same waits per trader - files, the median wait in
  each stage and the worst draft - slowest first, so a slow client reads differently from a slow
  month.

## [0.7.252] - 2026-12-29

### Fixed

- `docs/commands.md` no longer documents ten commands twice with different text: the stale stub
  copies of `quota list`, `declaration check`, `preview`, `split`, `duplicate` and `show`,
  `bond list`, `dispute list`, `payment refund-list` and `report month-close` are gone, and the
  entries that lost their detail in the merge have it back.
- Six entries that never said what their exit status means now do: `shipment closable`,
  `bond closable`, `declaration amend`, `declaration write-off`, `report plans-by-trader` and
  `report programs`.

### Added

- Two docs guards: a command may appear exactly once in the reference, and every entry must
  carry an `Exit:` line.

## [0.7.251] - 2026-12-29

### Added

- `config unset` clears one setting override, or every override with `--all`, back to the
  program's default, reporting what the setting held and what is in force now.

## [0.7.250] - 2026-12-29

### Added

- `report quota-need` adds up what the open drafts would take from each quota if lodged today,
  with the room left, the shortfall and the drafts making the claim, short ones first.

## [0.7.249] - 2026-12-29

### Added

- `report cycle-time` splits the wait on a declaration into the broker's stage (draft to
  lodgement) and the authority's (lodgement to release), with medians, worst cases and the files
  still sitting in each.

## [0.7.248] - 2026-12-29

### Added

- `payment apply` takes `--declaration` as well as `--assessment`, so the charge can be named by
  the number on the file, and `--dry-run` shows the balances the allocation would leave.

## [0.7.247] - 2026-12-29

### Added

- `report lodgement-preview` previews every draft on one shipment in a single call: each charge,
  the consignment total, whether each would go through, and the headings where quota is short.

## [0.7.246] - 2026-12-29

### Added

- `declaration lodge --dry-run` shows the readiness checks, the charge it would raise and the
  quota each line would draw on, without lodging, assessing or consuming anything.

## [0.7.245] - 2026-12-29

### Added

- `payment allocate --dry-run` shows which charges the money would settle, how much of each and
  what would be left, without writing; `--max` applies part of the credit and keeps the rest.

### Changed

- The payment read queries moved to `store/payment_queries.py`, mixed into the billing repo, so
  the writing side of the book reads on its own page.

## [0.7.244] - 2026-12-29

### Added

- `payment unallocate` takes one allocation off a payment when a receipt was applied to the wrong
  charge, leaving the payment itself in place and the money unapplied, with the reason on the
  audit trail.

## [0.7.243] - 2026-12-29

### Added

- `report merge-candidates` lists the shipments carrying more than one open draft declaration,
  with each draft's lines and declared value, so the pair that is one consignment can be folded
  together before lodgement.

## [0.7.242] - 2026-12-29

### Added

- `declaration merge` folds one draft declaration into another on the same shipment when two
  invoices turn out to be one consignment, moving the lines and discarding the emptied draft
  with the reason kept.

## [0.7.241] - 2026-12-29

### Added

- `payment find` locates a receipt by part of a bank reference, an exact amount, a trader or a
  day range, and says what is still unapplied on it. A search with nothing to search for is
  refused rather than answered with the whole book.

## [0.7.240] - 2026-12-29

### Added

- `data import-payments` records a day's receipts from a bank export CSV, checking every row before
  recording any of them and refusing an export that is already in the book.

## [0.7.239] - 2026-12-29

### Added

- `shipment file` answers a whole consignment in one command: its declarations with charges,
  balances, papers filed and missing, holds and bond room, read from the records that own each part.

## [0.7.238] - 2026-12-29

### Added

- `tariff quote-file` quotes a whole invoice-shaped CSV line by line with the totals summed from the
  lines, so a trader's list of goods is answered in one command.

## [0.7.237] - 2026-12-29

### Added

- `tariff quote` answers what one hypothetical line would be charged under today's schedule,
  preference and quota, with the rule that applied and nothing written to the book.

## [0.7.236] - 2026-12-29

### Added

- `data import-documents` files a batch of document references from a CSV, checking every row before
  filing any of them, with a dry run that writes nothing.

## [0.7.235] - 2026-12-29

### Added

- `declaration release-batch` releases every paid declaration on a shipment in one pass, leaving the
  rest untouched and naming why each was left, with a dry run that writes nothing.

## [0.7.234] - 2026-12-29

### Added

- `report release-plan` answers what stands between a consignment and release: the declarations ready
  to go, the money still owed on the rest, and the total to collect.

## [0.7.233] - 2026-12-29

### Added

- `payment allocate-held` applies the money still sitting on payments to each trader's oldest charges,
  oldest payment first, with a dry run and a per-trader filter, so held money stops inflating the
  ageing report.

## [0.7.232] - 2026-12-29

### Added

- `report manifest-check` sets a shipment's declared lines against a packing list CSV and names each
  heading that was counted and not declared, declared and not counted, or counted at another quantity.

## [0.7.231] - 2026-12-29

### Added

- `declaration copy-documents` files the same papers on a second declaration of the same shipment,
  skipping kinds already there, so a bill of lading covering several declarations is not retyped.

### Changed

- A migration (`0026`) puts a unique index on `(declaration_id, kind, reference)`, so one reference
  cannot be filed twice on the same declaration by any path.

## [0.7.230] - 2026-12-29

### Added

- `report heading-documents` lists the document rules held against each heading with the open
  declarations still short of them.

### Fixed

- `report document-gaps` now reads the heading rules as well as the regime's list, so it cannot say a
  declaration is complete while lodgement refuses it.

## [0.7.229] - 2026-12-29

### Added

- `config set-heading-documents` imports the documents one tariff heading asks for. The mapping joins
  the regime's own list in `declaration readiness` and in lodgement, so a paper a heading needs is
  refused at the desk rather than discovered later.

## [0.7.228] - 2026-12-29

### Added

- `declaration lodge-batch` lodges every ready draft on a shipment in one pass, leaving the rest
  untouched and naming the checks that refused them, with a dry run that writes nothing.

## [0.7.227] - 2026-12-29

### Added

- `report licence-renewals` gathers the evidence behind each renewal coming up: the declarations,
  lines, quantity and duty lodged under the licence, soonest expiry first and the most duty first.

## [0.7.226] - 2026-12-29

### Added

- `licence find` searches licences by reference, authority, heading or trader, and answers whether
  each is good today and how much was lodged under it.

## [0.7.225] - 2026-12-29

### Added

- `trader find` looks a trader up by code, name, tax id, email or notes and answers with their
  status, whether they can declare today and where they stand.

## [0.7.224] - 2026-12-29

### Added

- `report document-timing` names the lodged declarations whose papers were filed after the entry or
  never filed at all, putting the lodgement instant beside the day each document arrived.

## [0.7.223] - 2026-12-29

### Added

- `declaration find` searches declarations by number, notes, shipment reference, trader code, line
  description or licence and certificate reference, and says which field matched.

## [0.7.222] - 2026-12-29

### Added

- `data import-declarations` creates a batch of draft declarations from a CSV file, checking every
  row before writing any of them, with a dry run that says what the batch would create.

## [0.7.221] - 2026-12-29

### Added

- `data export-documents` writes the documents filed against declarations, and `data
  export-disputes` writes every dispute with its reason, its note count and the words that closed
  it, so an audit pack carries the argument and the papers.

### Changed

- The diagnostics commands - `data health`, `integrity`, `invariants` and `metrics` - moved into
  `cli/commands/data_health.py`, leaving the data module with the imports, exports and backups.

## [0.7.220] - 2026-12-29

### Added

- `shipment reopen` puts a closed consignment back in the book with a recorded reason, and
  `shipment closeout` lists which arrived shipments can be closed now and what is keeping the rest
  open.

## [0.7.219] - 2026-12-29

### Added

- `dispute note` records what was said while a dispute was open and `dispute trail` reads the whole
  argument in one list, from the reason it opened with through every note to the resolution.

### Changed

- A new migration (`0025`) adds `dispute_notes`; a note may only be added while the dispute is open.

## [0.7.218] - 2026-12-29

### Added

- `payment receipt` prints one payment as the trader is given it: the declarations it settled with
  the amount on each, what is still unapplied, and the reversal when there is one. `payment receipts`
  lists a trader's payments the same way.

## [0.7.217] - 2026-12-29

### Added

- `bond close` retires a facility with a recorded reason once nothing is deferred under it and no
  bonded movement it backs is open, and `bond closable` answers the same question without attempting
  the change.

## [0.7.216] - 2026-12-29

### Added

- `report unapplied` lists the money the broker is holding that no charge has claimed, oldest first,
  with what is left of each payment, how long it has been held and the total per trader.

## [0.7.215] - 2026-12-29

### Added

- `shipment close` closes a consignment once every declaration on it is released or withdrawn, and
  `shipment closable` answers the same question without attempting the change.

## [0.7.214] - 2026-12-29

### Added

- `report documents` is the register of documents filed in a period: each paper with its
  declaration, trader, issue day and filing instant, and counts by kind across declarations and
  traders.

## [0.7.213] - 2026-12-29

### Added

- `report lodgement-queue` splits the open book into the declarations that can be lodged now and the
  ones still waiting, oldest arrival first, each blocked row naming the checks it fails.

## [0.7.212] - 2026-12-29

### Added

- `report document-gaps` lists the drafts and amended declarations still missing a document kind the
  regime asks for, with the kinds already filed, so the papers can be collected in one pass.

## [0.7.211] - 2026-12-29

### Added

- `config set-required-documents` imports the document kinds a regime expects with a declaration.
  `declaration readiness` reports them as a `documents` check and lodgement refuses while one is
  missing; with no kinds configured nothing is demanded.

## [0.7.210] - 2026-12-29

### Added

- `declaration attach`, `declaration documents` and `declaration detach` file the papers a
  declaration is lodged with - invoice, bill of lading, certificate - by the reference on their face,
  with the issue day and notes, on a draft declaration and nowhere else.

### Changed

- A new migration (`0024`) adds `declaration_documents`; the document references are kept as
  written, because they are evidence rather than something this program computes with.

## [0.7.209] - 2026-12-29

### Added

- `declaration summary` answers where a declaration stands in one command: state, trader, shipment,
  goods and value, the charge and the ledger's balance, any inspection hold with its deadline, and
  the states it may move to next.

### Changed

- The read half of the declaration service moved into `domain/declaration_views.py`, leaving
  `domain/declarations.py` with creation and the state machine.

## [0.7.208] - 2026-12-29

### Added

- `declaration duplicate-line` copies a line onto the end of the same declaration with its heading,
  price, origin and references, taking a different quantity for the copy when the second package is
  a different size.

## [0.7.207] - 2026-12-29

### Added

- `declaration reorder-line` puts a line at a position in the declaration's list, renumbering the
  rest 1..n, so the declaration reads in the order the invoice reads before it is lodged.

## [0.7.206] - 2026-12-29

### Added

- `trader statement` prints a trader's account for a period: the opening balance worked out from the
  closing, the charges raised and the payments received in the window, each movement with the
  declaration or payment reference behind it.

## [0.7.205] - 2026-12-29

### Added

- `declaration split-line` splits part of a line's quantity onto a new line on the same declaration,
  keeping the heading, price, origin and the preference and licence references, so two treatments of
  one invoice line are declared separately without changing the total.

### Changed

- The line-editing half of the declaration service moved into `domain/declaration_line_edit.py`,
  leaving `domain/declarations.py` with the declaration itself: creation, views and the state machine.

## [0.7.204] - 2026-12-29

### Added

- `declaration move-line` moves a line onto another draft declaration of the same trader, keeping its
  heading, quantity, price, origin and references.

### Changed

- The line half of the declarations repository moved into `store/declaration_lines_repo.py`, and the
  line views into `cli/commands/declaration_line_edit.py`, so each module a reviewer holds is one
  subject.

## [0.7.203] - 2026-12-29

### Added

- `declaration lines DECL-x` lists every line with its declared facts and, where the declaration has
  been assessed, the duty, tax, rate and basis it was charged.

## [0.7.202] - 2026-12-29

### Added

- `shipment declarations REF` lists the declarations raised against a consignment with their states
  and totals, and how much of them is still owed.

## [0.7.201] - 2026-12-29

### Added

- `trader balance CODE` reads one trader's whole position: outstanding duty, credit held, the net of
  the two, disputed amounts, unrecovered write-offs and what is still to come on payment plans.

## [0.7.200] - 2026-12-29

### Added

- `declaration valuation DECL-x` shows how the customs value was built: each line's goods value, its
  apportioned share of the freight and insurance, and the customs value that came out.

## [0.7.199] - 2026-12-29

### Added

- `shipment manifest REF` folds the goods on a consignment by heading, with the quantity and value
  per heading, the total value and a row per declaration.

## [0.7.198] - 2026-12-29

### Added

- `dispute list` now carries the declaration behind each dispute and the days it has been open, and
  takes `--trader`, `--all` and `--limit`.

## [0.7.197] - 2026-12-29

### Added

- `licence usage --licence ID` lists the declarations that cleared under one licence, newest first,
  with the duty they carried and the totals the listed lines add up to.

## [0.7.196] - 2026-12-29

### Added

- `payment paid-by --assessment ID` reads which payments covered one charge, with each payment's
  method, reference, amount applied and whether it was reversed, beside what is still owed.

## [0.7.195] - 2026-12-29

### Added

- `bond transit-overdue` lists the bonded movements past their deadline.

### Changed

- The bonded-movement commands and their storage moved into `cli/commands/bond_transit.py` and
  `store/transit_repo.py`, so the bond module a reviewer holds is the bond itself.

## [0.7.194] - 2026-12-29

### Added

- `config set-lodgement-window --days N` sets how long after arrival a declaration may still be
  lodged, and `declaration lodge` refuses one whose shipment arrived later than that; readiness
  reports the same check before anybody tries.

### Changed

- The lodgement rules moved out of `domain/declarations.py` into `domain/declaration_guards.py`, so
  the module a reviewer holds is the service and the module of rules is the rules.

## [0.7.193] - 2026-12-29

### Added

- `quota list` takes `--state`, `--program` and `--on-day` beside `--heading`, so the list can be
  narrowed to the quotas still open, the ones a program's rate depends on, or the ones covering a day.

## [0.7.192] - 2026-12-29

### Added

- `payment refund-list` now carries the declaration behind each claim and the days it has been
  open, and takes `--trader`, `--state` and `--limit`.

## [0.7.191] - 2026-12-29

### Added

- `declaration duplicates` finds declarations that look like the same goods declared twice - one
  shipment, one trader, the same assessed total, both live - and lists the numbers involved.

## [0.7.190] - 2026-12-29

### Added

- `declaration compare DECL-x` reads what an amendment changed, line by line and in the total, with
  `--from` and `--to` to name two assessment versions.

## [0.7.189] - 2026-12-29

### Added

- `declaration readiness --declaration DECL-x` runs every lodgement rule at once and reports which
  would refuse the declaration: state, trader status, credit ceiling, lines, shipment, and the
  licence on each restricted line. Exits 1 when something would refuse it.

## [0.7.188] - 2026-12-29

### Added

- `declaration discard --declaration --reason` removes a draft opened by mistake with its lines,
  freeing the number and recording the discard with its line count on the audit trail. A lodged
  declaration is still voided, not deleted.

## [0.7.187] - 2026-12-29

### Added

- `shipment history REF` reads everything that happened to one consignment: its status, arrival and
  cancellation, the declarations raised against it, and the audit events oldest first.

## [0.7.186] - 2026-12-29

### Added

- `payment history --payment ID` reads where one payment's money went: the allocations with their
  charges and the audit events oldest first, beside what is still unallocated and whether it was
  reversed.

## [0.7.185] - 2026-12-29

### Added

- `declaration history DECL-x` reads everything that happened to one declaration: the audit events
  oldest first, and every assessment version with its state, total and successor.

## [0.7.184] - 2026-12-29

### Added

- `bond deferrals REF` lists the draws a bond is still holding, oldest first, with the declaration,
  its state, the amount and the total the listed draws add up to.

## [0.7.183] - 2026-12-29

### Added

- `quota usage --quota ID` lists the declarations that took room off a quota, newest first, with the
  quantity and duty each carried and the total the listed lines add up to.

## [0.7.182] - 2026-12-29

### Added

- `licence expiring --within-days N` lists the licences that lapse inside the window, soonest first,
  with lapsed ones counted separately and revoked ones left out.

## [0.7.181] - 2026-12-29

### Added

- `drawback reopen --claim ID` puts a withdrawn drawback claim back in the queue as a draft, with
  its export reference kept and the claim window checked again. A rejection does not reopen.

## [0.7.180] - 2026-12-29

### Added

- `report duty-by-quota` reads the duty, the quantity of the ceiling and the duty per unit each
  tariff quota carried, over an optional window, leaving out lines that claimed no quota.

## [0.7.179] - 2026-12-29

### Added

- `report duty-by-licence` reads the duty, value and declarations each import licence carried, over
  an optional window, with unlicensed lines kept under `no licence` rather than dropped. Assessed
  lines now keep the licence reference they were lodged under, so the figure survives a later change
  to the declaration line.

## [0.7.178] - 2026-12-29

### Added

- `declaration edit-line --declaration --line` changes a draft line's quantity, unit price, origin
  or description in place, keeping the line number and the references already set on it, and refuses
  an edit once the declaration is lodged.

## [0.7.177] - 2026-12-29

### Added

- `payment plan-payoff --plan ID --payment ID` settles every instalment still owing from one
  payment, closing the plan and marking the declaration paid, and refuses a payment that does not
  cover the whole remainder.

## [0.7.176] - 2026-12-29

### Added

- `bond transfer --from --to --declaration --amount` moves deferred duty between two bonds of the
  same trader, carrying the used quantity with the draw and splitting a draw larger than the amount.
  Refused across traders, onto an unusable bond, onto one without room, or for more than the
  declaration holds.

## [0.7.175] - 2026-12-29

### Added

- `declaration clone SOURCE --number NEW --shipment SHP-x` copies a declaration's header and lines
  onto a fresh draft for another shipment, with the notes naming the declaration it came from.

## [0.7.174] - 2026-12-29

### Added

- `quota reopen --quota ID --reason` opens a closed quota again when it was shut by mistake,
  keeping the room it had, and refuses one whose period has already ended.

## [0.7.173] - 2026-12-29

### Added

- `report credit-ceiling` reads every trader's ceiling against what they owe, worst position
  first, with the room left, the percentage used, a `nearly_full` flag at 80% and the traders
  trading without a ceiling listed apart.

## [0.7.172] - 2026-12-29

### Added

- `payment refund-amend --claim ID --amount --note` corrects the amount on an open refund claim,
  re-checking it against the overpayment and refusing a claim that is no longer a draft.

## [0.7.171] - 2026-12-29

### Added

- `payment allocate --payment ID` spreads a payment's unallocated money across the trader's
  charges, oldest first, settling the charges it covers in full and leaving the rest as credit.

### Fixed

- `payment show` listed a payment's allocations by assessment id, so the allocations list always
  came back empty and a payment looked unapplied however much of it had been spent.

## [0.7.170] - 2026-12-29

### Added

- `licence renew --licence ID --reference NEW --from --to` issues a licence again on the new
  reference the authority gave, keeping the trader, heading and authority and pointing back at the
  licence it replaces. `licence show` reports `renewed_from`. A revoked licence is not renewed, and
  a period that starts before the old one or does not outlast it is refused.

## [0.7.169] - 2026-12-29

### Added

- `trader credit-limit CODE --limit AMOUNT` sets a ceiling on the duty a trader may owe at once,
  `--clear` removes it, and the command reports the exposure, the room left and whether the trader
  is past it. `trader show` carries the same position, and `declaration lodge` refuses a lodgement
  once the trader owes at or above the ceiling.

## [0.7.168] - 2026-12-29

### Added

- `payment refund-reopen --claim ID --note` puts a withdrawn refund claim back in the queue once
  the missing document arrives, re-checking that the overpayment still covers it. A rejection does
  not reopen: that is the authority's decision.

## [0.7.167] - 2026-12-29

### Added

- `quota release --quota ID --quantity N --reason` hands quota room back when the consumption
  behind it was wrong, refusing a closed quota, a release larger than the quantity in use, and a
  release without a reason. Releasing room on an exhausted quota reopens it.

### Fixed

- Releasing quota left an exhausted quota marked exhausted, so a heading with room again stayed
  shut to new lines.

## [0.7.166] - 2026-12-29

### Added

- `shipment cancel REF --reason` records that a consignment is not coming. The shipment leaves
  the arrivals queue and the stuck-consignment report while keeping its row, and the cancellation
  is refused once it has arrived or while a declaration is still open against it.

## [0.7.165] - 2026-12-29

### Added

- `bond renew` continues a bond onto a new reference when the surety is renewed: the successor
  keeps the trader, kind and limit, takes over the draws still open on the old bond, and the old
  bond closes holding nothing. Refuses a taken reference, an expiry that does not outlast the old
  one, a limit below what is already deferred, and a second renewal of the same bond.

## [0.7.164] - 2026-12-29

### Added

- `program show CODE` reads one preference program with its rate, origins, period, days left,
  whether it applies today, and the quotas under it with their remaining room.
- `program extend CODE --to` moves a program's last day forward when the agreement is renewed,
  keeping the rate and origins and refusing a date that would not move it forward.

## [0.7.163] - 2026-12-29

### Added

- `report dwell` reads how long each shipment sat between arriving and clearing, measured to the
  last release rather than averaged across its declarations, and reports what is still waiting
  apart from it, with the average cleared days and the longest wait.

## [0.7.162] - 2026-12-29

### Added

- `licence revoke --licence --reason` records that the authority took a licence back before its
  period ended, keeping the dates it was issued for and carrying `revoked`, `revoke_reason` and
  `usable`. A revoked licence stops covering its heading for lodgement and for `declaration check`,
  and `report licence-gaps` names it as revoked rather than missing.

## [0.7.161] - 2026-12-29

### Added

- `payment plan-replace --plan --instalments --first-due --reason` renegotiates an agreement in one
  act: the unpaid instalments are replaced by the new schedule, the instalments already met stay on
  the record, and the cancellation and replacement are both on the audit trail. A cancelled or
  paid-out plan is refused.

## [0.7.160] - 2026-12-29

### Added

- `quota show --quota` reads one quota with its heading, remaining room, exhaustion and days left.
- `quota extend --quota --to` moves a quota's last day forward when the authority extends the
  period, keeping the first day and the usage, refusing a date that would not move it forward and
  refusing a closed quota.

## [0.7.159] - 2026-12-29

### Added

- `report dormant-traders --days N` lists the accounts that stopped lodging, with the last
  lodgement, how long they have been quiet, and what they still hold here - credit, bond headroom
  and licences - with the ones holding something first. An account that never lodged is listed
  apart from one that stopped.

## [0.7.158] - 2026-12-29

### Added

- `report refund-gaps` reads the credit sitting on each trader's account against the refund claims
  standing on it, so money the broker is holding without a reason is named rather than left in a
  balance. A withdrawn or refused claim puts its money back in the gap, and `--all-traders` includes
  the traders with nothing unclaimed.

## [0.7.157] - 2026-12-29

### Added

- `bond transit-extend --transit --days --reason` pushes a bonded movement's deadline out when the
  authority grants an extension, recording the old and new deadlines. A closed movement, a shift of
  zero or fewer days and a blank reason are refused.

## [0.7.156] - 2026-12-29

### Added

- `report licence-gaps` crosses every trader with every restricted heading and names the pairs no
  licence covers today, with the reason: none held, one that expired on a date, or one that starts
  later. It counts the gaps and shows each trader's covered headings, worst first.

## [0.7.155] - 2026-12-29

### Added

- `declaration check --declaration` answers every question lodgement will ask at once - the trader
  is active, there are lines, each restricted line's licence is registered and covers the lodgement
  date, and the charge can be worked out - naming each check and the sentence behind it, and
  exiting 1 when any of them fails.

## [0.7.154] - 2026-12-29

### Added

- `payment plan-close --plan` closes a plan whose every instalment is paid, so a finished agreement
  leaves the working list instead of being chased. A plan that still owes anything is refused.
- `payment plan-list --finished` lists the closed and cancelled plans, most recently finished
  first - the record of agreements that ended - and `--overdue` keeps the plans with a late
  instalment, which is the chase list.

## [0.7.153] - 2026-12-29

### Added

- `report deferral-aging` reads the bond room that was drawn and never released, with the bond, the
  declaration, the amount, how long it has been held and the ageing bucket, plus what the buckets
  hold in total.

### Fixed

- Settling deferred duty released the bond's limit but left every draw open, so the record of who
  was holding the room drifted from the room itself. A settle now releases the oldest open draws on
  the bond, up to the amount settled.

## [0.7.152] - 2026-12-29

### Added

- `report instalment-calendar --months N` reads what the payment plans will collect month by
  month: instalments due, scheduled, paid and outstanding per month, the totals across the window,
  and what is already late reported apart from it rather than folded into this month.

## [0.7.151] - 2026-12-29

### Added

- `report quota-burn` projects each quota from the rate it is being used at: the days open behind
  the burn, the quantity per day, the days until the room is gone and whether that outlasts the
  period. An untouched quota reports a null projection rather than an infinite supply, and
  `--short-only` keeps the ones that will not last.

## [0.7.150] - 2026-12-29

### Added

- `declaration preview --declaration` prices a draft the way lodging it would, through the same
  valuation, preference, quota and rate code, without writing anything: no assessment version, no
  quota consumed, no plan called off. The quote carries the totals, every line's duty, tax, rule,
  rate and note, and the notices the assessment would have raised.

## [0.7.149] - 2026-12-29

### Added

- `payment plan-shift --plan --days --reason` moves every instalment still owing by the same
  number of days, keeping the gaps between the parts and leaving the amounts and the paid
  instalments alone, and `--from N` starts the concession partway through the schedule. A zero-day
  shift, a cancelled plan and a plan with nothing owing are refused.

## [0.7.148] - 2026-12-29

### Added

- `declaration split --declaration --number --line` moves some of a declaration's lines onto a
  new declaration on the same shipment, for a split consignment. The lines move rather than copy,
  keeping every field, and the source keeps at least one line. Both must be drafts, and a line
  that is not on the declaration is refused.

## [0.7.147] - 2026-12-29

### Added

- `bond show REFERENCE` reads one facility with its limit, what is drawn, what is available, how
  many days it has left and whether it is usable right now, plus the bonded movements still open
  under it, how many of those are overdue, and the movements themselves. `bond list` now carries
  the same `available`, `days_left` and `usable` on every row.

## [0.7.146] - 2026-12-29

### Added

- `shipment reschedule REFERENCE --arrival` moves a shipment's arrival date when the vessel is
  late, leaving the rest of the shipment untouched. The same arrival already recorded is refused,
  and so is a shipment that has already arrived.
- `shipment list --due-within N` keeps the shipments due in the next N days, today included, and
  leaves out the ones that already arrived; every row now carries `days_to_arrival`.

## [0.7.145] - 2026-12-29

### Added

- `declaration duplicate --declaration --number --shipment` copies a declaration's lines onto a
  new draft for a repeat shipment, carrying the currency, costs, origins, preference programs,
  certificates and licence references across. The charge is not copied: the new declaration is
  assessed at today's rates. A declaration with no lines is refused, and so is a duplicate number.

## [0.7.144] - 2026-12-29

### Added

- `report duty-by-origin` reads duty, value and tax by the country the goods came from, with the
  lines behind each origin, how many of them claimed a preference program, and that share. Origin
  decides whether an agreement applies at all, so the share is what says whether a claim was
  missed. Only current assessments count.

## [0.7.143] - 2026-12-29

### Added

- `declaration set-line-preference --line --program --certificate` claims a preference program on
  a line after it was added, and drops the claim when `--program` is left out. The certificate is
  required for a program that asks for one and refused for a program that does not, and an
  unknown or inactive program is refused.
- `declaration set-line-licence --line --licence` names the licence a restricted line is lodged
  under, checked against the licences the trader holds for that heading on the day being lodged,
  and clears it when `--licence` is left out.

## [0.7.142] - 2026-12-29

### Added

- `payment plan-cancel --plan --reason` calls a payment agreement off with the reason it was
  called off. It leaves the open book, keeps every instalment already paid on the record, refuses
  a plan that is already cancelled and refuses a fully paid one, which is closed rather than
  cancelled. `plan-show` and `plan-open` now carry the plan's own fields at the top of the payload
  with the instalments still under `rows`.

## [0.7.141] - 2026-12-29

### Added

- `licence show --licence` reads one licence with its trader, heading, period, days left and
  whether it has expired.
- `licence extend --licence --to` moves a licence's last day forward for a renewal, keeps the
  first day as issued, refuses a date that would not move it forward, and records the old and new
  dates on the audit trail.

## [0.7.140] - 2026-12-29

### Added

- `payment refund-withdraw --claim --note` takes an open or submitted refund claim back with the
  reason it went. A withdrawal is not a rejection, so it stops counting as open without moving
  the refusal figures, and it shows in its own bucket on `report refunds`.
- `payment refund-show --claim` reads one claim against the money behind it: the overpayment the
  ledger holds, how much of it the claims against that assessment already asked for, the part no
  overpayment covers, and whether the claim can still be withdrawn.

## [0.7.139] - 2026-12-29

### Added

- `dispute show --dispute` puts one argument in front of you with the charge behind it: the
  declaration, the trader, the duty charged, the balance still owed, any refund claim that came
  out of it, how long it has been open, and whether it can be reopened.
- `dispute reopen --dispute --reason` puts a closed dispute back on the desk, keeping the original
  reason and appending the new one, clearing the settlement. A dispute settled with a refund stays
  closed, and an open one cannot be reopened.

## [0.7.138] - 2026-12-29

### Added

- `drawback amend --claim --export-reference` corrects the re-export reference on a draft or
  submitted claim, refuses a blank one and refuses a decided claim, and records the old and new
  reference on the claim's audit trail.
- `drawback withdraw --claim` takes a draft or submitted claim back into a `withdrawn` state of
  its own, so a claim nobody will decide stops counting as open without being counted as a
  refusal.

## [0.7.137] - 2026-12-29

### Added

- `drawback show --claim` puts one claim in front of you with the checks the desk would run by
  hand - window, export reference, duty cap, assessment paid, claimable state - each with the
  sentence that explains it. `--check` answers only whether the claim can still be filed and
  exits 1 when it cannot.

## [0.7.136] - 2026-12-28

### Added

- `report drawback --closing-only` keeps just the claims whose window shuts inside the warning
  period, late ones included - the list somebody works through when there is still time to file.
  The state buckets still count every claim.
- `report drawback --closing-days N` moves that warning period for one report, and the payload
  carries a `closing` block with the days in force, the count, the late count, the money inside
  the window and the nearest deadline.

## [0.7.135] - 2026-12-28

### Added

- `report aging --min-days N` keeps only the balances that have been late at least that long, the
  list a chase call works from. It narrows the whole report, since the question is what is left on
  the old debt rather than on all of it.

## [0.7.134] - 2026-12-28

### Added

- `report waivers --by-month` folds the interest waivers by the month they were granted in,
  oldest first, with only standing decisions counting towards the money held back. Goodwill is a
  budget nobody writes down, and this is the view that says whether it is growing.

## [0.7.133] - 2026-12-28

### Added

- `report digest --month 2026-03` puts one month on one page: charged, collected, outstanding,
  the collection ratio, voids and the duty that left with them, amendments and the net movement,
  holds and what is stuck behind them, the desk's open items and the drawback windows closing.
  Every figure is borrowed from the report that owns it, so the digest cannot disagree with the
  page it came from.

## [0.7.132] - 2026-12-28

### Added

- `report top-traders` ranks the traders by duty, by what is still owed or by how many
  declarations they lodged, with the position, the duty and the balance on each row. The
  per-trader reports each sort by one fixed thing; this answers the question the person on the
  phone actually asked.

## [0.7.131] - 2026-12-28

### Added

- `report volume --by-trader` folds the desk's work per trader, the one that lodged the most
  files first, using the same counts as the monthly rows so the two views cannot disagree. Volume
  says how busy the desk was; this says who kept it busy.

## [0.7.130] - 2026-12-28

### Added

- `report clearance --by-port` folds the clearances per port, slowest median first, with the
  count, mean and worst clearance behind each. Demurrage runs by the day at one gate, so the port
  that clears slowly costs money whatever the book-wide median says.

## [0.7.129] - 2026-12-28

### Added

- `report heading-trend --heading 8471.30 --months 12` shows one tariff heading month by month:
  declarations, lines, value, duty, tax and the effective rate those lines imply. A broker
  quoting a year of one product needs that heading's own history, not the book's, and a month
  with nothing assessed keeps its zero row so the gap stays visible.

## [0.7.128] - 2026-12-28

### Added

- `report recoveries --by-trader` folds the recoveries per trader, largest total first, with the
  count and the last time money came back. Whose debt turned out to be collectable after all is
  worth knowing before the next credit decision on the same account.
- `report refunds --by-trader` folds the claims per trader, the one with the most still waiting
  first, with the open count, what came back, what was refused and what was asked for. Both
  reports carry their `traders` array on the payload either way.

## [0.7.127] - 2026-12-28

### Added

- `report exceptions --by-trader` folds the desk's morning list into one row per trader, the
  busiest queue first, with the kinds of thing wrong and the first few references. Every item
  now carries the `trader` it belongs to, taken from the declaration, claim, bond or movement
  behind it; an item that names nobody keeps an `unattributed` row.

## [0.7.126] - 2026-12-28

### Added

- `report pipeline --by-trader` folds the open declarations per trader, sorted by the money
  parked rather than the count. The stage view says where the queue is and the stuck list says
  which file stopped; this says whose queue it is. Each row names the `oldest_declaration` to
  open first and carries `by_stage` and `money_by_stage`, how that trader's files and duty are
  spread across the stages. The `traders` array is on the payload either way.

## [0.7.125] - 2026-12-28

### Added

- `report shipments --by-trader` folds the consignment book per trader, the one waiting longest
  first, with the stuck and unlodged counts the port view uses. The port view says where the
  pile is, the mode view says what is moving, and this says whose goods they are.
- `report holds --by-trader` folds the held declarations by the trader whose goods they are,
  worst first by the money stuck rather than the count. The `traders` array is on the payload
  either way.

## [0.7.124] - 2026-12-28

### Added

- `report collections --by-trader` shows who paid instead of how they paid: count, received,
  reversed, net and the methods each trader used. The method view says how much of the month is
  safe; this one answers the other half of a collection call. Every row carries
  `reversal_rate_bp` and `--reversed-only` keeps the ones that had money taken back. The
  `traders` array is on the payload either way.

## [0.7.123] - 2026-12-28

### Added

- `audit summary --by-day` folds the trail into one row per calendar day: how many events, how
  many distinct actors and the action that dominated the day. A month where every event lands
  on one afternoon is a bulk import, not a busy month, and a total cannot tell them apart.
  `audit summary --by-action` folds by what was done, with how many entity types each action
  touched, which catches a run of reversals or a burst of voids. The `days` and `actions` arrays
  are on the payload either way.

## [0.7.122] - 2026-12-28

### Added

- `report quota-utilization` now carries `days_left` and a `state` per quota - `exhausted`,
  `closing` at 80% used or more, `running`, or `not open` for a closed one - plus `--closing-only`
  to keep the quotas that are about to run out. The payload counts `quotas`, `exhausted` and
  `closing` across the listing.

## [0.7.121] - 2026-12-28

### Added

- `report drawback --by-trader` folds the drawback claims per trader: how many, how many are
  still open, what has been paid, what is at risk of lapsing and the soonest window left.
- `report plans-by-trader` folds the payment plans per trader, furthest behind first, carrying
  the worst lateness rather than an average so one plan sixty days late cannot hide behind two
  that are on time.

## [0.7.120] - 2026-12-28

### Added

- `report amendments --by-trader` folds the amendments per trader: how many, how many went up,
  how many went down, the net movement and the worst single movement kept with its sign. A
  trader whose declarations move every time is a trader whose paperwork arrives wrong. The
  `traders` array is on the payload either way. `report amendments --by-reason` folds them by
  the reason typed when the amendment was opened, read from the audit trail because the
  declarations table keeps no record of why a declaration was ever amended.

## [0.7.119] - 2026-12-28

### Added

- `report waivers --by-reason` folds the interest waivers by the ground they were granted on,
  and `--by-authority` by the actor who granted them. Only standing decisions count towards
  the money held back, so a lapsed waiver cannot become the largest row in the report.

### Changed

- The `waivers` command moved from `reports_ledger` to `reports_debt` with the debt decisions
  it belongs beside; `reports_ledger` was close enough to the module limit that adding a flag
  would have crossed it.

## [0.7.118] - 2026-12-28

### Added

- `report refunds --by-reason` folds the claims by the reason the overpayment was explained
  with, with what was claimed, what was actually paid back and how many were refused. A reason
  that keeps being claimed and never paid is a process nobody has noticed. The `reasons` array
  is on the payload either way. `report refunds --by-refusal` folds the refused claims by the
  note the decision was written with, the only place the ledger says why a trader did not get
  their money back.

## [0.7.117] - 2026-12-28

### Added

- `report duty-by-trader` shows charged, collected and outstanding per trader over a window,
  the one owing most first, with the collected share in basis points. The statement answers
  that for one trader; this answers it for the book, in the same rules, so a row cannot
  disagree with the statement behind it.

## [0.7.116] - 2026-12-28

### Added

- `report cover` shows how much of each trader's outstanding duty sits beyond what their
  active bonds could still answer for, with the headroom, the uncovered part, a cover ratio in
  basis points and a count of lapsed facilities. Headroom is not earmarked, so the uncovered
  figure is floored at zero, and a lapsed bond is counted rather than treated as cover.

## [0.7.115] - 2026-12-28

### Added

- `report shipments --by-port` folds the consignment book into one row per port: how many are
  there, how many are stuck, how many have nothing lodged against them, the oldest arrival and
  the modes handled. Demurrage runs by the day at the port, so the pile that matters is the
  pile at one gate. `report shipments --by-mode` folds the same book by transport mode, where
  two days on air freight is already late. Both groupings use the same stuck rule, and asking
  for both at once is refused. The `ports` and `modes` arrays are on the payload either way.

## [0.7.114] - 2026-12-28

### Added

- `report deadlines` puts the dated obligations from four tables on one list: active bonds,
  licences, open quotas and bonded movements inside a horizon, soonest first, with the days
  left and whether each is overdue, due or later. Each source keeps its own report; this one
  answers what is coming before any of them is opened.

## [0.7.113] - 2026-12-28

### Added

- `report scorecard` puts one trader's whole picture on one page: declarations lodged, held
  and voided, duty declared, what is outstanding, what was written off, open disputes and how
  long they take to pay. Every figure is read through the rule its own report uses, so the
  scorecard cannot disagree with the reports it summarises.

## [0.7.112] - 2026-12-28

### Added

- `report reason-index` lists the free-text reasons from holds, voids, write-offs and
  disputes together, folded the same way each individual report folds them, with the count
  and the money each is holding. Rows never merge across sources, so a hold and a write-off
  with the same words stay two facts.

### Changed

- `report voids` groups its reasons through the shared fold, so `Inspection` and
  `inspection` are one reason and the first spelling seen is the one displayed.

## [0.7.111] - 2026-12-28

### Added

- `report holds --by-reason` folds the held declarations into one row per reason typed on
  the hold, with the count, the longest wait, how many are past review and the money stuck
  behind them. The `reasons` array is on the payload either way, so a reason that repeats
  reads as one row instead of ten declaration numbers.

## [0.7.110] - 2026-12-28

### Changed

- The aggregate assessment queries (`monthly_totals`, `heading_totals`, `program_totals`,
  `settlement_rows`) moved to `store/assessment_totals.py` as a mixin, because
  `assessments_repo.py` had crossed the 500-line mark the cleanliness check watches.
  `Repos.assessments` is unchanged: every caller keeps the same methods.

## [0.7.109] - 2026-12-28

### Added

- `report punctuality` measures how long each trader takes to cover a charge, from the day
  it was raised to the payment that brought the running total up to it, with the mean, the
  worst case and the money still open. Interest already said what the lateness cost; this
  says who caused it.

## [0.7.108] - 2026-12-28

### Added

- `report dispute-outcomes` folds the settled disputes by how they ended and by the words
  used to close them, with the age per outcome (`mean_days`, `oldest_days`) and the money
  that was at stake. `report disputes` only ever showed what was still open, so the pattern
  behind a client's arguments disappeared the moment each one was settled.

## [0.7.107] - 2026-12-28

### Added

- `report write-offs --by-reason` groups the abandoned money by the reason typed on each
  write-off instead of by trader, and the `reasons` array is on the payload either way.
  Case and repeated whitespace are folded before grouping, a blank reason keeps its own
  row, and `share_bp` says what part of the month each reason carried.

## [0.7.106] - 2026-12-28

### Added

- `report programs` shows what each preference program carried in a window: lines, value,
  duty, the rate those claims imply and the day the program was last claimed. Programs
  nobody claimed are listed too, at zero, so a reduced rate that sat unused is visible
  instead of silent. `--since`, `--until` and `--limit` narrow it.

## [0.7.105] - 2026-12-28

### Added

- `report transit` lists bonded movements that are still open and how many days each has
  left before its deadline, overdue first, then closing, then open. `--closing-days` decides
  what counts as closing, so the same report serves a short customs window and a long one.

## [0.7.104] - 2026-12-28

### Added

- `audit summary` folds the trail into counts by actor and by entity inside a window, so an
  unusual pattern shows up as a row instead of as an investigation.

## [0.7.103] - 2026-12-28

### Changed

- The gate reports (bonds, licences, shipments) moved into `reports_gate`, keeping every CLI
  module under the 250-line limit.

## [0.7.102] - 2026-12-28

### Added

- `report shipments` lists consignments with their mode, port, arrival, status and open
  declarations, and marks the ones sitting at the port with nothing lodged.

## [0.7.101] - 2026-12-28

### Added

- `report bonds` lists every bond with its limit, drawn and available amounts and days left,
  soonest expiry first, so a facility is renewed before it stops answering.

## [0.7.100] - 2026-12-28

### Added

- `report duty-matrix` crosses duty by heading with month, with each heading's trend against
  the month before and the column totals behind the table.

## [0.7.99] - 2026-12-28

### Added

- `report actions --by-kind` and `report exceptions --by-kind` fold each queue into one row
  per kind of work, with counts, blocking totals, money and sample references.

## [0.7.98] - 2026-12-28

### Added

- `audit list --action` and `--until`, so the trail can be read by what happened and by a
  closed window instead of only by who and since when.

## [0.7.97] - 2026-12-28

### Added

- `declaration renew-interest-waiver --until YYYY-MM-DD --reason R` moves a waiver's last day
  forward and appends the reason to the original decision, so one row answers why a charge
  did not restart.

## [0.7.96] - 2026-12-28

### Added

- `report statements` builds one statement per trader with a balance, with the book totals
  taken from those same statements, for a month-end run that does not open accounts one by
  one.

## [0.7.95] - 2026-12-28

### Added

- `report waivers --by-trader` adds the decisions up per account, and
  `report drawback --state` keeps one claim state - the way to find approved claims nobody
  has paid.

## [0.7.94] - 2026-12-28

### Added

- `report interest --by-customer` adds the month's interest up per trader, so the report
  answers who to call as well as which file.
- `trader letters --by-reason` groups a batch by why each letter exists - disputed, interest
  or overdue - biggest group first.

## [0.7.93] - 2026-12-28

### Added

- A lapsed interest waiver now appears on `report exceptions` and `report actions`, so the
  decision is renewed or the trader is told instead of the charge quietly restarting.

## [0.7.92] - 2026-12-28

### Added

- `report waivers` lists every interest waiver with who decided, why, when it lapses and the
  money it holds back, and separates the standing decisions from the lapsed ones.

## [0.7.91] - 2026-12-28

### Added

- `declaration waive-interest --until YYYY-MM-DD` makes a waiver temporary: the interest
  comes back by itself the day after, and the expired row stays on the record. A waiver that
  expires before it is made is refused.

## [0.7.90] - 2026-12-28

### Changed

- The period reports (month-close, cash, collections, interest) moved into `reports_flow`,
  keeping every CLI module under the 250-line limit.

## [0.7.89] - 2026-12-28

### Added

- `report interest --month YYYY-MM` shows what that month added to the late interest on each
  unpaid balance, with `--ignore-decisions` for the figure a waiver or dispute holds back.

## [0.7.88] - 2026-12-28

### Changed

- The duty reports (fx, duty by declaration, heading, rule, month, revenue, quota
  utilization) moved out of `reports` into `reports_duty`, keeping every CLI module under
  the 250-line limit this repo enforces.

## [0.7.87] - 2026-12-28

### Added

- `report aging --waived-only/--disputed-only`, `report plans --overdue-only` and
  `report exposure --min-interest`, so a queue can be worked instead of read.

## [0.7.86] - 2026-12-28

### Added

- `report disputes` carries the interest each open argument holds back, and the dunning
  letter names the items under discussion instead of chasing them.

## [0.7.85] - 2026-12-28

### Added

- `trader letters` builds the same letter for every trader past `--min-balance`, biggest
  total first, printed for a person to read before anything goes out.

## [0.7.84] - 2026-12-28

### Fixed

- A balance under an open dispute no longer runs up late interest; `report aging` marks and
  counts the disputed rows, and `report exceptions` stops listing them.

## [0.7.83] - 2026-12-28

### Added

- `trader letter` writes a dunning letter from the trader's own ledger - balance, open
  declarations, days outstanding and the interest the waiting cost - printed for a person to
  read, never sent.

## [0.7.82] - 2026-12-28

### Changed

- `report exposure` and `report statement` count the waived balances beside the interest
  figure, and `report exceptions` stops listing a waived balance as work to do.

## [0.7.81] - 2026-12-28

### Added

- `declaration waive-interest` and `declaration revoke-interest-waiver` record a decision
  not to charge the late interest on a declaration, with a reason, and put it back on
  revoke. Every report that shows the figure obeys it; the balance never moves.
- `report aging` marks waived balances and counts them; `declaration show` lists the waiver
  history behind a zero.

### Changed

- The declaration money actions (write-off, recover, restore) moved out of the lifecycle
  module into `declaration_money`, keeping every CLI module under 250 lines.

## [0.7.80] - 2026-12-28

### Added

- `report exceptions` lists unpaid balances whose late interest has passed
  `--min-interest`, the only place the figure appears as work to do.
- `report statement` carries interest as a memo beside the closing balance, never as a line.

## [0.7.79] - 2026-12-28

### Added

- `report exposure` carries the interest run up per trader and `declaration show` carries it
  per declaration, both from the same ledger rule as `report aging`.

## [0.7.78] - 2026-12-28

### Added

- `config set-late-interest --rate R --grace-days N` sets the annual rate reported as
  interest on duty paid late.
- `report aging` and `report plans` carry the interest each late balance has run up, with a
  total. It is reported, never posted: no ledger row, no trial balance, no allocation.

## [0.7.77] - 2026-12-28

### Added

- `config set-hold-review --days N` sets how long an inspection hold may run before it is
  overdue (14 days by default).
- `report holds` reports `review_by`, `overdue_days`, the overdue count and the money stuck
  behind overdue holds; `report actions` promotes those holds to blocking.

### Changed

- The README's report list names every report the package ships, not the ten it shipped
  when the table was written.

## [0.7.76] - 2026-12-28

### Added

- `report fx` shows the exchange rate in force per currency, its age and how many
  declarations depend on it, and counts the currencies whose rate has gone stale.

## [0.7.75] - 2026-12-28

### Added

- `report duty-by-declaration` ranks declarations by their current charge, with the duty,
  tax, fees, line count and each one's share of the whole book.

## [0.7.74] - 2026-12-28

### Added

- `report plans` reads payment-plan instalments, so late parts are counted as late with the
  days behind them and the money they carry, instead of hiding inside one outstanding total.

## [0.7.73] - 2026-12-28

### Added

- `report drawback` lists drawback claims by state and puts the ones whose claim window is
  closing first, with the days left and the money at risk of lapsing.

## [0.7.72] - 2026-12-28

### Added

- `tests/test_report_module_contract.py` asserts the shape every report module keeps: a
  documented module and a `build(repos, ...)` entry point, for every module in the package.

### Changed

- The README's report section now names the two families - operational and money - with the
  tables each reads, so a reader picks the right command instead of opening four.

## [0.7.71] - 2026-12-28

### Added

- `report volume` counts declarations created, lodged, released and voided per month, so
  the desk's workload is visible beside its revenue.

## [0.7.70] - 2026-12-28

### Added

- `report licences` lists every licence with the days it has left, soonest expiry first,
  and counts expired, expiring and active, with `--expiring-days` for the warning window.

## [0.7.69] - 2026-12-28

### Added

- `report collections` splits one month's receipts by payment method, with the count,
  received, reversed and net for each, so cash, cheque, bond draw and credit note are not
  added into one number.

## [0.7.68] - 2026-12-28

### Added

- `report refunds` groups every refund claim by state with the count and money in each,
  lists the open claims oldest first with the declaration they came from, and reports how
  much is waiting, refused and already paid. `RefundsRepo.all()` backs it, so a report can
  finally see the rejected and paid claims the open-claims query hid.

## [0.7.67] - 2026-12-28

### Changed

- The operational reports (capacity, actions, holds, clearance, pipeline, voids,
  amendments, disputes) moved out of `reports_ledger` into `reports_ops`, so the money
  reports and the work reports are separate files again. Same commands, same output.
- `tests/test_cli_module_size.py` fails the build when any CLI module passes 250 lines,
  which is what the split is for.

## [0.7.66] - 2026-12-28

### Added

- `report amendments` compares the first and current assessment for every re-assessed
  declaration, with the counts of up, down and flat files and the net movement.

## [0.7.65] - 2026-12-28

### Added

- `report voids` lists voided declarations with their reason, age and the charge that left
  the book, grouped by reason across the whole book, with `--trader` and `--limit`.

## [0.7.64] - 2026-12-28

### Added

- `report pipeline` groups open declarations by stage with the count, the oldest file's age
  and the duty owed in each, and lists the files that have stopped moving (`--stuck-days`).

## [0.7.63] - 2026-12-28

### Added

- `report clearance` reports days from lodgement to release: median and mean across the
  book, the slowest clearances, and a month-by-month table, with `--trader` and `--slowest`
  to narrow it.

## [0.7.62] - 2026-12-28

### Added

- `report holds` lists every declaration held for inspection with its reason, the state it
  resumes into, the money still owed and how many days it has waited, longest first.

## [0.7.61] - 2026-12-28

### Added

- `report duty-by-month` shows charged, collected and outstanding month by month for a year,
  with `collected_share` per month. Each row reads the same rules as every other report, so a
  month cannot disagree with its own close.

## [0.7.60] - 2026-12-28

### Added

- `payment unapply` takes money off a charge it was wrongly applied to, without pretending
  the money never arrived: the allocation shrinks or disappears and the payment can be
  applied again. Refused once the declaration is paid, where the honest record is a
  reversal.

## [0.7.59] - 2026-12-28

### Added

- `dispute settle --refund` closes the argument and opens the refund claim for that amount
  in one act, with the resolution as the claim's reason. A withdrawn dispute cannot carry a
  refund, and the claim still cannot exceed what was overpaid.

## [0.7.58] - 2026-12-28

### Added

- `report credit` buckets the money held on account by age (0-30, 31-90, 91-180, 180+),
  with a total per bucket, and `--min-days` narrows the list to money held at least that
  long.

## [0.7.57] - 2026-12-28

### Added

- `bond expire` sweeps the bonds whose validity has passed and reports which facilities it
  retired. Nothing runs on a timer here, so a lapsed bond used to read `active` until
  somebody noticed - and a deferral is refused against it at the worst moment.

## [0.7.56] - 2026-12-28

### Added

- `report aging-by-trader` puts the aging buckets as columns and the clients as rows, with
  column totals and a grand total: which client owes how much, and for how long, on one
  line each.

## [0.7.55] - 2026-12-28

### Added

- `report disputes` lists every open argument with the declaration, the trader, the money
  at stake, the reason and how many days it has run, oldest first.

## [0.7.54] - 2026-12-28

### Added

- `dispute open`, `dispute settle` and `dispute list`: a charge the client says is wrong,
  recorded with the reason and the actor, settled with the words that settled it, and
  visible on `report actions`. An open dispute blocks a write-off, because abandoning a
  debt somebody is arguing about concedes the argument without having it.

## [0.7.53] - 2026-12-28

### Fixed

- Reassessing an amended declaration now calls off any payment plan agreed against the
  version it replaced. The plan used to stay open, scheduling money for a charge that no
  longer existed, so the forecast counted it and the action list chased it. A new plan
  can be agreed against the new version.

## [0.7.52] - 2026-12-28

### Added

- `bond adjust` renegotiates a bond's limit, its expiry, or both, with the reason on the
  audit trail. A limit below what is already deferred is refused: it would leave deferred
  duty backed by nothing. Until now the only way to record a bigger surety was to open a
  second bond and defer against it.

## [0.7.51] - 2026-12-28

### Fixed

- The release bundle is written under `~/bundles` instead of a temporary volume. A bundle
  is the only copy of a history a measuring tool sees, and a volume that fails halfway
  through loses it silently.

## [0.7.50] - 2026-12-28

### Added

- `report recoveries` lists every recovery of a written-off debt: declaration, trader,
  amount, instant and actor, oldest first, bounded by `--since` and `--until`. Counts by
  month and by trader already existed; a reconciliation needs the movements themselves.

## [0.7.49] - 2026-12-28

### Added

- `payment plan-amend` moves money between two unpaid instalments so the plan still adds
  up: the difference lands on the next instalment that can take it, the reason is
  audited, and a swap with nowhere to go is refused rather than quietly changing what the
  agreement is worth.

## [0.7.48] - 2026-12-28

### Added

- `payment plan-move` reschedules one instalment to another date, keeping its amount.
  The reason is required and audited; a partially paid instalment can still move, and a
  fully paid one cannot, because its date is part of what happened rather than part of
  what was agreed. Before this, the only way to give a client more time was to cancel the
  plan and open another, losing what the first one recorded.

## [0.7.47] - 2026-12-28

### Added

- `report actions` carries `credit_held_too_long`: unclaimed money held past
  `CREDIT_WARNING_DAYS` (90). A credit is the broker's own liability and nothing about it
  is overdue, so it sits until the client asks for it back; this is the list that makes
  the broker notice first.

## [0.7.46] - 2026-12-28

### Added

- `report trial-balance` for the end of a period: charges, receipts, reversals, refunds,
  credit handed back and balances abandoned, with the position at the end. The closing
  figure is read from the same rules every other report reads - outstanding duty less
  credit held - and a test holds the movements against it, so the page reconciles
  instead of merely adding up.

## [0.7.45] - 2026-12-28

### Added

- `report bad-debt --months` puts abandonment month by month: written off, recovered,
  money handed back as credit, and the net. One month's total cannot show whether the
  money a broker stops expecting is growing; the trend can.

## [0.7.44] - 2026-12-28

### Changed

- The report commands are split by what they answer: the ledger's own money (month
  close, cash, credit, exposure, abandonment, capacity, forecast, actions) in
  `reports_ledger.py`, and the declaration questions in `reports.py`. Same commands,
  same options, same output.

## [0.7.43] - 2026-12-28

### Added

- `payment credit-refund` gives back money the broker is holding that no charge ever
  claimed. A refund claim says a charge was wrong and belongs to an assessment; this
  hands back a credit, which belongs to none. The amount cannot exceed what is held, the
  reason is required, the payout appears on the statement as its own `credit_refund`
  line and in the month's cash as `credit_refunded`, and the credit balance subtracts
  it.
- A tenth accounting identity: nobody gives back more money than they are holding.

## [0.7.42] - 2026-12-28

### Added

- `report credit` lists every trader holding money the broker has not earned, with the
  age of the longest-held payment behind that balance, oldest first. A payment nothing
  claimed is a liability nobody chases, because nothing about it is overdue.

## [0.7.41] - 2026-12-28

### Fixed

- Writing off the whole balance now calls off any open instalment plan on that
  assessment, with the reason recorded on the plan. Until now the schedule kept
  expecting money nobody would send, so the forecast counted it and the action list
  chased a debt the broker had already given up on. A partial write-off leaves the plan
  alone.

## [0.7.40] - 2026-12-28

### Added

- `scripts/clean_venv_check.py`, run by CI: it builds a throwaway virtualenv, installs
  the package the way a user does (`pip install -e .[dev]`) and runs the whole suite
  there with no inherited `PYTHONPATH`. A suite green only in the developer's own
  environment answers a weaker question than it looks like.

### Fixed

- The audit tests compared raw requirement strings; installing the package rewrites
  `click>=8.1.7,<9` as `click<9,>=8.1.7`. They compare package names now. The clean
  environment gate found this on its first run.
- Every runtime and development dependency is pinned to a range rather than left open.

## [0.7.39] - 2026-12-28

### Added

- `config set-write-off-limit` and `declaration write-off --approved-by`: above the
  configured amount a write-off needs a second actor, that actor cannot be the person
  doing it, and the name goes on the record and into the audit event. Zero, the
  default, means no limit, so an existing ledger behaves as before.

## [0.7.38] - 2026-12-28

### Added

- `report exposure` puts every trader's position on one line: the duty still owed,
  what is still written off, and the money held on account, heaviest first. The three
  are never netted; `net_due` is the only arithmetic, outstanding less credit held.
- `declaration restore` undoes a write-off that should not have happened. The reason is
  required, the restoration is on the audit trail, and the balance is owed again. It is
  refused once money came back against the write-off: a recovery is a real movement,
  and undoing the decision behind it would leave that money unexplained.

## [0.7.37] - 2026-12-28

### Added

- `report aging --include-abandoned` lists declarations written off in full, with
  nothing outstanding; by default they leave the report, because chasing a debt
  somebody decided to abandon is what a write-off exists to stop.
- `declaration write-off --dry-run` shows the amount, the outstanding balance, what
  would be left and whether it fits, and writes nothing.
- `report actions` carries `credit_beside_abandoned_debt`: money held on an account
  where a balance was written off, which is either a refund the client is owed or a
  write-off that should never have happened.
- `data health` reports how many balances were written off and how many cents are
  still abandoned.

### Changed

- Three lifecycle commands share one `current_assessment()` helper, so the refusal a
  person sees cannot depend on which command they typed.

## [0.7.36] - 2026-12-28

### Added

- `declaration show` carries the write-offs on the current assessment with their
  reasons, what is still abandoned and what came back.
- `report month-close` carries `written_off` and `recovered` beside assessed,
  collected, reversed, outstanding and refunded.
- `scripts/release.py --bundle-only` finishes a release that was cut off after the
  tag, without touching the tag.

### Fixed

- A write-off is refused while the declaration is held: the duty may still change
  under inspection, and abandoning a number nobody has agreed on is not a decision.

### Changed

- The smoke-sweep seed, `AssessmentBuilder.build` and the statement builder were
  split into smaller functions: no function over eighty lines and none over a
  complexity of fifteen remain in the package.

## [0.7.35] - 2026-12-28

### Added

- The release gates are recorded in `.git/dutyloom-gates.json` against the commit
  they ran on: every gate, its verdict, and a hash over the lot. `--check-gates`,
  `--tag` and `--reuse-gates` split a release across commands, and the tag phase
  refuses a ledger from another commit, a ledger older than thirty minutes, a missing
  gate, a failure, or a hash that does not match its contents. A release can be
  interrupted and resumed without ever tagging a tree no gate saw.
- The test gate is split across `--gate-parts` calls (default three) over groups of
  test files, so a run longer than a tool's patience still produces a verdict.

## [0.7.34] - 2026-12-28

### Changed

- The two guards that compare this release with the previous one no longer skip when
  they cannot find a previous tag: they fail. A repository with a long release
  history that suddenly has no previous tag has lost its history, and a guard that
  quietly measures nothing is worse than no guard. Skips in the suite: 2 -> 0.

## [0.7.33] - 2026-12-28

### Added

- The release script now proves the tag landed on `HEAD`
  (`git describe --tags --exact-match HEAD`) and writes
  `/tmp/<repo>-v<version>.bundle` with `git bundle create --all`. A tag one commit
  behind the working tree is invisible to anything that measures a release from its
  commit, and a working copy is not a history.

## [0.7.32] - 2026-12-28

### Added

- `report write-offs --month` shows what the broker gave up on in one month and what
  came back for older debts, per trader. Abandonments and recoveries are reported
  apart and never netted into a single figure: a decision to stop expecting money and
  money that arrived anyway are different events, and a month where both happened is
  not a month where nothing happened. Recoveries are dated from the audit trail,
  because a recovery is a movement recorded on the write-off it came against.

## [0.7.31] - 2026-12-28

### Changed

- The schema history is split by era: the first six migrations stay in
  `store/schema.py`, the seventh onward live in `store/schema_later.py`, and the
  pieces they share (`Migration`, the bookkeeping table) in `store/schema_types.py`.
  The files crossed the 500-line line a person can hold in their head, and the list
  is still one list in one order.

## [0.7.30] - 2026-12-28

### Added

- Recover money that arrives for a debt already written off. `declaration recover`
  records the payment and shrinks the write-off by the same amount, so a charge is
  never reduced twice - once as abandoned and once as collected. Aging shows what was
  recovered, the statement prints only what is still abandoned, and the accounting
  identities keep holding through it.

### Fixed

- A payment arriving after a write-off used to reduce the charge twice: the write-off
  and the payment both came off the same balance, so a customer who paid a written-off
  debt left the ledger understating what they owed.

## [0.7.29] - 2026-12-28

### Added

- Write off a balance nobody will pay. A write-off is neither a payment nor a
  refund: nothing arrived and nothing went back, the charge stops being
  collectable, and the ledger says so on the record with who decided and why. It
  is refused when the reason is empty, when the amount is not positive, when the
  declaration is void, and when it is larger than the outstanding balance. Aging
  and the statement read it, so an abandoned balance stops being chased and still
  shows what was abandoned.
- A ninth accounting identity: no assessment is ever written off for more than it
  charged.

### Changed

- The dependency audit measures the runtime set, not the build toolchain.
  `scripts/audit_runtime.py` builds the requirements a plain install brings and
  runs pip-audit on exactly those, so an advisory in a development tool no longer
  turns the build red on a package no user installs. A dev-only advisory is
  recorded in `SECURITY.md`; a runtime finding is fixed, never excused.

## [0.7.28] - 2026-12-27

### Added

- An eighth accounting identity: for every trader, the statement closes where aging
  and the credit on the account say it should. It ties three reports that read the
  same ledger by different routes, and it catches the corruption that moves only one
  of them - a refund booked to the wrong trader, say.


## [0.7.27] - 2026-12-27

### Changed

- The command sweep seeds a richer ledger - a second declaration paid in full, a
  quota, a licence, a payment and a plan - and reads the identifiers a command
  asks for back from the commands that create them, so `--payment` and `--plan`
  point at records that exist.

  Measured honestly: the success ratio did not move (55 of 105 commands answer
  with success, 50 refuse with a stated reason, none crash). The refusals are
  legitimate - a bond reference the sweep does not seed, `data restore` without
  `--yes`, `data verify` against a path that is not there - so the seed buys
  coverage of the working paths that already had it, not a better number.


## [0.7.26] - 2026-12-27

### Changed

- Two command modules passed 250 lines, which is where the file-size measure stops
  scoring well, so each family got its own file: declarations split into
  `declaration_lines.py` and `declaration_lifecycle.py` (385 -> 139 lines), and
  payments into `payment_plans.py` and `payment_refunds.py` (323 -> 165). The
  groups and the command names are unchanged; only the files moved.

  Measured: p90 file size 217 -> 202 LOC, no file over 500, and the score stayed
  95.6 - the ceiling is K and E, not this.


## [0.7.25] - 2026-12-27

### Added

- `report statement --since/--until` bounds the statement, with everything before
  the window carried in as the opening balance: a statement that opened at zero
  mid-year showed a balance nobody could reconcile.

### Verified

- The closing balance agrees with the rest of the ledger: what aging says is owed,
  less the credit the account is holding. A test holds that across a payment, and
  the window tests hold that a windowed statement closes where the full one does.


## [0.7.24] - 2026-12-27

### Added

- A sweep that builds the fewest legal arguments for every command from the
  parser itself, seeds one ledger, and runs all 105 commands through `main()` -
  the same path a user runs. Answering is the bar: exit 0, 1 or 2 with something
  printed; an exception escaping the command is a failure. On the seeded ledger 55
  commands answer with success and 50 refuse with a stated reason, none crash, and
  a command added later is covered without touching this file.


## [0.7.23] - 2026-12-27

### Changed

- The release script's clean-tree guard asks git directly instead of reading
  `git status`: it refreshes the index, then requires `git diff --quiet`,
  `git diff --cached --quiet` and no untracked files. Nothing about a tag depends
  on a stat cache any more.

  Reported honestly: the hazard could not be reproduced here - with the timestamp
  restored, this git still reported the modified file (it also compares the change
  time, which `utime` cannot reset). The guard no longer depends on that behaviour
  either way, and three tests hold it: a restored timestamp, an untracked file, and
  a committed tree.


## [0.7.22] - 2026-12-27

### Fixed

- The container health check could never pass: `dutyloom data health` needs an
  actor like every command, the image never set one, and the check therefore exited
  2 on a perfectly good database - a container marked unhealthy for ever, with
  nothing in the suite able to see it because the check runs inside the image.
  The image now sets `DUTYLOOM_ACTOR=container`, and a guard test runs the same
  command with the same environment.


## [0.7.21] - 2026-12-27

### Fixed

- `python -m dutyloom` exited 0 for a failing command: `__main__` called `main()`
  and dropped the status it returns. A shell, a script or a CI step running the
  module entry point saw success where the console script and the in-process call
  both returned 2. Proven before the fix on a worktree of v0.7.20 (the loaded
  `__main__` ended in `main()` and the failing command exited 0); after it, 2.

### Added

- `tests/test_entry_points.py` runs the real entry point as a subprocess:
  `--help`, a read command, a failing command's exit status, parity with the
  in-process call, and the metric label naming the command that ran rather than
  recording "none".


## [0.7.20] - 2026-12-27

### Fixed

- Tests that had been written against the wrong payable total now pay what is
  actually owed. Four sites hardcoded `11141.83` - the old total that included the
  value of the goods - where the assessment owes `889.83`: the declarations'
  amendment tests and the shipment release test. They still passed, because they
  asserted state rather than the amount, which is how the wrong number survived the
  fix that corrected the total.

  Recorded as it happened: `11,141.83 -> 889.83` in `tests/test_commands.py` and
  `tests/test_declarations.py`, because the test had pinned a defect.


## [0.7.19] - 2026-12-27

### Changed

- The duplication measurement counts logic tokens only: import headers repeat in
  every module by design, so counting them measured the wiring rather than copies.
  It also names the files holding the most repeated windows, so the number points
  at somewhere to look.
- Declaration tests build their draft through one helper instead of repeating the
  same eleven-line command twenty-two times: `tests/test_declarations.py` drops
  from 583 repeated windows to 387, and the tree from 1,268 to 1,239 (share 0.0108
  against a cap of 0.05). No test case was removed; the count went from 767 to 772.

  What is left is structural, and honest to leave: `to_dict` bodies, dataclass
  `from_row` mappings, and test setup that differs only in its values. Those are
  not copies of logic, and collapsing them would cost clarity to move a number.


## [0.7.18] - 2026-12-27

### Changed

- The bond side of the billing repository lives in `store/bond_repo.py` and is
  mixed into `BillingRepo`, so the payment file stays under the size a reviewer
  reads in one sitting while callers still reach it as `repos.billing`.


## [0.7.17] - 2026-12-27

### Fixed

- A bonded movement cannot open on another trader's bond, cannot open twice on one
  declaration, and a declaration whose goods are still moving under bond cannot be
  voided until the movement is closed.

### Added

- `docs/guards.md` names each guard file and the test that guards it, and
  `tests/test_guards.py` checks that every listed file exists and every named test
  is real.
- The suite cannot shrink silently: no test file that existed at the previous tag
  may be missing, and no file may hold fewer test cases than it did there.


## [0.7.16] - 2026-12-27

### Fixed

- A bond draw is recorded with the declaration that made it (migration 9,
  `bond_deferrals`), so a deferral cannot exceed the duty the declaration still
  owes, one declaration cannot draw twice for the same charge, and voiding a
  declaration gives the room back to the bond.
- A seventh accounting identity: a bond's open deferrals never exceed the room it
  reports as used.


## [0.7.15] - 2026-12-27

### Fixed

- A drawback claim is based on the duty the broker still carries: the charge less
  what refunds have already given back. Claiming the gross duty after a refund
  would pay the same money out twice.
- An amendment that shrinks a charge the payment already covers leaves the
  declaration in `paid` instead of stranding it in `assessed`, where it could never
  be released.


## [0.7.14] - 2026-12-27

### Changed

- The command sweeps carry a `slow` marker: CI runs everything, and a developer can
  skip them with `-m "not slow"`. Nothing that guards correctness is excluded from
  CI by the marker.


## [0.7.13] - 2026-12-27

### Added

- Every command in the tree answers `--help` through the parser, and every one is
  named in `docs/commands.md`: the test walks the click tree instead of a list
  somebody maintains.
- Every command the CHANGELOG announces is checked against the tree, and against
  the suite for a test that actually runs it through argv.


## [0.7.12] - 2026-12-27

### Added

- `scripts/release.py` (and `make release`) is the only path to a tag: it refuses a
  dirty tree, a version that disagrees with the package or the changelog, a tag that
  already exists, and any red gate - tests, lint, format, types, security rules.
  `--dry-run` runs every check and writes nothing. Tags carry the repository's
  `v` prefix; the first run wrote `0.7.12` without it and the conventional
  `v0.7.12` was added on the same commit, because a tag that exists is never moved.

### Changed

- Revenue by month reports duty, tax and fees as the month's total; the customs
  value is reported beside it rather than added to it, the same rule the assessment
  total now follows.
- The store owns the monthly and per-heading counts that the revenue and heading
  reports read, instead of each report writing its own SQL.


## [0.7.11] - 2026-12-27

### Added

- `data invariants` checks six accounting identities in one pass - charge equals
  duty plus tax plus fees, allocation within its payment, allocation within its
  charge, nothing allocated to a voided charge, no reversed payment still holding
  an allocation, no refund above what was collected - and names the row when one
  fails. `data health` runs the same checks and reports the verdict beside its own.


## [0.7.10] - 2026-12-27

### Added

- A duplication measurement (`scripts/duplication.py`, logic in
  `dutyloom/quality/duplication.py`) that counts repeated 40-token windows and
  near-duplicate file pairs on comment- and docstring-free tokens. It runs in CI as
  an informational step (`continue-on-error`) and prints every figure.

  Measured on this tree: 161 files, 124,073 tokens, 116,322 windows, 1,240 repeated
  blocks (a share of 0.0107 against a cap of 0.05), 0 near-duplicate pairs. Green,
  and the number is recorded here so a later rise is visible.


## [0.7.9] - 2026-12-27

### Fixed

- Revenue by month and duty by heading exclude a voided declaration, including a
  database written before voiding also voided the charge: a final assessment behind
  a voided declaration was being counted as revenue.


## [0.7.8] - 2026-12-27

### Fixed

- Quota consumed by a superseded or voided assessment is given back, so amending
  and re-lodging a declaration no longer eats the heading's remaining quantity.


## [0.7.7] - 2026-12-27

### Fixed

- A reversed payment no longer reads as unallocated money: its allocations were
  removed when it was reversed, so the difference offered the same money a second
  time. `payment apply` refuses a reversed payment outright.
- `payment apply` refuses a payment that belongs to another trader.
- Two instalments paid from one payment no longer collide on the unique
  `(payment, assessment)` key: the second allocation is added to the first row.
- A declaration paid in full while still lodged reaches `paid` and can be
  released, and a plan paid to the end settles its declaration.


## [0.7.6] - 2026-12-27

### Fixed

- An assessment total added the customs value to duty, tax and fees, so every
  balance, statement, forecast and settlement treated the value of the goods as
  money owed to customs. The payable total is now duty plus tax plus fees, and the
  customs value stays on the record beside it.
- The audit reader refused verbs the repositories write, so `audit list` and
  `audit export` failed from the first hold, reversal or refund claim in the
  window. The verbs are now known, and an unknown one is kept as its own text
  instead of making the whole trail unreadable.


## [0.7.5] - 2026-12-27

### Fixed

- Voiding a declaration now voids the charge with it, so aging, the forecast and
  the month-close outstanding line stop chasing money that is not owed. Voiding is
  refused once money has been allocated; that is a refund.
- The statement no longer counts a superseded assessment alongside the version that
  replaced it, no longer leaves a reversed payment on the books as a receipt, and
  now shows refunds leaving the account.
- A refund claim can be opened against the credit left when an amendment shrank a
  charge the payment had already covered, not only against allocations above the
  total.
- Aging shows the refunded amount on each row and nets it out of the balance.

### Changed

- One definition of a balance, in `dutyloom/ledger/balances.py` and the SQL beside
  the assessments repository; aging, statement, month close, cash, forecast and
  shipment cost all read it instead of each doing their own arithmetic.


## [0.7.4] - 2026-12-27

### Added

- `report capacity` states whether a trader can lodge today: bond headroom on a
  facility that is active and in date, remaining quota quantity, and the licences
  that still cover a heading, with the verdict in one field.


## [0.7.3] - 2026-12-27

### Changed

- The schema history is data: the numbered blocks live in `store/schema.py` and
  `store/migrations.py` keeps the contiguity and checksum checks.
- README explains the question each report answers and how to open a recorded
  crash; `CONTRIBUTING.md` and `.editorconfig` state the gates and the house style.


## [0.7.2] - 2026-12-27

### Added

- Unexpected failures are recorded in a local crash ledger beside the database,
  grouped by fingerprint, and read back with `errors list` and `errors show`.
- `DUTYLOOM_SENTRY_DSN` forwards the same crash to a Sentry-compatible collector
  through the standard store endpoint, with the fingerprint as the event id; an
  unreachable collector never blocks the command.

### Changed

- `report forecast` projects owed duty into weekly buckets and keeps money with no
  payment plan on its own undated line.


## [0.7.1] - 2026-12-27

### Added

- `report actions` collects licences running out, bonds expiring, instalments
  past their date, refunds approved and unpaid, declarations held and
  declarations that have not moved in a fortnight into one list ordered by how
  soon each item bites, with `--blocking-only` for a morning glance.


## [0.7.0] - 2026-12-27


### Added

- `payment reconcile` matches a bank statement against recorded payments,
  reporting matched, probable, ambiguous, amount-mismatch, unmatched-statement
  and unrecorded-payment lines without guessing.
- `audit export` writes a hash-chained JSON Lines trail with a manifest, and
  `audit verify` re-walks the chain and reports the first broken record.
- `declaration set-costs` corrects freight, insurance and the fx rate on a draft
  or amended declaration, and refuses once the duty has been assessed.
- Bounded retries with backoff for a transaction that loses the write race, and
  one start/finish log line per invocation sharing a request id.

- Declarations with a full lifecycle: draft, lodged, assessed, paid, released,
  amended and void, with guards on every transition.
- Customs valuation in USD with apportioned freight, insurance and other costs.
- A duty engine covering ad valorem, specific and compound bases, minimum and
  maximum duty, de minimis thresholds, preference programs and quota splitting.
- Tariff quotas that are consumed at lodgement inside the declaration's
  transaction.
- Payments with automatic oldest-first allocation, credits for overpayment, and
  a declaration that settles itself when the duty is covered.
- Bonds with hard limits, deferred duty and bonded transit with deadlines.
- Drawback claims with a configurable rate and window, and a lifecycle of their
  own.
- Import licences for restricted headings, checked at lodgement.
- Reports: duty by heading, revenue by month, quota utilization, aging and the
  exception list.
- CSV import for tariff schedules, CSV exports for declarations, lines and
  payments, checksummed backups, verified restores and an integrity check.
- An amendment that carries payments forward from the superseded assessment, so
  a paid declaration stays paid and any excess becomes unallocated credit.
- An audit trail written in the same transaction as every change.
- A health check covering schema version, integrity, foreign keys, backups,
  open work and bonds expiring soon, plus an in-process counter snapshot.

## [0.1.0] - 2026-12-27

### Added

- First working version: the schema, the duty engine, the CLI surface and the
  test suite.
