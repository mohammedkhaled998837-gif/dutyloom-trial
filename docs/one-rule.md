# One rule, one place

Most of this tool's bugs were not wrong rules. They were the same rule written twice, in two
callers, drifting apart: a dry run that refused what the write accepted, a report that counted a
day on one calendar and a command that counted it on another, a store that let a negative rate in
while the command in front of it refused it.

The fix is always the same shape, and it is worth naming because it is the review question:

- **Move the rule down to the place that writes.** A check in three command modules belongs in the
  service; a check in the service and the store belongs in the store; a check the store needs but
  cannot reach because it may not import the domain belongs in a module both may import
  (`money`, `rates`, `clock`, `store/sql.py`).
- **Keep the sentence with the action, move the check to the rule.** `validation.require_reason`
  knows that a reason has to be there after trimming; the caller still says "closing a bond needs
  a reason: the file has to say why the room is gone", because that sentence names what the broker
  was doing.
- **A dry run is the real write inside a savepoint.** Not a second validator: `repos.session
  .savepoint()` and the same call the write makes, rolled back. Anything else is a second rule.
  `cli.common.plan_or_apply` is that sentence in code, and it is also where the answer learns to say
  `dry_run: true`: the flag is added by the emitter, not by each door remembering to add it. A door
  that branches on `if dry_run:` and opens a *read* session has stepped outside this, which is why
  `tests/test_preview_runs_where_the_write_runs_guard.py` refuses it.
- **A refusal is an error with a code, never a bare exception.** `click.ClickException` exits 1
  with a sentence and nothing for a `--format json` caller to read; a `DutyloomError` carries the
  code, the details and the exit the rest of the tool uses.

The table below is what those rules became, so a later change has one place to look.

| Question | The one place |
| --- | --- |
| What day is it, and what day is that instant on? | `clock.day_of`, `clock.elapsed_days`, `Session.today()` |
| What is still owed on this charge? | `ledger.balances.balance_for` |
| May this declaration's lines change? | `spec.declarations.Declaration.is_editable` |
| Does a payment settle this declaration? | `spec.declarations.Declaration.owes_the_money` |
| Is this plan cancelled, or paid out? | `PaymentPlan.require_not_cancelled`, `require_next_due` |
| How much can this instalment still take? | `Instalment.require_take` |
| Is this money positive, or merely not negative? | `money.require_positive`, `require_not_negative` |
| Is this rate a rate? | `money.refuse_negative_rate`, `rates.require_positive_rate` |
| Is this reason present? | `validation.require_reason` |
| Is this day a day, this period a period? | `validation.require_day`, `require_period` |
| Is this reference, code or number one we know? | `*.require_by_reference`, `require_by_code`, `require_by_number` |
| Has this bond run out? | `spec.billing.Bond.expired_at`, `expired_on` |
| Which declarations have been sitting too long? | `domain.staleness.stale_declarations` |
| Are the documents a regime asks for all filed? | `declaration_guards.document_readiness` |
| May this file be written over? | `io.paths.require_writable` |
| How is a column of a query read? | `spec.common.int_of`, `text_of`, `instant_of`, `optional_text_of` |
| Which windows does the suite run in, and which already passed? | `scripts/gate.sh` |
| Does a day of real commands put the right dates and totals on the page? | `scripts/workday.py` |
| Does a report read the whole book, or a page it calls a total? | `scripts/scale_check.py` |
| What is left on a charge, in SQL and in Python? | `store.assessments_repo.REMAINING_CENTS`, `ledger.balances.balance_for` |
| Would this draft lodge, and what would it be charged? | `domain.lodgement_preview.LodgementPreview` |
| Which assessment does this declaration stand on? | `cli.common.current_assessment` |

## The plan is the run

Every command that changes the book offers `--dry-run`, and the plan is the real write inside
`repos.session.savepoint()`, rolled back: `cli.common.plan_or_apply(repos, dry_run, action)`. A
second validator would be a second rule, and the two would drift the first time one of them learned
something the other did not.

The shape to keep:

```python
with app.write() as repos:
    plan, today = plan_or_apply(repos, dry_run, lambda: (service.cancel(plan_id), repos.today()))
payload = describe(plan, today)
payload["dry_run"] = dry_run
```

Two things matter in that shape. The report is built from the value the write returned, inside the
savepoint, so a plan says what the change *would* leave rather than what is still there. And the
refusals come from the same call, so a plan cannot accept what the write refuses.

`tests/test_write_door_plan_guard.py` reads every command callback and fails when one opens a write
session without a `--dry-run`. The only entries it allows are the five `data export-*` commands,
which write the file the caller named rather than a row in the book.
