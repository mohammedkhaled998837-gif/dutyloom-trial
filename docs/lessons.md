# Lessons

One line each: the mistake | its sign | its fix. New lines go at the bottom; nothing is deleted. The
ones that can be caught by code are caught by `gate.py` and by the guards in `tests/`.

| The mistake | Its sign | Its fix |
| --- | --- | --- |
| A workflow step name with a colon, unquoted | `ci.yml is not valid YAML`; GitHub starts no job at all | Quote the name: `- name: "Dependency audit: ..."` |
| A dependency that only one platform needs, left out | `ZoneInfo` refuses every zone on Windows: "unknown timezone" | `tzdata; platform_system == 'Windows'` in the dependencies |
| The lockfile left behind by a version bump | `uv lock --check` reports the recorded version, not the shipped one | `uv lock` after `pyproject.toml` moves, in the same commit |
| A column coerced by hand | a corrupt row reads as a smaller number instead of as a corrupt row | `int_of` / `text_of` from `spec.common`; `tests/test_row_reading_rule.py` |
| A month window cut in UTC on a desk that is not | a receipt at 00:10 on the first counted in the month before | the window takes the operator's timezone and says which one: `MonthWindow`, `DayWindow` |
| A preview that only reads | the preview refuses what the write accepts, or promises what it refuses | `plan_or_apply`: the write itself inside a savepoint |
| A rule copied into a second caller | the two drift, and only one of them is tested | move it down to the one place that writes (`duty.quota_lowers_the_charge`) |
| A plan flag written by every caller | one door marks the envelope, another a row, a third forgets | the emitter writes it once: `tests/test_plan_flag_has_one_writer_guard.py` |
| An allowlist of names where a rule belongs | the sixth export fails a guard until somebody remembers | allowlist the prefix, and test that it still matches something |
| A tag created before the tree was finished | the next commit leaves HEAD past the tag, and moving the tag is forbidden | run every gate, including `format`, on the exact tree, then tag the commit that is HEAD |
| A cap applied before the filter | the sweep reports money applied while the queue still holds money | filter in the query: `unapplied_all(trader_id=...)`, `payments_in_window(limit=None)` |
| A total read off a page | a bond closes with money still deferred under it | `store/sql.limit_tail`; a sum asks for every row, a screen asks for a page |
| A figure clamped at zero | an account the desk owes reads as settled | keep the sign: `ExposureLine.net_due`, the statement's closing balance |
| A claim worth nothing that still holds the assessment | the duty behind it can never be claimed | refuse at the door that opens it: `drawback.check` at a zero rate |
| A licence that overlaps one from the same authority | two answers to which reference a line must cite | refuse the second, naming the first: `LicencesRepo.overlapping` |
| A charge stamped with the wall clock | March's file reports in December, and the month shows money collected against nothing | `declaration lodge --lodged-at`, and the assessment carries the same instant |
| A refund recorded with the sign of a receipt | a trader holding a hundred reads as owed two hundred, and the reports disagree | sign follows what the movement does to the balance: `reports/statement._credit_refunds` |
