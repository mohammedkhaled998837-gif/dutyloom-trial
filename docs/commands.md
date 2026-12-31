# Command reference

Every command accepts the global flags `--db`, `--actor`, `--format` and
`--page-size`. Exit statuses are `0` (answered), `1` (negative or partial)
and `2` (unusable input or environment). Every failure prints a stable error
code; the full list is in `src/dutyloom/errors.py`.

`--format` is `table`, `kv`, `json` or `csv`. `kv` prints one record as a column of field and
value: a declaration has twenty-six fields, and as a single table row they wrap to a character a
line. A report whose fields are themselves records (`report cash` groups received money into a
count and a total) prints as key/value by default for the same reason, and `--format json` keeps
the structure exactly as the domain produced it.

### `dutyloom trader add`

Register a trader.

`--dry-run` registers him and rolls it back.

Exit: 0 created; 2 duplicate code.

### `dutyloom trader letter`

A dunning letter for one trader, built from their own ledger: the statement balance, the
open declarations with how long each has been outstanding, and the interest the waiting has
cost - so the words and the figures cannot disagree. It is printed, never sent: `--greeting`
replaces the opening line, and a trader who owes nothing gets an error rather than a letter
demanding zero.

Exit: 0 written; 2 refused (nothing owed, or no such trader).

The letter names the items under discussion separately and does not chase them, because a
disputed charge runs up no interest: the paragraph says so, so the trader is not left to
wonder why one line carries a charge and no cost.

### `dutyloom trader letters`

One letter per trader who owes at least `--min-balance` (default: any balance at all),
biggest total first, capped by `--limit`. The same text `trader letter` prints, batched for
the morning's pile - and still printed rather than sent, so a person reads each one before
anything leaves.

`--by-reason` groups the pile instead of listing it: each letter says why it exists -
`disputed` (an argument is open), `interest` (the balance has run up a charge) or `overdue`
(neither) - and the groups come back biggest first, because the pile is worked one reason at
a time.

Exit: 0 written.

### `dutyloom trader list`

List traders with filters.

Exit: 0 answered.

### `dutyloom trader show`

Show one trader with licences and bonds.

Exit: 0 answered; 2 unknown code.

### `dutyloom trader hold`

Freeze a trader.

`--dry-run` holds him and rolls it back.

Exit: 0 changed.

### `dutyloom trader release`

Lift a hold.

`--dry-run` lifts the hold and rolls it back.

Exit: 0 changed.

### `dutyloom trader update`

Change contact details.

`--dry-run` changes the details and rolls them back.

Exit: 0 changed.

### `dutyloom trader credit-limit`

Set or clear the ceiling on the duty a trader may owe at once, and read the position against it:
the exposure, the room left and whether the trader is already past it. A broker carries its
clients' duty until they pay, and that carrying is a commercial fact agreed with the trader, so it
lives on the trader rather than in the tariff.

The ceiling has one consumer that matters: `declaration lodge` refuses a lodgement once the trader
owes at or above it, so a trader who has stopped paying cannot keep adding declarations. Paying the
duty down brings the exposure back under the ceiling and lodgements go through again. A ceiling set
below what the trader already owes is refused - it would block every lodgement from the moment it
was written - and so is zero, which is a clear rather than a ceiling.

`--dry-run` sets the ceiling and rolls it back.

Exit: 0 set, cleared or read; 2 no ceiling, a zero or negative ceiling, or one below the exposure.

### `dutyloom trader statement`

A trader's account for a period on one page: what they owed when it started, what was charged,
what came in, and what they owe now.

`--from` and `--to` are ISO-8601 instants. The charges are the assessments finalised in the window -
a superseded assessment is not what a declaration owes, so it is left out - and the payments are the
ones that were not reversed. Each charge names the declaration it was assessed on, so the trader can
find the paper behind the line.

The opening is worked out, not stored: closing less charges plus payments. It comes out the same on
every statement for the same trader and period, and it always adds up to the balance
`dutyloom trader balance` shows.

Exit: 0 statement; 2 an unknown trader, or a period that ends before it starts.

### `dutyloom trader find`

Find the account somebody is ringing about, by code, name, tax id, email or notes.

The phone rings with a name, not a code, and the answer the desk needs is not only who the trader is
but whether they can declare today and where they stand. Each row carries `matched` (which fields the
text hit), the status and `can_declare`, and the position read from the same rules the balance uses -
outstanding, credit held and the net.

Exit: 0 searched, whether or not anything matched; 2 an empty search or a limit below one.

### `dutyloom trader balance`

One trader's whole position in a single answer: the duty outstanding, the credit the broker is holding
for them, the net of the two, what is under an open dispute, what has been written off and left
unrecovered, and what is still to come on payment plans.

The number a trader asks for on the phone is net, and reading it from four places at once is how two
reports end up disagreeing. The figures come from the same rules the reports use: outstanding from
the assessments, credit from the payment ledger, and the rest from the records that own them.

Exit: 0 read; 2 unknown trader.

### `dutyloom trader duty`

Outstanding duty for a trader.

Exit: 0 answered.

### `dutyloom tariff quote-file`

Quote every line of an invoice-shaped CSV, with what the lines come to.

The required columns are `heading`, `quantity` and `unit_price`; `origin`, `program` and
`certificate` are optional and are passed to the same rule `dutyloom tariff quote` uses, row by row.
A trader sending a list of goods wants one answer, not twenty commands.

`value` and `duty` are the sums of the quoted lines rather than a second calculation, so they cannot
disagree with the rows above them. A row that cannot be read names its own line number and stops the
file. Nothing is written to the book.

Exit: 0 quoted; 2 a bad row or a file that cannot be read.

### `dutyloom tariff quote`

This prices a hypothetical line under the current schedule. For an amendment, use
`declaration quote --declaration NUMBER` to see the original schedule applied to the edited lines.

What one line of goods would be charged, before there is a declaration.

A trader rings before the goods ship: five hundred of something from a named origin, and is it worth
claiming the preference. The quote reads the same rules the assessment uses - de minimis, the basis,
the floor and the ceiling, the preference program and the quota open today - and says which of them
applied, so the answer can be shown to the trader and checked later. Nothing is written: a quote is a
question, not a declaration.

`--program` with `--origin` tests a preference claim; a program that does not apply comes back with
the reason in `note` rather than a refusal, because the reason is the answer. `--certificate` supplies
the reference a program asks for.

Exit: 0 quoted; 2 an unknown heading or program, a zero quantity, or a negative price.

### `dutyloom tariff add`

Add a heading to the schedule.

`--dry-run` adds the heading and rolls it back.

Exit: 0 created; 2 duplicate or invalid.

A restricted heading must name the authority that issues its licence. The rule is kept by the
store rather than by this command, so a schedule loaded with `data import-tariff` is held to it
too: a heading whose licence nobody issues is refused whichever door it comes through.

The rate the basis uses is asked for: `--ad-valorem` for an ad valorem heading, `--specific` for a
specific one, and both for a compound one. An exemption is written as `--ad-valorem 0%`, so a
heading that charges nothing is a heading somebody made free on purpose rather than one whose rate
was never typed.


### `dutyloom tariff list`

List headings.

Exit: 0 answered.

### `dutyloom tariff show`

Show a heading with its quotas.

Exit: 0 answered; 2 unknown code.

### `dutyloom tariff set-duty`

Record new duty terms from the time of the change. Earlier terms remain available for
corrections. Use `--ad-valorem`, `--specific`, `--min-duty`, `--max-duty` or `--de-minimis`
to change the corresponding terms. Omitted terms keep their values. When changing `--basis`,
provide the rates that the new basis requires.

Setting a heading that charges a rate to 0% needs `--confirm-free`: making goods free is a
decision, and the desk should not discover it on the next shipment.

`--dry-run` changes the terms and rolls them back.

Exit: 0 changed.

### `dutyloom program add`

Register a preference program.

`--dry-run` registers the program and rolls it back.

Exit: 0 created; 2 invalid.

### `dutyloom program show`

One preference program with its agreement, reduced rate, origins, period, `days_left` and `usable` -
active and inside its period, which is the question a line claiming it asks - plus how many quotas
sit under it and how much room they have left in total.

Exit: 0 answered; 2 no program with that code.

### `dutyloom program extend`

Move a program's last day forward when the agreement is renewed. The period is the part an authority
moves; the rate and the origins stay, because an extension is a new end date on the same rate rather
than a second program with the same code - two rows would split the claims between them and make
every report of what the program saved read half the story. An extension that would not move the
last day forward is refused, and the old and new dates go on the program's audit trail.

`--dry-run` moves the last day and rolls it back.

Exit: 0 changed; 2 bad date or the last day would not move forward.

### `dutyloom program list`

List preference programs.

Exit: 0 answered.

### `dutyloom program activate`

Make a program eligible again.

`--dry-run` activates it and rolls it back.

Exit: 0 changed.

### `dutyloom program deactivate`

Stop a program granting preference.

`--dry-run` stops it granting preference and rolls it back.

Exit: 0 changed.

### `dutyloom quota open`

Open a quota for a heading and period.

A quota is a reduced rate for a quantity, so a line that does not claim it pays the heading's own
rate. The lodgement says so in its notices: when the quota covered only part of a line, and when
an open quota covered the heading and the line claimed none of it. Nothing refuses the lodge for
that - the desk may have meant the full rate - but the charge never leaves it unsaid.

`--dry-run` opens the quota and rolls it back.

Exit: 0 created; 2 invalid.

### `dutyloom quota list`

Quotas with their remaining quantity, narrowed by `--heading`, `--state` (`open`, `exhausted`,
`closed`), `--program` and `--on-day`. A list of every quota ever opened is not a working view: the
desk asks for the ones still open, or the ones a program's reduced rate depends on, or the ones
covering the day being lodged.

Exit: 0 read; 2 an unknown heading or program, or a day that is not an ISO date.

### `dutyloom quota show`

One quota with its heading, its `remaining` room, whether it is `exhausted` and the `days_left` in
its period. A quota is a ceiling on a reduced rate, so the two questions at the desk are how much is
left and how long there is to use it.

Exit: 0 answered; 2 no such quota.

### `dutyloom quota extend`

Move a quota's last day forward when the authority extends it. The period is the part an authority
moves: an extension is a new end date on the same ceiling, not a second quota, because a second one
would leave the first's usage in the old period and the trader's room split across two rows - which
is how a heading runs out twice. The first day and the usage stay as they were, an extension that
would not move the last day forward is refused, and a closed quota is refused rather than reopened.
The old and new dates go on the quota's audit trail.

`--dry-run` moves the last day and rolls it back.

Exit: 0 changed; 2 bad date, the last day would not move forward, or a closed quota.

### `dutyloom quota reopen`

Open a closed quota again when it was shut by mistake: closed against the wrong heading, or
suspended and then reinstated by the authority. Without a way back the only cure is a second quota
for the same heading, which splits the usage across two rows and makes the utilisation report read
half the story.

A quota whose period has already ended stays shut: the ceiling belongs to a period, and opening it
again would claim room for goods entered after it closed - open a quota for the new period instead.
The room left is whatever it was before the close, and a reason is required and stays on the audit
trail.

`--dry-run` reopens it and rolls it back.

Exit: 0 reopened; 2 not closed, period ended, no reason, or unknown quota.

### `dutyloom quota usage`

An amendment keeps the existing draw up to the corrected quantity. Additional units
can use room left in the original period even after it has ended. Reducing the quantity
returns excess units to that period. Room freed by another filing does not reprice
units already charged at the full rate.

One quota with the declarations that took room off it, newest first: each line's declaration, its
state, the trader, the heading, the quantity and the duty. The utilisation report says how much of a
quota is gone; this says who took it, which is the question a desk arguing with a trader about a
heading that ran out actually has.

Only current assessments count, so an amended declaration appears once with the version that stands,
and the quantities listed add up to `consumed_by_listed` beside the quota's own used quantity.

Exit: 0 read; 2 unknown quota.

### `dutyloom quota release`

Hand room back to a quota when the consumption behind it was wrong: a line moved to another
heading, a declaration deleted outside the tool, an opening balance entered too high. Lodging
consumes quota and the release that follows a void or an amendment is automatic, so this is for
the consumption the ledger still holds and the file no longer supports. Without it the heading
reads short for the rest of the period and a trader is refused a reduced rate they are entitled
to.

It is a correction, not a discount: it refuses a closed quota, refuses a release larger than the
quantity in use, and needs a reason that stays on the audit trail beside the quantity. Releasing
room on an exhausted quota reopens it.

`--dry-run` hands the room back and rolls it back.

Exit: 0 released; 2 one of those refusals.

### `dutyloom quota close`

Close a quota.

`--dry-run` closes it and rolls it back.

Exit: 0 changed.

### `dutyloom fx record`

Record an exchange rate.

`--dry-run` records the rate and rolls it back.

Exit: 0 created; 2 invalid rate.

### `dutyloom fx list`

List recorded rates.

Exit: 0 answered.

### `dutyloom fx show`

Show the rate that applies at an instant.

Exit: 0 answered; 2 no rate.

### `dutyloom shipment add`

Record an arriving shipment.

`--dry-run` records the shipment and rolls it back.

Exit: 0 created; 2 duplicate reference.

### `dutyloom shipment list`

List shipments.

Exit: 0 answered.

`--due-within N` keeps the shipments due in the next N days, today included, and leaves out the
ones that have already arrived: a consignment at the port is not something the desk can prepare
for any more. Every row carries `days_to_arrival`, negative once the arrival has passed, so the
list reads against today.

### `dutyloom shipment arrive`

Mark a shipment as arrived.

`--dry-run` marks it arrived and rolls it back.

Exit: 0 changed.

### `dutyloom shipment reschedule`

Move a shipment's arrival date when the vessel is late. The arrival is a date the broker does not
control and the whole file hangs on it - the lodgement window, the hold review, the deadlines
report - so a late vessel is an edit to the record rather than a new shipment. The rest of the
shipment is untouched, the same arrival already recorded is refused, and a shipment that has
already arrived is refused: after that the date is history and the declarations against it were
lodged on it.

`--dry-run` moves the arrival and rolls it back.

Exit: 0 changed; 2 unknown shipment, already arrived, or the same arrival.

### `dutyloom shipment declarations`

The declarations raised against one consignment, with each one's state, currency and current
assessment total, and `open`, `declarations` and `outstanding` above them.

A shipment is cleared only when every declaration against it is released, so the desk asks which
ones are still open and what they come to: draft, lodged, assessed, on hold and amended are work;
paid and released are done. The outstanding figure is the unpaid part of the open ones.

Exit: 0 read; 2 unknown shipment.

### `dutyloom shipment manifest`

What is actually on the consignment, folded by heading: the quantity and the declared value for each
heading across every declaration on that shipment, with `value_total` and `headings` beside it, and a
row per declaration so a total can be traced back to the paper it came from.

The shipment row says a vessel is coming; this says what is in it, which is what the port asks for
and what the trader wants before the goods land. Drafts count, because the manifest is about the
goods, not about what has been lodged.

Exit: 0 read; 2 unknown shipment.

### `dutyloom shipment history`

Everything that happened to one consignment, oldest first: the status, the arrival it is expected
on, when it was cancelled if it was, the declarations raised against it, and the audit events with
their actor and time. The row shows where a shipment stands; this shows the moves, which is what a
demurrage argument or a trader's question about a delayed consignment turns on.

`--limit` caps the events (default 200); the declarations are always listed in full.

Exit: 0 read; 2 unknown shipment.

### `dutyloom shipment close`

Close a shipment once every declaration on it has cleared.

A consignment is something the broker stops carrying when the last declaration on it is released or
withdrawn: nothing is left to chase, and leaving it open keeps it in every arrivals and stuck queue.
Closing is a statement about the whole consignment, so it is refused while a single declaration on it
is still open, and refused for a shipment that has not arrived - there is nothing to have cleared. A
cancelled shipment has nothing to close either.

`--dry-run` closes it and rolls it back.

Exit: 0 closed; 2 an open declaration, a shipment that has not arrived, an already-closed or
cancelled shipment, or an unknown reference.

### `dutyloom shipment reopen`

Put a closed shipment back in the book when it was closed too early.

Closing is a statement that the consignment is finished, and one made too early is worse than not
made: the shipment leaves the arrivals queue while a declaration on it is still to be written. A
reopening needs the words that explain it and puts the shipment back at `arrived` - the state close
requires - rather than guessing at what it was before. Only a closed shipment reopens; a cancelled
one never came, and an open one was never closed.

`--dry-run` reopens it and rolls it back.

Exit: 0 reopened; 2 a shipment that is not closed, a missing reason, or an unknown reference.

### `dutyloom shipment file`

Everything filed against one consignment, in one answer.

A carrier, an authority or a colleague asking about a shipment wants the file rather than a list of
commands: the consignment (trader, mode, port, arrival, status), each declaration on it with its
state, its charge, what is still owed, how many papers are filed and which are missing, whether an
inspection is holding it, and what is deferred under a bond.

Every number is read from the record that owns it - the assessment for the charge, the ledger for the
balance, the document register for the papers, the deferrals for the bond room - so the file cannot
disagree with the commands a reader would otherwise run one at a time. `missing_documents` uses the
same rules lodgement does, so a file that reads complete cannot be refused at the desk.

Exit: 0 file; 2 an unknown reference.

### `dutyloom shipment closeout`

Which consignments can be closed now, and what is keeping the rest open.

Every arrived shipment still in the book is asked the same question `dutyloom shipment closable`
asks, so a shipment this list calls ready cannot be refused when it is closed. `ready_rows` comes
first, oldest arrival first, then `waiting_rows` with the reasons named, so the end of the day is one
pass instead of a refusal per shipment.

Exit: 0 report; 2 a limit below one.

### `dutyloom shipment closable`

Whether a shipment can be closed now, and what is stopping it.

The same rules as `close`, read as an answer rather than a refusal: the status, how many declarations
are still open, and the reasons it cannot close yet. Exits 1 when the answer is no, so it can gate a
script.

Exit: 0 closable; 1 something is still stopping the close; 2 unknown reference.

### `dutyloom shipment cancel`

Record that a consignment is not coming: the order was cancelled, the goods went back to the
shipper, the vessel will not sail. The shipment keeps its row and its reference and leaves the
arrivals queue and the stuck-consignment report, because both ask about expected and arrived
shipments - so the file still shows what was expected and why it never came, and the demurrage
report stops counting a consignment that is not at the port.

Refused once the shipment has arrived, on a second cancellation, and while any declaration is
still open against it: cancelling under a lodged declaration would leave goods cleared against a
journey that never happened, so the declarations are withdrawn first. A reason is required.

`--dry-run` cancels it and rolls it back.

Exit: 0 cancelled; 2 one of those refusals.

### `dutyloom shipment show`

Show a shipment and its declarations.

Exit: 0 answered.

### `dutyloom declaration create`

Open a draft declaration.

`--dry-run` opens the draft and rolls it back.

Exit: 0 created; 2 unknown shipment or no rate.

### `dutyloom declaration lines`

Every line on a declaration with what it was charged: the heading, description, quantity, unit price,
extended value and origin from the declaration, and the duty, tax, rate and basis from the current
assessment where there is one.

A trader checking the one line they disagree about wants both halves in the same row. A line added
after the last assessment shows its declared value with `duty: null` rather than a charge that was
never made, and `assessed` says whether any charge exists at all.

Exit: 0 read; 2 unknown declaration.

### `dutyloom declaration move-line`

Move a line onto another draft declaration of the same trader. A consignment split across two
declarations is entered on one of them first, and the line that belongs on the other has to be able
to follow it without being deleted and retyped - retyping is where the licence reference and the
quantity go wrong.

The line keeps its heading, quantity, price, origin and references, and lands at the end of the
target's list. Both declarations have to be editable and belong to the same trader: a line is the
goods on a declaration made for a trader, and moving it to somebody else's paper would change who is
declaring what.

`--dry-run` moves the line and rolls it back.

Exit: 0 moved; 2 the same declaration, another trader, a declaration that is no longer a draft, or an
unknown line.

### `dutyloom declaration duplicate-line`

Copy a line onto the end of the same declaration, references and all.

The same goods often arrive in two packages with two invoice lines that say the same thing, and
retyping the second is where the licence reference is forgotten. The copy takes the heading, the
description, the unit price, the origin and the preference and licence references; `--quantity` sets
a different quantity for the copy, because the second package is rarely the same size as the first.
The line it was copied from is left alone.

`--dry-run` copies the line and rolls it back.

Exit: 0 copied; 2 a zero quantity, a line from another declaration, or a declaration that is no
longer a draft.

### `dutyloom declaration attach`

File a document against a declaration, by the reference on its face.

Customs does not take a declaration on its own: the commercial invoice, the bill of lading, the
certificate of origin and whatever the heading asks for go with it, and the desk checks them by
reference. `--kind` says what the paper is, `--reference` is the reference as written on it,
`--issued` is the day it was issued, and `--notes` holds anything the reference does not say.

A document is filed while the declaration is still a draft. The same kind with the same reference on
the same declaration is refused rather than stacked, because the desk would read one paper as two.

`--dry-run` files the paper and rolls it back.

Exit: 0 filed; 2 an empty reference, a duplicate, a declaration that is no longer a draft, or an
unknown declaration.

### `dutyloom declaration documents`

The documents filed against a declaration, in the order they were filed, with the kinds present.

Exit: 0 listed; 2 an unknown declaration.

### `dutyloom declaration copy-documents`

File the same papers on this declaration as another one on the same shipment.

One bill of lading often covers several declarations, and an invoice can be split across two of them:
the paper is the same, but each declaration is lodged with its own copy of the reference, and
retyping it is where a character goes missing. The copy takes the kind, the reference, the issue day
and the notes.

Only between declarations on the same shipment and for the same trader: a paper that covers one
journey does not cover another. A kind already filed on the target is skipped rather than refused, so
copying a set twice leaves the same file instead of failing the second time.

`--dry-run` copies the papers and rolls it back.

Exit: 0 copied; 2 the same declaration, another shipment or trader, a target that is no longer a
draft, or an unknown declaration.

### `dutyloom declaration detach`

Take a document off a draft declaration, by the document id `dutyloom declaration documents` prints.

`--dry-run` takes the paper off and rolls it back.

Exit: 0 removed; 2 a document filed on another declaration, a declaration that is no longer a draft,
or an unknown document.

### `dutyloom declaration find`

Find declarations by anything written on the paper in front of you: the number, the notes, the
shipment reference, the trader code, a line description, or a licence or certificate reference.

The number is the obvious key, and it is the one that is missing when the question is "the laptops
from SHP-1", so one query reads all six places the text can live. Each row carries `matched`, the
fields that matched, so the desk knows why it is looking at that declaration.

Exit: 0 searched, whether or not anything matched; 2 an empty search or a limit below one.

### `dutyloom declaration summary`

Where one declaration stands, on a single screen: the state, the trader and shipment, the goods and
their value, the charge once it is assessed, what has been paid, and whether an inspection is
holding it.

The outstanding is the ledger's number, not a subtraction done here, so it matches
`dutyloom declaration balance` and `dutyloom trader balance`. `next` lists the states this
declaration may move to from where it is now, which is the state machine's own answer. A held
declaration shows the reason, the review deadline and how many days past it the hold is.

Exit: 0 summary; 2 an unknown declaration.

### `dutyloom declaration reorder-line`

Put a line at a position in the declaration's list before it is lodged.

A line entered late sits at the bottom however early it belongs on the page, and the paper copy has
to read in the order the invoice reads. `--to 1` moves it to the top; the other lines close up
around it, and the numbers run 1..n with no gaps afterwards. Nothing about the goods changes, so the
customs value and the assessment are what they were.

`--dry-run` reorders and rolls it back.

Exit: 0 reordered; 2 a position below 1 or past the last line, a line from another declaration, or a
declaration that is no longer a draft.

### `dutyloom declaration split-line`

Split part of a line's quantity onto a new line on the same declaration.

One invoice line often covers two treatments of the same goods: part of a quantity under a licence
and part not, or part at a preference rate and the rest at the ordinary rate. The authority wants
each declared separately, and retyping the second line is where the price and the reference go
wrong. `--quantity` says how much moves onto the new line; the line it came from keeps the rest.

The new line keeps the heading, the unit price, the origin, the description and the preference and
licence references, and lands at the end of the list. The total does not move, so the customs value
and the assessment are the same as before the split.

`--dry-run` splits the line and rolls it back.

Exit: 0 split; 2 a zero quantity, a quantity that is the whole line or more, a line from another
declaration, or a declaration that is no longer a draft.

### `dutyloom declaration edit-line`

Change a line's quantity, price, origin, description or `--heading` on a draft or amendment.
A replacement heading uses its terms at first lodgement. The edit keeps the line in place
and preserves fields you leave out. To correct a lodged declaration, first open it with
`declaration amend`.

`--dry-run` previews the edit and rolls it back.

Exit: 0 changed, 2 for an invalid edit or a declaration that is no longer editable.

### `dutyloom declaration discard`

Remove a draft that was opened by mistake: a number started against the wrong shipment, or a draft
that was replaced by a copy of a real declaration. A draft that was never lodged is not history -
nothing reached the authority and nothing is owed - and leaving it in the list makes every count of
open work wrong by one.

Only a draft can be discarded. Anything that reached the authority is voided with
`declaration void`, which keeps the paper rather than deleting it. A reason is required and stays on
the audit trail, with the number of lines that went with it, and the number itself becomes free to
use again.

`--dry-run` removes the draft and rolls it back.

Exit: 0 discarded; 2 not a draft, no reason, or unknown declaration.

### `dutyloom declaration valuation`

How the customs value of a declaration was built, line by line: each line's extended value in the
declaration currency, its value in USD, its share of the freight and insurance, and the customs value
that came out - with the declaration's own costs and the three totals beside them.

A trader looking at a bill asks why the value is higher than the invoice, and the answer is the
freight and insurance apportioned across the lines, which is the part nobody can see from the invoice
alone. The apportionment is by value, and the shares always add up to the whole.

Exit: 0 read; 2 a declaration with no lines, or unknown declaration.

### `dutyloom declaration duplicates`

Declarations that look like the same goods declared twice: one shipment, one trader, the same assessed
total, both still live. That is the shape of a double lodgement - a number typed twice, or a
re-lodgement that opened a new declaration instead of amending the old one - and it is the most
expensive mistake in a customs file, because the ledger simply owes more than the goods are worth.

The grouping is narrow on purpose: the current assessment only, voided declarations excluded, so a
row here is worth a look rather than noise. `groups` counts the suspicions and `declarations` counts
the declarations caught up in them.

Exit: 0 read, including when nothing is suspected.

### `dutyloom declaration compare`

What an amendment changed, line by line and in the total. With no options it compares the newest
assessment against the one before it; `--from` and `--to` name two versions explicitly.

An amendment is the moment a trader's bill moves, and "it went up" is not an answer: the question is
which line moved and by how much, because that is what the trader checks against their own paperwork.
Versions are compared by heading and description, the two things a line keeps across an amendment, and
a line that exists on only one side counts as a change from zero.

Exit: 0 compared; 2 only one assessment, an unknown version, or the versions the wrong way round.

### `dutyloom declaration lodge-batch`

Lodge every ready draft on one shipment, naming the ones left behind.

A vessel lands and the desk works down the shipment's drafts. Doing that one declaration at a time
means remembering which the readiness check refused and why, and a declaration left behind is a
shipment that cannot close. The batch lodges what it can and reports the rest with the checks that
refused them - the same readiness answer a single lodgement gives, so nothing is lodged on a guess.

`--dry-run` says which drafts would be lodged without lodging anything. A batch that leaves
something behind exits 1, so it can gate a script.

Exit: 0 every draft on the shipment lodged; 1 some were left behind; 2 an unknown shipment.

`--dry-run` reads the same preview the single lodgement reads, so the plan carries the charge each
file would raise and the notices the lodge would add - not just the list of files that would go.


### `dutyloom declaration readiness`

Every reason a lodgement would be refused, checked without lodging anything: the state, the trader's
status, the credit ceiling, whether the declaration has lines, whether the shipment is still coming,
and for every restricted line whether its licence is registered, unrevoked and valid on the day being
lodged.

The lodgement guards run one at a time and stop at the first refusal, which is right for a lodgement
and wrong for a desk preparing one: fixing the licence only to be told about the credit ceiling costs
a second round trip. Each check carries its own `ok` and a detail line, and `failing` counts them.

Exit: 0 ready; 1 not ready, with the checks that failed; 2 unknown declaration.

### `dutyloom declaration history`

The `reason` on an assessment identifies a manual exchange rate set for that version.

Everything that happened to one declaration, oldest first: the audit events with their actor, and
every assessment version with its state, its total and which version superseded it. The state on a
declaration says where it is, not how it got there, and this is the answer to the question a trader
asks when they dispute a figure - what changed, when, and in what order.

`--limit` caps the events (default 200). The versions are always listed in full, because an amended
declaration's history is exactly the sequence of versions.

Exit: 0 read; 2 unknown declaration.

### `dutyloom declaration clone`

Copy a declaration's header and lines onto a new draft for another shipment. A broker enters the
same goods week after week - same heading, same origin, same price, different vessel - and retyping
the lines is where a quantity or an origin gets mistyped, only to show up in the assessment.

The copy is a fresh draft: no assessment, no lodgement, nothing that happened to the original carries
over, and its notes say which declaration it came from so the file can be followed backwards. The
trader comes from the shipment, not from the original, because a declaration is made for the goods on
a shipment and copying one onto another trader's shipment would put the wrong party's name on the
paper.

`--dry-run` makes the copy and rolls it back.

Exit: 0 copied; 2 the number is taken, the source is unknown, or the shipment is unknown.

### `dutyloom declaration add-line`

Use two letters for `--origin`, also when editing a line or importing CSV.
A dry run shows the proposed lines including the addition, then rolls back.

Add a goods line to a draft.

`--dry-run` adds the line and rolls it back.

Exit: 0 created; 2 not editable.

A licence reference given here is held to the same rule `declaration set-line-licence` keeps:
on a restricted heading it must be a licence the trader holds for that heading and that is good
on the day, and a line that names one they do not hold is refused rather than stored. On a free
heading the reference is a note about the file, because the lodgement never looks at it. The
same rule applies to a licence read from a `data import-lines` file.

A preference claimed here is held to the same rule `declaration set-line-preference` keeps: a
program that names a certificate needs one, a program that takes none refuses one, and a
certificate recorded without a program is refused. The same rule applies to a claim read from a
`data import-lines` file.


### `dutyloom declaration remove-line`

Remove a line by line number.

`--dry-run` removes the line and rolls it back.

Exit: 0 changed; 2 not editable.

### `dutyloom declaration hold`

Stop a declaration for inspection. The state it came from is recorded, so clearing
the hold returns it there rather than guessing whether the duty was paid.

`--dry-run` holds the declaration and rolls it back.

Exit: 0 held; 2 the declaration is not assessed or paid, or no reason was given.

### `dutyloom declaration clear`

Clear an inspection hold. The declaration returns to the state it was in when it
was held, so one held while unpaid does not come back paid.

`--dry-run` clears the hold and rolls it back.

Exit: 0 cleared; 2 the declaration is not on hold.

### `dutyloom declaration lodge`

USD invoices use 1 without a rate record. Unconverted costs carry the invoice
currency. For preferences, apply the program rate up to normal duty. The heading
minimum applies only to normal duty. The same rule covers a quota remainder.
Compound duty is reported under the calculation that supplied the amount.

Assess a declaration and consume quota.

The answer carries `notices`: a line that claimed a quota and left part of itself outside it, a
line that paid the full rate beside an open quota it never claimed, and a charge raised with no
tax rate configured. Each is a thing the reader could still act on, and each was silent before.

Exit: 0 lodged; 2 guard failed.

`--dry-run` answers the three questions the lodge decides, without writing: the
readiness checks, the charge the builder would raise, and the quota each line would
draw on in the applicable period. A short quota sets `quota_short` and leaves
`would_lodge` to the readiness checks. The remaining units use the applicable
preference or normal duty.

`--lodged-at` is the instant the paperwork says the declaration went in. The desk
types up yesterday's file this morning, and a lodgement stamped with the wall clock
puts March's declaration in December: that month then reports the money as collected
without the charge it was collected against. The assessment carries the same instant,
so the charge and the lodgement never disagree.

The first lodgement selects the exchange rate at that instant unless `set-costs`
supplied one. If a draft rate changes automatically, the notice names both rates.
A dry run uses the same instant without changing the draft.

Every later assessment keeps the first lodgement's heading terms and limits, tax,
per-line fee, exchange rate, preference eligibility date and quota period. The correction
has its own posting time. A later schedule change never changes a word-only correction.
For example, 10 units at 1,000 and 10% duty cost 1,000 in duty. Correcting the count
to 9 costs 900 in duty even if the heading now charges 20%.

The first assessment records the desk day and the last schedule revision then available.
When paperwork predates the available records, the first recorded terms are used with
a notice. Migration retains the schedule and settings found at upgrade as the first
known terms and marks their earlier history unknown. For an old bill with unchanged
pricing inputs, the recorded amounts stand. Changed inputs use the migration snapshot
where earlier history is unavailable.

This convention follows Regulation (EU) No 952/2013, Articles 77(2) and 85(1).
Other countries have their own laws.

Recorded events may be dated through today on the desk calendar. For report windows,
an explicit ending instant is excluded. An ending date includes that entire local day.


### `dutyloom declaration assess`

Accept the assessment.

`--dry-run` accepts the assessment and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom declaration amend`

Open a lodged declaration for correction. Lodge it again to issue the next assessment.
Quantity and price changes use the original terms. A new line or corrected heading uses
the heading's terms at first lodgement. A heading or program first recorded after that
filing has no terms for the correction and cannot be priced.

Reassessment cancels an open payment plan on the superseded charge. `report actions`
shows `plan_needed` with the remaining balance until the charge is settled or a new plan
is agreed.

`--dry-run` opens the amendment and rolls it back.

Exit: 0 amended; 2 unknown number, or a declaration that cannot be amended from its state.

### `dutyloom declaration release-batch`

Release every paid declaration on a shipment in one pass, naming what is still standing.

The desk at the port releases them together as the money lands. A declaration is released when its
charge is settled and nothing is holding it; one that is still short is left exactly as it was and
named with the reason (`not paid`, `held`, or the state it is in), so the batch never promises goods
that are not free to move. A draft is not in the batch at all - nothing has been charged.

`--dry-run` says which would be released without releasing. A batch that leaves something behind
exits 1.

Exit: 0 every declaration on the shipment released; 1 some were left behind; 2 an unknown shipment.

### `dutyloom declaration release`

Release goods after payment.

`--dry-run` releases the goods and rolls it back.

Exit: 0 changed; 2 not paid.

### `dutyloom declaration check`

Every question lodgement will ask, answered at once. Lodgement refuses on the first problem it
meets, so a broker fixes one thing, tries again, and meets the next; this reads the same rules as a
list. The checks are `trader_active`, `has_lines`, one `licence_line_N` for each restricted line -
the licence must be registered for this trader on that heading and cover the lodgement date - and
`prices`, which is the preview charge or the error that stopped it. The payload carries `ready`,
`failed` and every check with its sentence, and the exit status is 1 when anything failed, so a
script can gate a lodgement on it.

Exit: 0 every check passed; 1 something failed; 2 the declaration is not open.

### `dutyloom declaration quote`

`--declaration NUMBER` gives the same read-only quote as `declaration preview`,
including the applicable quota and any manual exchange rate.

Exit: 0 quoted, 2 if the declaration is not editable or cannot be priced.

### `dutyloom declaration preview`

For an amendment this uses the first lodgement terms and includes the declaration's
existing quota draw. The preview, quote and lodgement calculate the same charge.

What the declaration would be charged if it were lodged now: the same valuation, preference,
quota and rate code the real assessment runs, with the side effects switched off. Quotas are not
consumed, no assessment version is created or superseded, and no plan is called off - a quote that
consumed a quota would take room from the shipment it is quoting for. The payload carries `totals`
and every line with its `customs_value_usd`, `duty`, `tax`, `rule`, `rate` and `note`, plus the
`notices` the assessment would have raised. Only a draft or amended declaration can be quoted: a
lodged one has been charged, and `declaration show` answers that.

Exit: 0 quoted; 2 no lines to price, or a declaration that is not open.

### `dutyloom declaration merge`

Move every line from one draft declaration onto another on the same shipment, then
discard the emptied draft with the reason recorded. Use it when two invoices turn
out to be one consignment and a declaration was opened for each.

Both must be drafts and in the same currency; the declaration named in `--into`
keeps its number, costs and notes. The emptied declaration is discarded the way a
draft opened by mistake is - no lodgement, no assessment, nothing owed - and the
audit trail keeps its number and the reason.

`--dry-run` merges and rolls it back.

Exit: 0 merged; 2 not both drafts, different shipments or currencies, the same
declaration twice, or an unknown reference.

### `dutyloom declaration split`

Move some of a declaration's lines onto a new declaration on the same shipment - a split
consignment, where part of the goods clears on one declaration and part on another. The lines
move rather than copy, so the same goods cannot be declared twice, and each keeps its heading,
quantity, price, origin, preference program, certificate and licence reference. The source keeps
at least one line: a declaration with no lines is not a declaration, it is a number. Both
declarations must be drafts, because after lodgement the charge has been worked out on the lines
as they stood. The new declaration starts with no freight, insurance or other costs, which are
apportioned per declaration and belong to whichever one carries them.

`--dry-run` splits it and rolls it back.

Exit: 0 split; 2 not a draft, a line that is not on this declaration, every line asked for, or a
duplicate number.

### `dutyloom declaration duplicate`

Copy a declaration's lines onto a new one for a repeat shipment - the same goods arriving again,
which is the commonest declaration a broker writes and where retyping the ninth line goes wrong.
The new declaration starts as a draft with the same trader, currency, freight, insurance and
other costs, and every line with its heading, quantity, price, origin, preference program,
certificate and licence reference: a reference that was right on the first shipment is the
reference the second one is lodged under. The charge is not copied - a duplicate is assessed at
today's rates and today's fx - and a declaration with no lines has nothing to copy, so it is
refused.

`--dry-run` copies it and rolls it back.

Exit: 0 created; 2 unknown declaration or shipment, duplicate number, or no lines to copy.

### `dutyloom declaration show`

The declaration with its lines, assessments and payments, plus what was abandoned on
the current assessment: `write_offs` (each with its reason and actor), `written_off`
(what is still abandoned) and `recovered` (what came back). Those two numbers are the
ones a broker needs before calling a client about a debt.

Exit: 0 read; 2 unknown number.

### `dutyloom declaration restore`

Undo a write-off that should not have happened: the reason is required, the debt is
owed again, and the restoration is on the audit trail. Refused once money came back
against the write-off - a recovery is a real movement, and undoing the decision it
followed would leave that money unexplained. Use `declaration recover` for money that
arrived; use this for a decision that was wrong.

`--dry-run` undoes the write-off and rolls it back.

Exit: 0 restored; 2 nothing was written off, a recovery already came back, or no
reason.

### `dutyloom declaration recover`

Record money that arrived for a debt that had already been written off. The money is
recorded as the payment it is and the write-off shrinks by the same amount, so the
charge is never reduced twice - once as abandoned and once as collected. A recovery
larger than what is still abandoned is refused, and so is a recovery on a declaration
that was never written off.

`--dry-run` records the recovery and rolls it back.

Exit: 0 recovered; 2 nothing was written off, an amount above what is still
abandoned, a non-positive amount, or a missing instant.

### `dutyloom declaration waive-interest`

Stop charging the late interest on a declaration's current assessment, with the reason on
the record. `--until YYYY-MM-DD` makes the waiver temporary: the interest comes back by itself
on the day after, without anybody having to remember to revoke it, and the row stays behind
saying when the decision ran out. The interest is still computed - the waiver is a decision, not an adjustment -
so `report aging`, `report exposure`, `report statement`, `report exceptions` and
`declaration show` all read zero for it while `--reason` says why. Waiving twice is refused;
revoking brings the figure back without recomputing anything.

`--dry-run` waives the interest and rolls it back.

Exit: 0 written; 2 refused (no assessment, or already waived).

### `dutyloom declaration renew-interest-waiver`

Move a waiver's last day forward with a reason of its own. Renewing is not a new decision, so
it does not create a second row: the extension is appended to the waiver's reason and the
audit trail keeps both dates, which is what a trader asking why a charge did not restart needs
to see. A revoked waiver cannot be renewed, and neither can one extended to a day that has
passed.

`--dry-run` extends the waiver and rolls it back.

Exit: 0 written; 2 refused (no active waiver, revoked, or a past date).

### `dutyloom declaration revoke-interest-waiver`

Put the interest back: revoke the active waiver on a declaration with a reason of its own.
The waiver history stays, so the file shows both the decision and the reversal.

`--dry-run` puts the interest back and rolls it back.

Exit: 0 written; 2 refused (no active waiver).

### `dutyloom declaration write-off`

Abandon a balance nobody will pay. The amount cannot exceed what is still owed, the
reason is required, the actor is recorded with it, and a declaration under inspection
cannot be written off until its hold is cleared. `--dry-run` shows the amount, the
outstanding balance, what would be left and whether it fits, without writing anything.
Above `config set-write-off-limit`, `--approved-by` must name a second actor, and it
cannot be the actor doing the write-off.

Exit: 0 abandoned; 2 an unknown declaration, no balance to abandon, a bad amount, or an
amount above the configured limit without `--approved-by`.

### `dutyloom declaration void`

Void a declaration, and the charge that came with it. A voided declaration owes
nothing, so the current assessment is voided too - otherwise aging, the forecast
and the month-close outstanding line keep chasing an abandoned charge. Refused once
money has been allocated to it: that is a refund, and a refund has its own record.

`--dry-run` voids the declaration and rolls it back.

Exit: 0 changed; 2 wrong state, or money already allocated.

### `dutyloom declaration list`

List declarations.

Exit: 0 answered.

### `dutyloom payment plan-open`

Split an assessment's unpaid balance over dated instalments. The remainder goes on
the last instalment, so the parts add up to the balance exactly. A held declaration
cannot be planned.

`--dry-run` opens the plan and rolls it back.

Exit: 0 opened; 2 a held declaration, an impossible count, a bad date, or a plan
that already exists for this assessment.

### `dutyloom payment plan-show`

Show a plan, its instalments, and how many are overdue today.

Exit: 0 answered; 2 unknown plan.

### `dutyloom payment plan-cancel`

Call an agreement off with the reason it was called off, which is required. A plan the trader
stopped honouring leaves the open book - otherwise the desk keeps chasing a schedule nobody is
on - and every instalment already paid stays on the record: cancelling does not refund it, so the
balance the plan was covering goes back to being simply owed. A plan that is already cancelled
cannot be cancelled again, and a fully paid plan is closed rather than cancelled.

`--dry-run` calls it off and rolls it back.

Exit: 0 changed; 2 settled or already cancelled plan, or a blank reason.

### `dutyloom payment plan-close`

Close a plan whose every instalment is paid. A settled plan is finished, not open: leaving it on
the working list keeps the desk chasing instalments that are already paid. A plan that still owes
anything is refused - closing it would bury the balance - and closing an already closed plan
changes nothing.

`--dry-run` closes it and rolls it back.

Exit: 0 closed; 2 the plan still owes an instalment.

### `dutyloom payment plan-replace`

Call an agreement off and put what is still owed on a new schedule, in one act. A renegotiation is
two things that must not be half done: done by hand, a failure between them leaves either a
cancelled plan with no replacement - a balance nobody is scheduled to pay - or a second live plan
on the same charge, which the ledger refuses. The table holds one plan per assessment, so the
agreement is rewritten rather than duplicated: the unpaid instalments go, the new ones arrive with
the count, first due date and interval asked for, and the cancellation and replacement are both on
the audit trail. Instalments already met stay on the record and are not asked for again, and a
cancelled or paid-out plan has nothing to renegotiate.

`--dry-run` replaces the plan and rolls it back.

Exit: 0 replaced; 2 cancelled or settled plan, or a blank reason.

### `dutyloom payment plan-shift`

Move every instalment still owing by the same number of days, with the reason the time was
granted. When a client asks for time they are asking about the whole remaining schedule, and
shifting the parts one at a time keeps the gaps between them - which is the agreement - while a
request that takes four commands is one somebody abandons halfway. Paid instalments stay where
they are, because their dates are part of what happened, and the amounts do not move, because a
request for time is a request about dates. A shift of zero days is refused, and so is a cancelled
plan or one with nothing left to shift.

`--from N` moves only the instalments from that part onward, for a concession that starts partway
through the year rather than covering the whole schedule.

`--dry-run` shifts the dates and rolls them back.

Exit: 0 changed; 2 cancelled plan, nothing owing at or after that part, zero days, or a blank
reason.

### `dutyloom payment plan-list`

Every plan that still has an instalment owing, earliest due first. `--overdue` keeps the plans with
at least one instalment past its date, which is the chase list. `--finished` lists the plans that
ended instead - closed and cancelled - most recently finished first, which is the record an auditor
asking why a balance stopped being chased needs rather than has to infer.

Exit: 0 answered.

### `dutyloom payment plan-payoff`

Settle every instalment still owing from one payment. A trader who comes into the money pays the plan
off in one go, and doing it an instalment at a time is where a part gets missed: the plan sits one
short, the schedule keeps sending reminders and the ageing report counts a balance that has been
paid.

The payment has to cover the whole remainder - a plan half paid off is not a payoff, and the
instalments are what the schedule is made of. Each instalment goes through the same path as a single
payment, so the ledger, the declaration and the plan cannot disagree about what was settled, and the
plan closes when the last one is paid.

`--dry-run` pays it off and rolls it back.

Exit: 0 settled; 2 the payment does not cover the plan, the plan is settled or cancelled, or unknown.

### `dutyloom payment plan-move`

Move one unpaid instalment to another date, keeping its amount: a client asking for time
is asking about the date, and changing the amount would be a different agreement. The
reason is required and the move is on the audit trail. A paid instalment cannot move -
its date is part of what happened, not part of what was agreed - and a cancelled plan has
nothing left to reschedule.

`--dry-run` moves it and rolls it back.

Exit: 0 moved; 2 a paid instalment, a cancelled plan, no such instalment, or no reason.

### `dutyloom payment plan-amend`

Move money between two unpaid instalments, so the plan still adds up. A client who can
pay more next month and less this month is asking for the same total on a different
shape: changing one instalment alone would change what the agreement is worth, so the
difference lands on the next instalment that can take it. The reason is required and the
swap is on the audit trail. Refused when the amount is already what the instalment holds,
when it would be worth less than what was paid on it, or when no other unpaid instalment
can absorb the difference.

`--dry-run` moves the money and rolls it back.

Exit: 0 amended; 2 a cancelled plan, no such instalment, an impossible swap, or no reason.

### `dutyloom payment plan-pay`

Pay one instalment from money already recorded, in full or in part. Choose the
instalment with `--instalment N`, or let `--next` take the earliest one still
owing. The amount is allocated to the assessment first, then recorded against the
instalment, so the plan cannot claim money the assessment never received.

`--dry-run` pays the instalment and rolls it back.

Exit: 0 paid; 2 more than the instalment owes, an unknown plan or instalment, or an
allocation the assessment refuses.

### `dutyloom payment credit-refund`

Return spare money on a trader's account and record a reason. A payment can settle
only the part still available after allocations, paid claims, credit refunds and
reservations for pending claims. A return uses the oldest available money first.
A credit refund appears as `credit_refund` on the statement and as
`credit_refunded` in the month's cash.

`--dry-run` gives the money back and rolls it back.

Exit: 0 paid out; 2 no reason, a non-positive amount, or more than is held.

### `dutyloom payment record`

A second transfer with the same trader, amount, instant and reference is refused,
including when the instant is written with a different offset.

Record money and allocate it.

`--dry-run` records the money and rolls it back, so nothing settles.

Exit: 0 settled; 1 credit left over; 2 invalid.

### `dutyloom payment paid-by`

Which payments covered one charge, and how much of each landed on it. The charge-side view of the
ledger: a trader disputing a balance asks who paid it and when, and the answer is the allocations
against the assessment - not the payments the trader sent, because a payment can be split across
charges and a charge can be covered by several payments.

Each row carries the payment, its method, its reference, when it was received, the amount applied and
whether it was later reversed, beside the total, the amount covered and what is still owed.

Exit: 0 read; 2 unknown assessment.

### `dutyloom payment history`

Where one payment's money went, in order: the amount, what is still unallocated, whether it was
reversed, every allocation with the charge it landed on, and the audit events with their actor and
time. Money moves more often than a payment row shows - allocated, taken off a charge, allocated
somewhere else, reversed - and this is the answer to the trader who asks where their money went.

`--limit` caps the events (default 200). The allocations are always listed in full, because they are
the part the trader is asking about.

Exit: 0 read; 2 unknown payment.

### `dutyloom payment allocate`

Spread a payment's unallocated money across the trader's charges, oldest first. A payment can end
up carrying free money: it was recorded with `--no-allocate`, the declaration it settled was voided,
or an amendment shrank a charge it had already covered. Leaving that credit on the payment means the
ageing report chases charges the money in hand already answers.

Oldest first is the same order the ledger reads, so the money settles what has been owed longest; a
charge covered in full is settled with it, and anything left stays as credit on the payment. Refused
on a reversed payment, and when the payment has nothing left to allocate.

Exit: 0 allocated; 2 reversed payment, nothing left, or unknown payment.

`--dry-run` shows the plan - which declarations, how much of each, what would be
settled and what would be left - and writes nothing. `--max` applies at most that
much of the credit and keeps the rest on the payment.

### `dutyloom payment apply`

Apply a payment to one assessment. The charge can be named by `--declaration` instead of
`--assessment`, which is the number on the file rather than the id the program minted. The money has
to be held by a payment of the same trader, and the amount cannot be more than the charge still
owes.

`--dry-run` shows the balances the allocation would leave - the charge's outstanding before and
after, what would be left on the payment, and whether the charge would be settled - and writes
nothing.

Exit: 0 applied; 2 another trader's payment, more than the charge owes, or a non-positive amount.

### `dutyloom payment unapply`

Take money off a charge it was wrongly applied to. The money did arrive - this is not a
reversal - it was simply applied to the wrong declaration, so the allocation shrinks or
disappears and the payment can be applied again somewhere it belongs. Refused once the
declaration is paid: releasing there would leave a declaration that says it was settled
with nothing behind it, and the honest record of money that should not have settled
anything is `payment reverse`.

`--dry-run` reports what the release would leave and rolls it back.

Exit: 0 released; 2 no such allocation, more than was allocated, a paid declaration, or a
non-positive amount.

### `dutyloom payment list`

List a trader's payments.

Exit: 0 answered.

### `dutyloom payment show`

Show one payment with its allocations.

Exit: 0 answered.

### `dutyloom bond add`

Register a bond.

`--dry-run` registers the bond and rolls it back.

Exit: 0 created; 2 invalid.

### `dutyloom bond adjust`

Change a bond's limit, its expiry, or both, with the reason on the audit trail. A surety
is renegotiated all the time, and until now the only way to record a bigger limit was to
open a second bond and defer against it. The new limit cannot be below what is already
deferred against the bond: that would leave deferred duty backed by nothing.

`--dry-run` changes the limit and rolls it back.

Exit: 0 adjusted; 2 an unknown reference, no new limit or expiry, a limit below what is
used, a non-positive limit, or no reason.

### `dutyloom bond deferrals`

The draws a bond is still holding, oldest first: each declaration, its state, the trader, the amount
and when the draw was opened. A bond's used amount is one number, and the question the desk asks when
it is near the limit is which declarations are holding it - the oldest draw is the first one to settle
when money comes in.

Only draws still held are listed, so a settled one and one moved to another bond both drop out, and
`held_by_listed` adds up the draws beside the bond's own used amount.

Exit: 0 read; 2 unknown bond.

### `dutyloom bond transfer`

Move deferred duty from one bond onto another bond of the same trader. A bond fills up while another
facility sits empty, or one is about to expire with the goods still moving, and the draw is the same
duty either way - so it moves rather than being settled and drawn again, which would mark the
declaration paid and lose the deferral.

The room follows the draw: the used quantity comes off the bond it leaves and goes onto the one it
arrives at, a draw larger than the amount moves in part, and both sides are written to the audit
trail. The receiving bond must belong to the same trader, must still be usable today, and must have
the room.

`--dry-run` moves the duty and rolls it back.

Exit: 0 moved; 2 different traders, the same bond twice, an unusable target, no room there, or more
than the declaration holds on the bond it is leaving.

### `dutyloom bond renew`

Continue a bond onto a new reference when the surety is renewed. The successor keeps the trader,
the kind and - unless `--limit` says otherwise - the same limit, and it takes over the draws still
open on the old bond: the duty deferred under the old paper is still deferred, it is simply backed
by the new one. The old bond closes holding nothing, so a report of what the bonds are carrying
counts that duty once, and settling after a renewal frees room on the bond that now holds it.

Refused when the bond was already renewed, when the reference is taken, when the new expiry does
not outlast the old one, or when the new limit is below what is already deferred.

`--dry-run` issues the new bond and rolls it back.

Exit: 0 renewed; 2 one of those refusals.

### `dutyloom bond close`

Close a facility the broker is done with, once nothing is riding on it.

A bond is room the authority has granted and the broker uses until it is settled, and a facility that
is finished - the trader moved to another surety, the arrangement ended - has to stop being offered
room to new deferrals. Closing is refused while anything is still deferred under it or a bonded
movement it backs is still open: the guarantee would be gone while the duty it covers is unpaid. A
reason is required, because the file has to say why room the authority granted is no longer
available.

`--dry-run` closes the facility and rolls it back: the same refusal, nothing moved.

Exit: 0 closed; 2 duty still deferred, an open bonded movement, an already-closed bond, a missing
reason, or an unknown reference.

### `dutyloom bond closable`

Whether a bond can be closed now, and what is stopping it: the state, what is still deferred under
it, how many bonded movements are open, and the reasons. Exits 1 when the answer is no.

Exit: 0 closable; 1 something is still stopping the close; 2 unknown bond.

### `dutyloom bond expire`

Record expired facilities. A bond is valid through the exact expiry
instant. Lists, reports and commands already use that instant before a sweep.
`--dry-run` previews the changes.

Exit: 0 swept.

### `dutyloom bond list`

Every facility with what is drawn, what is `available`, how many `days_left` it has and whether it
is `usable` right now, so the book can be read without opening each one.

Exit: 0 answered.

### `dutyloom bond show`

One facility in full: its trader, kind, `limit`, `used` and `available`, the day it runs out with
`days_left`, and `usable` for whether it can answer for duty right now - active and not past its
expiry. A bond is what makes deferred duty a promise rather than a hope, so the headroom is the
number the desk checks before deferring anything. `open_transits` and `overdue_transits` count the
bonded movements still open under this facility - the journeys that must be closed before their
deadline - and `transits` lists them, earliest deadline first.

Exit: 0 answered; 2 no bond with that reference.

### `dutyloom bond defer`

Defer duty against a bond.

`--dry-run` defers the duty and rolls it back.

Exit: 0 deferred; 2 limit or expiry.

### `dutyloom bond settle`

Settle a positive amount up to the open draws. Settlement takes the oldest draw
first and leaves any unused part open. A closed bond refuses settlement.

`--dry-run` reports the resulting usage and rolls it back.

Exit: 0 settled, 2 for an invalid amount or a closed bond.

### `dutyloom bond transit-open`

Open a bonded movement.

`--dry-run` opens the movement and rolls it back.

Exit: 0 created; 2 bond unusable.

### `dutyloom bond transit-close`

Close on time, or supply the actual arrival instant after a deadline. For example,
`dutyloom bond transit-close --transit ID --arrived-at 2026-04-13T09:00:00+02:00`.
The offset is required. An arrival cannot precede departure or fall after today.
The record retains the original deadline and arrival, with `late` true when arrival
was after the deadline. `--dry-run` previews the outcome without closing.

Exit: 0 changed; 2 missing actual arrival after lapse, invalid date or already closed.

### `dutyloom bond transit-extend`

Once the deadline has passed, an extension is refused. Record an actual arrival
with `bond transit-close --arrived-at`, including after a sweep.

Push a bonded movement's deadline out when the authority grants an extension. A movement that runs
past its deadline turns into a debt the bond answers for, and it does so silently - nothing in the
declaration changes when the clock runs out - so an extension is a decision with a reason attached.
The reason is required, the movement has to move forward by at least one day, and a closed movement
has no deadline to move. The old and new deadlines go on the movement's audit trail.

`--dry-run` pushes the deadline out and rolls it back.

Exit: 0 changed; 2 closed or overdue movement, zero or negative days, or a blank reason.

### `dutyloom bond transit-overdue`

List every movement past its deadline without a recorded arrival. A sweep records
the lapse and keeps the movement on this list until the arrival is recorded.

Exit: 0 read.

### `dutyloom bond transit-list`

List all unresolved journeys, including swept movements. `overdue` uses the
deadline instant, even on a day with zero days left.

Exit: 0 answered.


### `dutyloom dispute open`

Open a dispute on a declaration's current assessment: the client says the charge itself is
wrong. The reason is required and the actor is recorded. One charge cannot have two open
disputes at once, and while a dispute is open the balance cannot be written off - abandoning
a debt somebody is arguing about concedes the argument without having it. The open dispute
appears in `report actions` as `dispute_open`.

`--dry-run` opens the dispute and rolls it back.

Exit: 0 opened; 2 no reason, a second open dispute, or no current assessment.

### `dutyloom dispute settle`

Close a dispute with the words that closed it: `--withdrawn` when the client dropped the
argument, a plain resolution when it was settled. `--refund` opens the refund claim for that
amount in the same act - settling in the client's favour is where the money goes back, and a
resolution that leaves the refund to be opened separately is a resolution somebody forgets
to finish. A withdrawn dispute cannot carry a refund. A closed dispute cannot be closed
again.

`--dry-run` settles it and rolls it back, including any refund it would open.

Exit: 0 closed; 2 an unknown dispute, an already closed one, or no resolution.

### `dutyloom dispute note`

Record something said about an open dispute: the authority's letter, the trader's answer, the day a
sample was taken.

A dispute is settled by an argument, and the argument is the file. Each note carries its own words
and the actor who wrote them, and it may only be added while the dispute is open - the resolution is
the last word on that argument, and anything arriving afterwards is a new dispute rather than a
footnote on a closed one.

`--dry-run` records the note and rolls it back, so it stays out of the trail.

Exit: 0 recorded; 2 an empty note, a settled dispute, or an unknown dispute.

### `dutyloom dispute trail`

The whole argument on one dispute: how it opened, every note in order, and how it ended.

`rows` is one list of `kind` values - `opened`, `note`, `settled` - each with the instant, the actor
and the words, so the file can be read from top to bottom. `notes` counts what was said in between.

Exit: 0 trail; 2 an unknown dispute.

### `dutyloom dispute show`

One dispute in full: its state, the reason the client gave, who opened it, when, and the charge
behind it - the declaration, the trader, the `duty` charged, the `balance` still owed, and the
`refund` claim if one came out of it. `days_open` counts to the settlement, or to now while it is
still open, and `can_reopen` is true only for a closed dispute with no refund behind it.

Exit: 0 answered; 2 no such dispute.

### `dutyloom dispute reopen`

Put a closed dispute back on the desk when the client returns to it. The original reason is kept
and the new one is appended to it, so the row reads as one argument that was interrupted, and the
settlement is cleared: nothing was settled after all. A dispute settled with a refund stays
closed - the money already went back, so what the client has is a new argument about a new number.
An open dispute cannot be reopened, and the reason is required.

`--dry-run` reopens it and rolls it back.

Exit: 0 changed; 2 wrong state, refund already paid, or blank reason.

### `dutyloom dispute list`

Disputes with the declaration behind each one and how many days each has been open. The queue is what
still needs work by default; `--all` brings the settled ones back, `--trader` narrows it to one
trader, and `--limit` caps it.

A queue without ages is a list of names: one raised this morning and one that has been sitting for a
month look the same, and the second is the one the trader is angry about.

Exit: 0 read; 2 unknown trader.

### `dutyloom drawback open`

Open a drawback claim.

The claim carries the refund rate in force when it opens. A rate of zero is refused rather than
recorded: the claim would refund nothing and still hold the assessment, so the next attempt would
be answered "a claim already exists" and the duty behind it could never be claimed. Set the terms
first with `config set-drawback --rate ... --window-days ...`.

`--dry-run` opens the claim and rolls it back.

Exit: 0 created; 2 not eligible.

### `dutyloom drawback submit`

Submit a draft claim.

`--dry-run` submits it and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom drawback approve`

Approve a submitted claim.

`--dry-run` approves it and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom drawback reject`

Reject a claim.

`--dry-run` rejects it and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom drawback pay`

Mark an approved claim paid.

`--dry-run` pays it out and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom drawback amend`

Correct the re-export reference on a claim that has not been decided - a draft or a submitted
one. The reference is typed off an export document by hand, so it is wrong sometimes, and a
claim naming the wrong re-export is refused for the wrong reason. A blank reference is refused,
and an approved, paid or rejected claim cannot be corrected: the reference is part of what was
decided. The correction is recorded on the claim's audit trail with the old and new reference.

`--dry-run` corrects the reference and rolls it back.

Exit: 0 changed; 2 wrong state or blank reference.

### `dutyloom drawback withdraw`

Take a claim back before anybody decides it: a draft or a submitted claim moves to `withdrawn`.
A claim filed against the wrong assessment, or one the trader asked to hold, leaves the queue
without pretending it was refused, so the refusal figures stay about refusals. A withdrawn claim
stops counting as open and drops out of `at_risk`.

`--dry-run` takes it back and rolls it back.

Exit: 0 changed; 2 wrong state.

### `dutyloom drawback reopen`

Put a withdrawn drawback claim back in the queue as a draft. A claim is withdrawn because something
was missing or wrong - the re-export reference, the corrected assessment, the trader's go-ahead - and
the missing thing arrives. Reopening keeps one claim against one assessment; opening a second would
leave the first reading as taken back for ever.

It comes back as a draft rather than where it left, so the claim window is checked again on the way
in: a claim whose window has closed cannot be refiled by this route. A rejection does not reopen -
that is the authority's decision.

`--dry-run` reopens it and rolls it back.

Exit: 0 reopened; 2 not withdrawn, the window has closed, or unknown claim.

### `dutyloom drawback show`

```console
$ dutyloom drawback show --claim DBC-1 --check
```

One claim in full: its trader, declaration, state, claim money, days left in the window, and
the `checks` the desk would run by hand before filing it - `window`, `export_reference`,
`duty_cap`, `assessment_paid` and `claimable_state`. Each check carries `ok` and a `detail`
sentence, `ready` is true only when all of them pass, and `failed` names the ones that did not.
A claim can be open and still not worth submitting: the export reference was never written
down, the duty was refunded after the claim, the window has shut.

`--check` answers just that question - `ready`, `failed`, `days_left` and the checks as rows -
and exits 1 when the claim cannot be filed, so a script can gate on it.

Exit: 0 answered; 1 the claim cannot be filed (`--check`); 2 no such claim.

### `dutyloom drawback list`

List drawback claims.

Exit: 0 answered.

### `dutyloom drawback expiring`

Claims whose window closes soon.

Exit: 0 answered.

### `dutyloom licence add`

Register an import licence.

A licence from the same authority as one the trader already holds for that heading, covering
any of the same days, is refused with the reference of the licence in the way: whichever one the
lodgement read would decide the reference the line must cite, and the answer would depend on the
order the rows came back. A different authority licensing the same heading is ordinary and
accepted, and a revoked licence stops blocking.

`--dry-run` registers the licence and rolls it back.

Exit: 0 created; 2 duplicate reference or an overlapping licence.

### `dutyloom licence find`

Find a licence by its reference, its authority, the heading it covers or the trader who holds it.

A licence is quoted by its reference on the phone, but the caller may only know one of the other
three, so the search reads all of them. Each row carries the `id` a follow-up command takes, the
validity window, whether it is good today (not lapsed and not revoked), the days left, and how many
assessed lines and declarations were lodged under it - a licence with no use behind it is the one a
renewal case is about.

Exit: 0 searched, whether or not anything matched; 2 an empty search or a limit below one.

### `dutyloom licence show`

One licence with the trader and heading it names, its period, `days_left` until it lapses and
`expired` once it has. A licence is a dated permission, so the question at the desk is always
"is this still valid", and a negative `days_left` is the answer.

Exit: 0 answered; 2 no such licence.

### `dutyloom licence extend`

Move a licence's last day forward when the authority reissues it - the renewal the trader brings
in. The first day stays as issued, an extension that would move the last day backwards is refused
(a shorter licence is a different permission, not this one moved), and the same last day is
refused too. The old and new dates go on the licence's audit trail.

`--dry-run` moves the last day and rolls it back.

Exit: 0 changed; 2 bad date or the last day would not move forward.

### `dutyloom licence revoke`

Record that the authority took a licence back before its period ended, with the reason it gave. A
revoked licence is not an expired one: the dates still say it was valid, and anything reading only
the dates - a line already written, a report of what the trader holds - keeps believing it. The
dates stay as issued, `revoked`, `revoke_reason` and `usable` come back on the payload, a revoked
licence stops covering its heading for lodgement and `declaration check`, and `report licence-gaps`
names it as revoked rather than missing. A reason is required, and revoking twice is refused.

`--dry-run` records the revocation and rolls it back.

Exit: 0 revoked; 2 already revoked or a blank reason.

### `dutyloom licence renew`

Issue a licence again on the new reference the authority gave. The renewal carries its own number and
its own period, keeps the trader, heading and authority, and points back at the licence it replaces,
so `licence show` says `renewed_from` and the file can show the trader held the heading before.

It is new paper rather than an edit: extending the old row would rewrite a document that was issued
to somebody, and on a reissue whose period starts after the old one ends it would leave a gap the old
row claims to cover. A revoked licence is not renewed - the authority took it back, and that is
answered with a fresh application.

Refused: a revoked licence, a reference already recorded for the trader and heading, a period that
starts before the old one or does not outlast it, and a period that runs backwards.

`--dry-run` issues the new licence and rolls it back.

Exit: 0 renewed; 2 one of those refusals.

### `dutyloom licence usage`

One licence with the declarations that cleared under it, newest first: each line's declaration, its
state, the heading, the quantity and the duty. A desk renewing a licence is asked what it was used
for, and the answer is the assessed lines that name it - not the lines that name it today, which may
have been amended since.

`declarations_listed` and `duty_listed` add the listed lines up beside the licence's own dates and
days left. Only current assessments count, and voided declarations are left out.

Exit: 0 read; 2 unknown licence.

### `dutyloom licence expiring`

The licences that lapse within the window, soonest first, with the trader, the heading and the days
left. A licence is the only thing that makes a restricted heading clearable, so the desk wants this
list far enough ahead to start the application - `--within-days` defaults to 30.

Licences that have already lapsed are included and counted separately in `lapsed`: they are the most
urgent, not the least. Revoked ones stay out, because a revocation is not something a renewal can
answer.

Exit: 0 read; 2 a negative window.

### `dutyloom licence list`

List licences.

Exit: 0 answered.

### `dutyloom report fx`

The exchange rate in force for each currency, the day it took effect, how many days ago
that was, and how many declarations depend on it, oldest rate first. A rate nobody has
refreshed does not fail loudly: it moves the customs value, the duty and the bill in
whatever direction the market went while the number sat there, so `stale` counts the
currencies past `--stale-days` (default 90). A currency with no recorded rate is left out,
because it cannot be declared against at all.

`interest` is the simple interest the balance has run up at the rate set by
`config set-late-interest`, computed on what is still owed for the days it is late. A
balance whose interest was waived, or whose charge is under an open dispute, carries zero:
charging for the wait while the question is still open punishes the trader for asking.
`report exposure` carries the same figure per trader with a `waived` count, `report aging`
marks the waived rows, `declaration show` carries it per declaration, `report statement` carries it as a memo beside the closing balance (not as a
line: no money moved, and a statement that invented a movement would stop reconciling), and
`report exceptions` lists the balances whose interest has passed `--min-interest`. All of
them read the same ledger rule, so they cannot disagree.

Exit: 0 read.

### `dutyloom report duty-by-declaration`

The declarations carrying the most duty, largest first, with each one's duty, tax, fees,
total, line count and its share of the whole book. The share is computed against the whole
book rather than the rows shown, so `--limit` cannot make a small file look like a large
part of the total. The latest assessment version is used, because that is what the
declaration owes now.

Options: `--limit N` (default 20), `--trader CODE` narrows to one trader.

Exit: 0 read.

### `dutyloom report duty-by-heading`

Net duty and value by heading. A dated window includes the signed differences from corrections
and subtracts voids. Declarations and lines count first lodgements.

Exit: 0 answered.

### `dutyloom report duty-matrix`

Net duty after corrections and voids per heading per month, biggest heading first, with each row's own trend - `up`, `down` or
`flat` against the month before - and the column totals across the headings shown. The heading
list is chosen by total duty across the whole window, so a heading that only appeared last
month still makes the table if it mattered. A row with one month is `flat` by definition
rather than a guess about a direction nobody can see yet.

Options: `--month YYYY-MM` sets the last month shown, `--months N` (default 6) and
`--headings N` (default 12).

Exit: 0 read.

### `dutyloom report revenue`

Read net revenue by month. `assessed` is first charges, `amendments` is the signed
difference and `voids` is subtracted. `total` is their net, split into duty, tax and fees.
For a $1,000 charge corrected to $800 the following month, the two totals are $1,000
and -$200. Opening and closing include the cash movements for that period.

Exit: 0 answered.


### `dutyloom report quota-utilization`

```console
$ dutyloom report quota-utilization --closing-only
```

What is left of each tariff quota, most used first, with `percent_used`, the `days_left` in its
period and a `state`: `exhausted` when nothing remains, `closing` at 80% used or more, `running`
below that, and `not open` for a quota that is closed whatever its consumption. A quota is a
reduced rate with a ceiling on it, and the ceiling is the part that fails at the desk: the rate
is quoted, the goods arrive, and there is nothing left to claim.

`--closing-only` keeps the exhausted and nearly exhausted ones, which is the list somebody
checks before quoting a reduced rate to a client. The payload also counts `quotas`, `exhausted`
and `closing` across the listing.

Exit: 0 answered.

### `dutyloom report quota-need`

What the open drafts would take from each quota if they were all lodged today, short
ones first: the units required per quota, the room left in it, the shortfall where the
drafts want more than it holds, and the drafts making the claim.

Nothing is reserved, so two drafts claiming the same room are both counted - that
double-booking is what the report exists to show. A heading with no quota open on the
day is left out, and a lodged declaration is not a claim any more.

Exit: 0 read; 2 a limit below one or a day that does not parse.

### `dutyloom report quota-burn`

How long the room left on each quota lasts at the rate it is being used, which is the question
somebody asks before promising a client a reduced rate for goods that arrive next month. Each row
carries the heading, the period, `limit`, `used` and `remaining`, the `days_open` behind the burn
rate, `per_day`, `days_to_exhaustion` and `outlasts_the_period`. A quota nobody has drawn on has no
burn rate and is reported with a null projection rather than as an infinite supply: no usage is
not evidence of no demand. `--short-only` keeps the quotas that will not last their period, and
the payload counts `quotas`, `short` and `exhausted`.

Exit: 0 answered.

### `dutyloom report balance`

What is left on one declaration, and why. The ageing report answers "how much is owed" across the
book and `trader duty` answers it per trader; neither says why one number is what it is. This one
gives the charge, the money that came in, what went back, what was abandoned and what is left, plus
the declaration's state and which assessment version the figures are for.

It reads the same balance the ledger uses, so it cannot disagree with the ageing report about the
same declaration.

Exit: 0 read; 2 no such declaration, or a declaration with no current assessment.

### `dutyloom report aging`

Age runs from the oldest unpaid part of the debt. Increases start a new layer on
their lodgement date, decreases reduce the newest layer first and payments cover
the oldest first. Correcting text leaves the dates and amounts intact.
Standing waivers and open disputes continue across consecutive versions with
unchanged principal. A reduction followed by an increase starts a new layer,
even if the new total matches an older version.

Outstanding duty by age bucket. A declaration written off in full owes nothing and
leaves the report: chasing a debt somebody decided to abandon is what a write-off
exists to stop. `--include-abandoned` puts those rows back with nothing in the
balance, for the operator who wants the whole history in one place.


Outstanding duty by age.

`--min-days N` keeps only the balances that have been late at least that long, which is the list a
chase call works from. It narrows the whole report - rows, buckets and totals - because the
question it answers is what is left on the old debt, and a total that still counted the young
balances would answer a different one.

Exit: 0 answered.

### `dutyloom report aging-by-trader`

The aging buckets as columns and the traders as rows: which client owes how much, and how
late it is, with a column total and a grand total. The aging report answers by bucket and
the exposure report answers by trader; a collections meeting needs both at once.

Exit: 0 read; 2 an unknown trader.

### `dutyloom report duty-by-trader`

First charges, signed amendment differences and voids follow the month-close rules.

```console
$ dutyloom report duty-by-trader --since 2026-01-01T00:00:00Z
```

Charged, collected and outstanding per trader over a window, the one owing most first. Duty by
heading says where the money came from and duty by month says when it came; this answers what
a broker is asked on the phone. Collection is gross receipts in that window. A reversal
is shown on its own date in the cash and collections reports.

A trader charged in the window appears even after paying in full, because "nothing left" is
the answer somebody is looking for; a payment with no charge in the same window does not
create a row, since the report is about what was charged. `collected_share_bp` is capped at
full: settling an older debt inside the window can collect more than was charged, and a share
above a hundred percent would read as an error.

Exit: 0 read; 2 an instant that does not parse, or a limit below one.

### `dutyloom report heading-trend`

```console
$ dutyloom report heading-trend --heading 8471.30 --months 12
```

One tariff heading, net of corrections and voids, month by month, ending at `--month` (default: this month) and running
`--months` back (default twelve). Each row carries the declarations, the lines, the customs
value, the duty and the tax, plus `effective_rate_bp` - duty as basis points of the value that
carried it, which is the number that shows a rate change rather than a volume change.

A month with nothing assessed keeps its zero row, because a gap is the point and a month missing
from the list would read as a month the report never looked at. The heading itself must exist: a
typo that returns twelve empty months is worse than an error. Each month reads the same rule as
`report duty-by-heading`, so the rows add up to the single row that report would give for the
same window. `busiest_month` names the month that carried the most duty.

Exit: 0 read; 2 an unknown heading, a month that does not parse, or a count below one.

### `dutyloom report duty-by-origin`

Duty, value and tax by the country the goods came from, largest duty first, over an optional
window of lodgement. Each row carries the `declarations` and `lines` behind it, `preferred_lines`
for the lines that claimed a preference program, `preferred_share` for their share in percent, and
`customs_value`, `duty` and `tax` in money. Origin is the one field on a line that decides whether
an agreement applies at all, so a row with a high share of preferred lines still paying duty is
the row to read. Only current assessments count, so an amended declaration is not double-charged
and a voided one is left out.

Exit: 0 answered.

### `dutyloom report duty-by-quota`

Duty cleared under each tariff quota, largest first, with the declarations, the lines, the quantity
of the ceiling it consumed, the duty per unit of that quantity, the customs value and the tax, over an
optional window of lodgement. A quota is a ceiling on a reduced rate, so the duty under it is what the
rate saved and the quantity beside it is what that saving cost in room - read together they say which
quota is earning its ceiling.

Lines that claimed no quota are left out: they are the heading's ordinary rate and belong in
`report duty-by-heading`, not in a list of quotas. Only current assessments count.

Exit: 0 read; the report reads even when no quota line was lodged in the window.

### `dutyloom report duty-by-licence`

Duty cleared under each import licence, largest first, with the declarations, the lines, the customs
value, the duty and the tax it carried, over an optional window of lodgement. A licence is what makes
a restricted heading clearable at all, so this is the measure of what the licence is worth to the
trader - and of what stops if the authority declines to renew it.

Lines lodged without a licence reference are grouped under `no licence` rather than dropped, so the
report never silently loses them, and only current assessments count: a superseded version is
history and adding it would double-charge an amended declaration.

Exit: 0 read; the report reads even when nothing was lodged in the window.

### `dutyloom report duty-by-month`

Read the last `--months` months (twelve by default) ending at `--month YYYY-MM`,
optionally for one `--trader`. Each row follows the opening, first charges, signed
amendments, voids and closing of `report month-close`. Collected is gross receipts.
Outstanding includes debt carried forward. `collected_share` compares receipts to
first charges, capped at 100%.

Exit: 0 read; 2 an invalid period or unknown trader.

### `dutyloom report duty-by-rule`

How much duty came from each rule (ad valorem, specific, quota, preference,
de minimis, exempt) across current assessments.

Exit: 0 answered.

### `dutyloom report statement`

One trader's account in order: every charge, every receipt, every reversal and every
refund, with a running balance. `--since` and `--until` bound the window, and
everything before the window becomes the opening balance - a statement that started
at zero mid-year would show a balance nobody could reconcile. The closing balance is
what aging says is owed, less the credit the account is holding.

Exit: 0 answered; 2 an unknown trader.

### `dutyloom report exceptions`

Everything needing a human today: stale declarations, holds, overdue instalments, open
refund claims, expired bonds, overdue transits, closing drawback windows, and unpaid
balances that have run up late interest worth chasing. The interest rows are the only place
that figure appears as work to do, because interest is reported and never posted - nothing
else in the ledger will ever mention it. `--by-kind` folds the list into one row per kind -
the way to see that forty of the rows are the same problem. A waiver that ran out on its own date is listed too:
the charge quietly started again and the trader has not been told, so somebody either renews
the decision or says so. `--min-interest` sets the floor, so a report can
ignore pennies.

`--by-trader` folds the list into one row per trader, the busiest queue first: the count, the
kinds of thing wrong with their files and the first few references. Most items belong to a
trader who is waiting on the answer, so this is the same list read as a set of calls rather
than a set of tickets. An item that names no trader keeps its own `unattributed` row instead of
disappearing, because a bond with no trader is itself a thing to look at. One grouping at a
time, and the `traders` array is on the payload either way.

Exit: 0 answered.

### `dutyloom data import-tariff`

An imported heading starts its dated history just like one entered with `tariff add`.

Import a tariff schedule from CSV. `--dry-run` reads and validates the file and reports what it
would import, leaving the schedule untouched.

Exit: 0 imported; 1 rows skipped; 2 bad file.

### `dutyloom data import-lines`

Import declaration lines from CSV into a draft or amendment. Lines added to an
amendment use the first lodgement schedule. Required columns:
`heading`, `description`, `quantity`, `unit_price`, `origin`; optional:
`program`, `certificate`, `licence`. All-or-nothing: a bad row leaves the
declaration unchanged. `--dry-run` validates every row and reports the count, then rolls back, so a
file can be checked before it is trusted.

Exit: 0 imported; 2 bad file or row.

### `dutyloom data export-declarations`

Export declarations with freight, insurance, other costs and notes. To recreate
charges, load the same reference data, then import declarations as drafts and
import their lines. Lodge with the original instant to use the original rates.

Exit: 0 written.

### `dutyloom data export-lines`

Export assessed lines with the input quantity, unit price, preference, certificate
and licence. Run `data import-lines` for each target declaration. If a file contains
several declarations, only lines for the selected number are read.

Exit: 0 written.

### `dutyloom data export-payments`

Export payments with the allocated amount and any reversal date and reason.
`data import-payments` reads this format, recognizes `trader_code` and applies up to
the exported allocation against open charges. It preserves returned receipts.
Within a Dutyloom export, distinct receipt IDs distinguish equal cash payments on
the same day. Repeated IDs and receipts already in the destination are refused.
Use a backup to preserve exact allocation links and the full audit trail.

Exit: 0 written.

### `dutyloom data import-payments`

Record one payment per row of a bank export CSV.

The required columns are `trader`, `amount`, `method` and `received_at` (an ISO-8601 instant with an
offset); `reference` and `notes` are optional. The money arrives as a file from the bank, and
recording it one command at a time is how a receipt is missed and a declaration is chased for money
already in hand.

Every row is checked before any of them is recorded: an unknown trader, an amount that is not
positive, an unknown method, the same receipt twice in the file, or a receipt already in the book
(same trader, amount, reference and day) all stop the batch and leave the ledger as it was - so
importing the same export twice is refused rather than doubling the trader's credit. `--dry-run`
checks the file and says what it would record; `--no-allocate` records the money without settling
anything, for a sweep later.

Exit: 0 recorded; 2 a bad row, a duplicate, or a file that cannot be read.

### `dutyloom data import-documents`

File one document reference per row of a CSV file.

The required columns are `declaration`, `kind` and `reference`; `issued` (a `YYYY-MM-DD` day) and
`notes` are optional. The desk keeps its papers as a list, and typing them one command at a time is
how the ninth reference loses a character.

Every row is checked before any of them is filed: an unknown declaration, a declaration that is no
longer a draft, the same reference twice in the file, or an issue day that is not a day all stop the
batch at the row that carries them and leave the file as it was. `--dry-run` checks the file and says
what it would file.

Exit: 0 filed; 2 a bad row, a duplicate, a lodged declaration, or a file that cannot be read.

`--dry-run` files the papers for real and then undoes them, so the plan is the run rather than a
second reading of the file: a reference already on the declaration is caught by the plan, and a
plan never promises a batch the run would refuse.


### `dutyloom data import-declarations`

Create one draft declaration per row of a CSV file. Lodging an imported draft selects
the same terms as lodging a draft entered by hand.

The required columns are `number`, `shipment` and `currency`; `freight`, `insurance`, `other_costs`
and `notes` are optional. Every row is checked before any of them is written: a number that appears
twice in the file, a number already in the book, an unknown shipment reference, an amount that is not
money, and a file missing a column all stop the batch and leave the book as it was.

`--dry-run` reads and checks the same file and prints what the batch would create, which is what a
clerk wants before committing a batch they typed.

Exit: 0 imported; 2 a bad row, a duplicate number, an unknown shipment, or a file that cannot be read.

`--dry-run` creates the declarations and rolls the savepoint back, so the plan is held to the rules
the run is held to: a trader on hold, or a currency with no rate on the day, refuses the plan the
same way it refuses the import.


### `dutyloom data export-day`

The day book as a CSV: one row per trader with the day's lodged, assessed, collected, refunded,
abandoned and outstanding figures, and a `TOTAL` row the desk can sign without adding anything up. The
file is written from the same fold `report day --by-trader` prints.

Exit: 0 exported; 2 the file is there and `--force` was not given.

### `dutyloom data export-week`

The run of days as a CSV: one row per day with the same six figures, then a `TOTAL` row whose `day`
column is the run's span. It is written from the same run `report week` prints, so the file and the
report are the same week.

Exit: 0 exported; 2 the file is there and `--force` was not given.

### `dutyloom data export-documents`

Write the documents filed against declarations to a CSV, for the audit pack.

The columns are the kind, the reference as written on the face of the paper, the declaration and the
trader it was filed with, the day it was issued and the instant it was filed. The export writes the
stored rows rather than re-deriving anything, so the pack matches the register
`dutyloom report documents` shows.

Exit: 0 written; 2 the path cannot be written.

### `dutyloom data export-certificates`

Write the preference certificate register as CSV, one row per certificate: its programs,
headings, declarations, lines, the duty the claims carried, the customs value behind them
and when it was first and last used. `--since` narrows it to the files lodged after an
instant.

Exit: 0 written; 2 a limit below one or an instant that does not parse.

### `dutyloom data export-inspections`

Write every hold for inspection as CSV, one row per episode: the declaration, the trader,
the reason, when it started and ended, how many days it lasted and whether it is still
open. `--since` narrows it to holds that started after an instant.

Exit: 0 written; 2 a limit below one or an instant that does not parse.

### `dutyloom data export-disputes`

Write every dispute to a CSV with the argument behind it: the reason it opened with, how many notes
were added while it was open, and the words that closed it.

The note count is what tells a reader whether the file has anything to check, so a settled dispute
with no notes stands out in the pack.

Exit: 0 written; 2 the path cannot be written.

### `dutyloom data backup`

Give the destination filename, for example `dutyloom data backup backups/desk.db`.
Run `dutyloom data verify backups/desk.db` against the same file.

Exit: 0 written; 2 failed.

### `dutyloom data verify`

Verify a backup.

Exit: 0 verified; 2 tampered or unverifiable.

### `dutyloom data restore`

Replace the database from a backup.

Exit: 0 restored; 2 refused or failed.

### `dutyloom data sweep`

Expire bonds past their validity, expire bonded movements past their deadline
and close quota periods that have ended. `--dry-run` reports without changing.

Exit: 0 done (or nothing to do).

### `dutyloom data health`

Report whether the database can be trusted today: schema version, integrity,
foreign keys, last backup, open work and bonds expiring soon.

Exit: 0 healthy; 1 a finding needs attention. The payload also carries the
in-process counter snapshot (`metrics`).

### `dutyloom data integrity`

Run SQLite's integrity check.

Exit: 0 clean; 1 problems found.

### `dutyloom audit list`

Audit events, newest first, filtered by `--entity` and `--entity-id` (one record),
`--actor` (who), `--action` (what - `hold`, `waive`, `extend`, `revoke`, `transition`),
and a `--since`/`--until` window, with `--limit` and `--offset` for paging.

The decision commands write their own actions, so the questions an auditor actually asks have
one answer each: `--entity interest_waiver --action extend` is every waiver renewal, and
`--entity declaration --action hold` is every inspection hold ever placed.

Exit: 0 answered.

### `dutyloom config show`

Show settings and schema version.

Exit: 0 answered.

### `dutyloom config unset`

Clear one setting override, or every override with `--all`, back to the default the
program carries. The reply says what the setting held and what is in force now, so a
cleared rate is visible rather than assumed.

An unknown key is refused instead of reported as cleared, because "cleared" on a key
that never existed reads like success and hides the typo. Clearing a key that holds
nothing is an answer, not a failure: the override is not there.

`--dry-run` clears the setting and rolls it back.

Exit: 0 cleared or already absent; 2 an unknown key, a key named together with `--all`,
or neither named.

### `dutyloom config set-tax-rate`

Record the tax rate from the time of the change. The tax base is customs value plus duty.
Earlier filings keep their original rate through corrections, including after `config unset`.

`--dry-run` sets the rate and rolls it back.

Exit: 0 changed; 2 invalid rate.

### `dutyloom config set-fee`

Record the per-line fee from the time of the change. Each line of a correction,
including a new line, uses the fee in force at first lodgement.

`--dry-run` sets the fee and rolls it back.

Exit: 0 changed.

### `dutyloom config set-late-interest`

The annual rate reported as interest on duty paid late, and the grace days before it starts
(default 0). The figure is reported and never posted: `report aging` and `report plans` show
it beside the balance, but it enters no ledger row, no trial balance and no allocation,
because a broker who has not decided to charge it should not have it in the books.

`--dry-run` sets the interest and rolls it back.

Exit: 0 written.

### `dutyloom config set-hold-review`

How long an inspection hold may run before it counts as overdue for review (default 14
days). The window is a setting rather than a constant because it is a promise to the
trader: a desk that clears holds in three days can say so, and `report holds` and `report
actions` then measure against that number. A hold past the window is reported as blocking,
with the days over.

`--dry-run` sets the days and rolls it back.

Exit: 0 written.

### `dutyloom config set-heading-documents`

Set the documents one tariff heading asks for, on top of the regime's own list.

Some goods need a paper the rest do not: a health certificate for food, an analysis sheet for
chemicals. The authority says which, so the mapping is imported as a heading code and its kinds
rather than assumed. `--kind` is repeated once per document, and giving none clears the heading.

The mapping appears in `config show` as `heading_documents`, and it joins the regime's own list in
the `documents` check of `declaration readiness` and in lodgement: a declaration is refused while a
kind its lines' headings ask for has not been filed with `dutyloom declaration attach`.

`--dry-run` sets the list and rolls it back.

Exit: 0 saved; 2 an unknown heading or a kind that is not a code.

### `dutyloom config set-required-documents`

Set which documents a declaration must be filed with before it is lodged.

What has to go with a declaration is the authority's rule, not this tool's, so the list is imported
rather than assumed: with no `--kind` given nothing is demanded and lodgement asks nothing. Each
`--kind` is a code (`invoice`, `bill-of-lading`, `certificate`), repeated once per document. The list
appears in `config show` as `required_documents`, in `declaration readiness` as the `documents`
check, and lodgement refuses while a required kind has not been filed with
`dutyloom declaration attach`.

`--dry-run` sets the list and rolls it back.

Exit: 0 saved; 2 a kind that is not a code.

### `dutyloom config set-lodgement-window`

How many days after a shipment arrives a declaration may still be lodged; `0` means no window, which
is the default. The window is a rule of the regime, not of this tool, so it is imported rather than
guessed: a jurisdiction that allows none leaves it at zero.

The window has one consumer that matters: `declaration lodge` refuses a declaration whose shipment
arrived more than the window allows, and `declaration readiness` reports it as a failing check before
anybody tries.

`--dry-run` sets the window and rolls it back.

Exit: 0 set; 2 a negative window.

### `dutyloom config set-write-off-limit`

The amount above which abandoning a balance needs a second pair of eyes. Zero means
no limit. A broker who can write off any balance alone can hide a bad debt by calling
it uncollectable, so above this figure `declaration write-off` needs `--approved-by`
naming somebody other than the actor doing it. Shown by `config show` as
`write_off_limit`.

`--dry-run` sets the limit and rolls it back.

Exit: 0 set; 2 a negative amount.

### `dutyloom config set-drawback`

Set the drawback rate and window.

`--dry-run` sets the terms and rolls them back.

Exit: 0 changed.

### `dutyloom declaration set-line-preference`

Claim a preference program on a line, or drop the claim by leaving `--program` out. A program is
a reduced rate against a certificate, so the certificate reference is required for a program that
asks for one and refused for a program that does not - a certificate recorded against nothing is
the same mistake seen from behind. An unknown or inactive program is refused, and so is a line
belonging to another declaration. The line's `preference_program_id` and `certificate_ref` come
back on the payload.

`--dry-run` claims the program and rolls it back.

Exit: 0 changed; 2 unknown or inactive program, missing or unwanted certificate, or another
declaration's line.

### `dutyloom declaration set-line-licence`

Name the licence a restricted line is lodged under, or clear it by leaving `--licence` out. The
reference is checked against the licences the trader actually holds for that heading and that are
valid on the day being lodged: a licence number typed from memory is the one that turns out to be
somebody else's, or expired last month.

`--dry-run` names the licence and rolls it back.

Exit: 0 changed; 2 no licence with that reference for this heading and day.

### `dutyloom declaration set-costs`

Correct freight, insurance, other costs or the fx rate on a draft or amended
declaration. Costs left out keep their current value. `--fx-rate` explicitly overrides
the rate for the next assessment. That version records the override as its `reason`,
visible in `declaration history`. Subsequent corrections keep the corrected rate
unless another explicit override replaces it.

`--dry-run` changes the costs and rolls them back.

Exit: 0 changed; 2 declaration not open, or a rate with more than six decimals,
that is not a number, or that is not positive.

### `dutyloom payment reverse`

Mark a payment the bank returned. The payment stays on the record with its reason,
every allocation it made is undone, and the declarations it paid return to
`assessed` and owing.

`--dry-run` reverses the payment and rolls it back: the declarations it names would owe again, and nothing moved.

Exit: 0 changed; 2 already reversed, no reason given, unknown payment, or a
declaration that was already released.

### `dutyloom payment refund-open`

Claim back money the ledger is holding and no charge claims. That is either an
allocation above the assessment total or a credit left on the account when an
amendment shrank a charge the payment had already covered. The ceiling is what is
held, less every claim already made for that trader that is neither rejected nor withdrawn.

`--dry-run` opens the claim and rolls it back, so the report is the claim the write would
make: same ceiling, same refusals, nothing on the ledger.

Exit: 0 opened; 2 no reason, nothing overpaid, or a claim larger than what is held.

### `dutyloom payment refund-submit`

Send an open claim to the authority.

`--dry-run` sends the claim and rolls it back.

Exit: 0 submitted; 2 the claim is not open.

### `dutyloom payment refund-decide`

Record the decision: `--approve` or `--reject --note "reason"`.

`--dry-run` records the decision and rolls it back: the claim stays where it was.

Exit: 0 decided; 2 a rejection without a note, or a claim that is not submitted.

### `dutyloom payment refund-pay`

Record that the refund left the account, with the reference it left under.

`--dry-run` records the payment and rolls it back: the claim is still owed afterwards.

Exit: 0 paid; 2 a claim that was not approved, or no reference.

### `dutyloom payment refund-withdraw`

Take a claim back before the authority decides it - an open or submitted one - with the reason
it went, which is required. A claim opened against the wrong assessment, or one the trader asked
to hold, leaves the queue without pretending it was refused: a rejection is a decision, and
counting a withdrawal as one makes the refusal figures wrong. A withdrawn claim stops counting
as open and shows in its own bucket on `report refunds`.

`--dry-run` takes the claim back and rolls it back.

Exit: 0 changed; 2 wrong state or blank note.

### `dutyloom payment refund-amend`

Correct the amount on an open refund claim. A claim is written from a first reading of the file and
the figure is often wrong: the overpayment turns out smaller than it looked, or the receipt that
arrived covered more than the claim asked for. Leaving it wrong means submitting a number the
authority will bounce, or giving back less than the trader is owed.

Only an open claim can be amended. Once it is submitted the amount is the authority's to decide, and
a decided or withdrawn claim is not a draft. The new figure is checked against the overpayment the
same way a new claim is, and a note is required and stays on the audit trail.

`--dry-run` corrects the amount and rolls it back.

Exit: 0 amended; 2 not open, no note, zero or a figure the overpayment does not cover.

### `dutyloom payment refund-reopen`

Put a withdrawn refund claim back in the queue once the file supports it again - the payment
receipt arrived, the amended assessment came through, the trader gave the instruction. Reopening
keeps one claim against one overpayment; opening a second would leave the first reading as taken
back for ever.

Only a withdrawal reopens. A rejection is the authority's decision, and putting it back in the
queue would pretend nobody decided anything. The overpayment is re-checked on the way in, so a
claim whose credit has been spent elsewhere while it sat out is refused rather than reopened into
a queue that would refuse it again. A reason is required and stays on the audit trail.

`--dry-run` reopens the claim and rolls it back.

Exit: 0 reopened; 2 not withdrawn, no longer covered, or no reason.

### `dutyloom payment refund-list`

Refund claims with the declaration behind each one and how many days it has been open, so the oldest
in the queue can be chased first. A queue without ages is a list of names: a claim submitted three
weeks ago and one opened this morning look the same.

`--trader` narrows it to one trader, `--state` to one state (`open`, `submitted`, `approved`,
`rejected`, `paid`, `withdrawn`), and `--limit` caps the list.

Exit: 0 read; 2 unknown trader.

### `dutyloom payment refund-show`

One refund claim with the money behind it: the declaration, the trader, the amount claimed, the
`overpaid` figure the ledger holds beyond the assessment, how much of it `claimed` across the
claims against that assessment, `uncovered` for the part no overpayment covers, and
`can_withdraw` for whether it can still be taken back.

Exit: 0 answered; 2 no such claim.

### `dutyloom payment allocate-held`

Apply every payment still holding money to its own trader's oldest charges.

Money arrives, is recorded, and the allocation happens later - or does not happen, because the charge
it was meant for was voided, amended or not yet written. That money sits on the payment, the ageing
report chases charges it already answers, and the trader's statement shows a credit that is really a
settlement waiting to be made.

The sweep reads the payments still holding money, oldest first, and applies each to its own trader's
charges, oldest first: the same order and rule a single allocation uses. It never invents money - a
payment settles what is owed and whatever is left stays as credit. A payment with no charge to claim
it is listed under `skipped` rather than reported as settled.

`--dry-run` says what would be applied without applying it; `--trader` narrows the sweep to one
account.

Exit: 0 swept (or nothing to sweep); 2 an unknown trader.

`--dry-run` reads the plan from the same walk the real run makes, so the charges it lists are the
ones the money would reach and the amount left on each payment is the amount that would stay
there. A payment with nothing to claim is skipped in both, with the reason.


### `dutyloom payment receipt`

One payment as the trader is shown it, with the declarations it settled.

The internal view of a payment names the assessments it touched; a receipt names the declarations,
because that is the paper the trader holds. It carries the payer, the amount, the method and the bank
reference, the day it was received, each declaration it cleared with the amount that landed on it,
and what is still unapplied. A reversed payment is reported as reversed with its reason rather than
hidden, so the trader is not holding a paper the file denies.

Exit: 0 receipt; 2 an unknown payment.

### `dutyloom payment receipts`

A trader's payments as receipts, newest first, with how much of their money is still in hand.

Exit: 0 list; 2 a limit below one or an unknown trader.

### `dutyloom payment find`

Find a payment by whatever the bank or the trader is holding: part of a bank
reference, an exact amount, a trader, a day range, or any mix of them. Each row
shows the trader, the method, the reference, when it was received, what is still
unapplied and how many allocations it carries.

`--unapplied-only` leaves out money already settled. A search that finds nothing
is an answer: the receipt has not been recorded.

Exit: 0 always when the search runs; 2 when there is nothing to search for, an
unreadable amount, or an unknown trader.

### `dutyloom payment unallocate`

Take one allocation off a payment so the money goes back to unapplied. Use it when
a receipt was applied to the wrong charge: the bank's money is real, so the payment
stays and only the link to the charge is removed. Name the charge with
`--declaration` or the allocation with `--allocation`, and give a `--reason` - the
removal is recorded on the audit trail with the payment, the charge and the amount.

The charge's outstanding goes back up by the amount taken off; its state is left
alone, so a declaration marked paid that is no longer paid shows as outstanding in
every report.

`--dry-run` finds the allocation and rolls the correction back, so the charge is still paid afterwards.

Exit: 0 corrected; 2 no reason, no charge or allocation named, an allocation from
another payment, a reversed payment, a charge the payment never paid, or two
allocations to the same charge without naming one.

### `dutyloom payment reconcile`

Use a positive bank amount for a receipt and a negative amount for its reversal.
Zero is invalid. Each side pairs once on its own date. Rows for a reversed
payment are labelled `returned`. A missing counterpart remains an exception.

Match a bank statement CSV (`value_date`, `amount`, optional `reference`) against
the payments recorded for one trader. Each line is reported as `matched`,
`returned`, `probable`, `amount_mismatch`, `ambiguous`, `unmatched_statement`, or - for a
payment the bank never showed - `unrecorded_payment`. Nothing is written.

Exit: 0 every line paired; 1 exceptions remain; 2 unknown trader, unreadable
statement, or a negative tolerance.

### `dutyloom report lodgement-queue`

Which open declarations can be lodged now, and what is holding the rest.

Every row is the answer `dutyloom declaration readiness` would give, so the queue cannot say a
declaration is ready and then have the desk refuse it. `ready_rows` comes first, oldest arrival
first, because the lodgement window runs from the day the goods landed; `blocked_rows` follows with
the checks that failed, named, so the work is obvious. Each row names the declaration, its state,
the trader, the shipment and how many days it has been since arrival.

Exit: 0 report; 2 a limit below one.

### `dutyloom report lodgement-preview`

Preview every draft on one shipment in a single call: the charge each would raise, the
total for the consignment, whether each would go through, and the headings where quota
is short. Nothing is lodged, assessed or consumed.

`would_lodge` is true only when every draft would go through; a shipment with no drafts
is false, because there is nothing to lodge.

Exit: 0 always when the report runs; 2 an unknown shipment reference.

### `dutyloom report merge-candidates`

List the shipments carrying more than one open draft declaration, with the lines and
declared value on each draft, so a pair that is really one consignment can be folded
together with `declaration merge` before lodgement instead of after.

`spare` is how many drafts are surplus: three drafts on one shipment is two too many.
Only drafts are listed; lodged declarations have already been charged.

Exit: 0 always when the report runs; 2 a limit below one.

### `dutyloom report unapplied`

Money the broker is holding that no charge has claimed, oldest first.

A payment is recorded when it arrives and applied to assessments afterwards, and the gap between the
two is the broker's liability: the trader's money is in the client account and nothing on the file
says which charge it settles. Each row names the payment, the trader, the amount, how much of it is
still unapplied and how many days it has been held; `traders` totals it per trader and `total` is
the whole book.

The rule is the ledger's: unapplied is the payment less what allocations took from it, and a
reversed payment holds nothing because the money went back.

Exit: 0 report; 2 a limit below one.

### `dutyloom report documents`

The documents filed in a period, as a register rather than a list.

`--since` and `--until` are ISO-8601 instants. Each row names the kind, the reference on the paper,
the declaration and the trader it was filed with, the day it was issued and the instant it was
filed. `kinds` counts them by kind with how many declarations and traders each kind reaches: twelve
invoices across eleven declarations is a paper filed twice, and no certificate at all is the thing
the authority asks about first.

Exit: 0 register; 2 a period that ends before it starts.

### `dutyloom report document-timing`

Lodged declarations whose papers came after the entry, or never came.

A declaration is lodged with its invoice and its bill of lading, and the desk checks them at the
time; a paper filed afterwards is one the desk did not have when the entry was made. The report puts
the two timestamps that already exist side by side - the day the declaration was lodged and the
instant each document was filed - and keeps only the declarations with a finding: those with no
papers at all (`no_documents`) and those with papers filed after lodgement (`filed_late`).

It does not decide what is acceptable. It names the declarations and leaves the judgement to the
broker who knows the file.

Exit: 0 report; 2 a limit below one.

### `dutyloom report release-plan`

Which declarations on a shipment can be released now, and what is still owed.

Release happens declaration by declaration and only once the charge is paid, so the desk standing at
a consignment needs one answer: the declarations ready to go, the ones still short, and the total to
collect - the number the trader is rung about. Each row carries the declaration, its state, the
trader, the charge, what is outstanding and whether an inspection is holding it.

The balance is the ledger's own, so a plan cannot promise a release the desk would refuse. A draft is
not in the plan at all: nothing has been charged, and a draft is a piece of work rather than a
payment. A released declaration is counted in `released` instead.

Exit: 0 nothing is left to collect; 1 something is still owed; 2 an unknown shipment.

### `dutyloom report manifest-check`

Compare a shipment's declared lines with a packing list.

The desk declares from the invoice and the goods are counted off the packing list, and where the two
disagree the consignment is held at the port. The file is a CSV with `heading` and `quantity` columns
(`description` is optional), one row per counted line; the same heading twice adds up.

Each heading the declaration and the list have between them gets a row with the declared quantity,
the counted quantity, the difference and a verdict: `matches`, `quantity differs`, `not declared`
(counted but never declared) or `not on the manifest` (declared but never counted). Nothing is
stored - the packing list is evidence the desk holds, and this is an answer about it.

Exit: 0 everything matches; 1 something differs; 2 an unknown shipment or a file that cannot be read.

### `dutyloom report heading-documents`

Which headings ask for a paper of their own, and who is still short of it.

A heading's document rule lives in the settings, which is the right place for it and the wrong place
to read from: nobody auditing the book reads a settings table. This is that mapping read as a list -
the heading, its description, the kinds it asks for - with the open declarations carrying that
heading and the ones still missing a paper. A heading with a rule and nothing missing still appears,
because that is the row that says the rule is being kept.

`report document-gaps` reads the same rules, so the two cannot disagree about what a declaration is
waiting for.

Exit: 0 report; 2 a limit below one.

### `dutyloom report document-gaps`

Which open declarations are still missing a document the desk asks for.

The kinds come from `dutyloom config set-required-documents`; with none configured the report says so
and reports nothing, because nothing is demanded. Each row names the declaration, its state, the
trader, the kinds already filed and the kinds still missing, so the papers can be collected in one
pass instead of discovered one refusal at a time.

Only drafts and amended declarations are read: once a declaration is lodged, the papers it went with
are the record of what was presented, and a gap there is a finding about the file rather than a task.

Exit: 0 report; 2 a limit below one.

### `dutyloom report drift`

Compare the rule recorded on each assessed line with the rule the schedule holds
now. The stored duty is never recomputed.

Exit: 0 nothing drifted; 1 at least one line drifted; 2 no assessment to check.

### `dutyloom report shipment-cost`

Add the charges assessed on a shipment's declarations to the freight, insurance
and other costs converted at each declaration's recorded rate, and state the
effective rate in basis points.

Exit: 0 answered; 2 unknown shipment.

### `dutyloom report month-close`

Read the month with `--month YYYY-MM` and optionally `--trader CODE`. The desk's
first midnight starts the month. The next month's midnight belongs to the next month.

`opening` carries the prior closing balance. `assessed` counts first versions only.
`amendments` adds each replacement less its predecessor on the replacement's
lodgement date. `voids` is the positive amount to subtract on cancellation.
A correction keeps existing payments and carries write-offs up to the remaining
unpaid duty. Any excess write-off is restored on the correction date. A void restores
the outstanding write-off before subtracting the charge.
A correction from $1,000 to $800 adds -$200, even if the original charge was in
another month. A later void subtracts $800. Neither rewrites the earlier month.

To reconcile, add assessments and signed amendments to opening. Subtract voids,
gross collections and write-offs. Add reversals, paid refunds, credit refunds,
restorations and recoveries. Subtract funded drawback awards. The result is
`closing`, outstanding duty less credit. The movement names and amounts come from
`report trial-balance`. A receipt and its reversal belong to their own dates.

Exit: 0 answered; 2 a malformed month or unknown trader.


### `dutyloom report compliance-pack`

One consignment's risk checks and readiness in a single answer: the price, classification
and origin checks run over the drafts on the shipment, plus the readiness list per draft.
`clear` is true only when nothing was flagged and every draft is ready to lodge, and
`unready` names the drafts that would be refused.

`--threshold` sets how far below the median counts for the price check, in percent, and
`--min-samples` how much history a comparison needs. A shipment with no drafts is not
flagged, because there is nothing to check.

Exit: 0 read; 2 an unknown shipment, a threshold outside 1-99, or a minimum below one.

### `dutyloom report origin-check`

Draft lines claiming an origin the same goods never came from: the line, the origin it
claims, the origin its description usually has, how many earlier lines the comparison
rests on, and whether a preference is being claimed on the strength of it.

A line that claims a preference on an unusual origin is listed first, because that is the
one with money attached. Descriptions are compared without case or extra spacing, and a
description with fewer than `--min-samples` earlier lines is left alone.

Exit: 0 read; 2 a minimum below one, a limit below one, or an unknown trader.

### `dutyloom report classification-check`

Draft lines filed under a heading the same goods never used before: the line, the heading
it claims, the heading its description usually takes and how often, and how many earlier
lines the comparison rests on.

Descriptions are compared without case or extra spacing, and the history is the trader's
own filing. A description with fewer than `--min-samples` earlier lines is left alone.

Nothing is refused: the report names the line and the broker decides whether this one is
the correction or the mistake.

Exit: 0 read; 2 a minimum below one, a limit below one, or an unknown trader.

### `dutyloom report price-check`

Draft lines priced well below what the same trader has already paid for the same heading,
deepest discount first: the line, the trader's median for that heading, how far below it
the line sits in basis points, and how many earlier lines the median came from.

The comparison is the trader's own history, not the world's, because two importers buy the
same code at different prices. A heading with fewer than `--min-samples` earlier lines is
left alone. `--threshold` sets how far below counts, in percent (default 25).

Nothing is refused: the report names the line and the broker decides whether the invoice
needs a second look.

Exit: 0 read; 2 a threshold outside 1-99, a minimum below one, a limit below one, an
unknown heading, or an unknown trader.

### `dutyloom report amendment-variance`

What each amendment did to the charge, and why. Every amended declaration is read from
its first assessment version to its latest: what it was charged, what it is charged now,
the difference and its direction, the number of versions, and the reason the broker gave
when the amendment was opened.

The totals split the money into `raised` and `lowered`, and `by_reason` and `by_trader`
fold the same movement by why and by whom, biggest net first. A declaration with one
version is not in the report - nothing moved - and a voided one is left out.

Exit: 0 read; 2 a limit below one, a negative `--top`, an instant that does not parse, or
an unknown trader.

### `dutyloom report amendments`

Every declaration that has more than one assessment version, with the number of versions,
the first total, the current total and the signed difference, largest movement first. The
headline counts cover the whole book - how many went up, how many went down, how many were
re-assessed without changing, and the net movement - while `--biggest` only trims the rows.

Options: `--trader CODE` narrows to one trader, `--biggest N` sets how many rows to list
(default 20).

`--by-trader` folds the amendments per trader and moves the rows over to that view: how many,
how many went up, how many went down, the net movement and the worst single movement in either
direction, kept with its sign by magnitude so a trader corrected down twice does not hide
behind a small net. An amendment is the process working; a trader whose declarations move every
time is a trader whose paperwork arrives wrong, which is a conversation about the goods rather
than about the duty. The `traders` array is on the payload either way.

`--by-reason` folds them by the reason typed when the amendment was opened. That reason lives
only in the audit trail, so it is read from there: the current state of a declaration says
nothing about why it was ever amended, and one amended and then lodged looks exactly like one
that was never touched. `declarations` counts distinct declarations, because one declaration
amended three times for the same reason is one bad piece of paperwork rather than three. One
grouping at a time.

Exit: 0 read.

### `dutyloom report voids`

Voided declarations with the reason recorded on each, how long ago it was voided and the
charge that left the book with it, grouped by reason so a repeating cause shows up as a
pattern rather than ten separate numbers. A void with no reason recorded is grouped as
`not stated` instead of being dropped.

Options: `--trader CODE` narrows to one trader, `--limit N` lists only the N biggest voids
(the reason groups always cover the whole book).

Exit: 0 read.

### `dutyloom report pipeline`

Every open declaration grouped by the stage it is waiting in - draft, lodged, assessed,
paid, on hold, amended - with the count, the age of the oldest file and the duty still owed
in each stage, plus a list of the declarations that have not changed state for
`--stuck-days` (default 14). Released and voided declarations are finished business and
stay out; a held declaration counts as held whatever it would resume into, because the
stage a file is in decides who has to act next.

Options: `--trader CODE` narrows to one trader, `--stuck-days N` sets what counts as stuck.

`--by-trader` folds the open files per trader instead of by stage, sorted by the money parked
rather than the count: the stage view says where the queue is and the stuck list says which file
stopped, and this says whose queue it is - the answer when a client calls to ask where their
goods are. Each row also names `oldest_declaration`, the file to open first, and `by_stage`,
how that trader's open files are spread: four files all in draft needs a different call from
four spread across paid and held, and the total cannot tell the two apart. `money_by_stage` is
the same split in money: ten drafts with nothing assessed hold no duty, while one assessed file
nobody released holds all of it. The `traders` array is on the payload either way.

Exit: 0 read.

### `dutyloom report clearance`

Days from lodgement to release for every declaration that has both dates: the median and
mean across the whole book, the slowest clearances with the trader they belong to, and a
month-by-month table so a desk can see the trend rather than one number. A declaration
released without a recorded lodgement is left out instead of counted as zero days.

Options: `--trader CODE` narrows to one trader, `--slowest N` sets how many of the slowest
clearances to list (default 10).

`--by-port` folds the clearances per port, the slowest median first: demurrage is charged by the
day at one gate, so the port that clears slowly costs money whatever the book-wide median says.
Each row carries the count, the median, the mean and the worst clearance, and the `ports` array
is on the payload either way.

Exit: 0 read.

### `dutyloom report trader-compare`

Two traders side by side, in the same shape: duty declared, files lodged, what is
outstanding, what was written off, open disputes, credit held, the ceiling if one is set
and the collection ratio. `differences` orders the gaps by size, so the measure that
separates them reads first.

Both sides come from the same rules their own reports use, so a comparison cannot disagree
with the reports it draws on. A trader with no declarations is still shown: never traded is
an answer.

Exit: 0 compared; 2 the same trader twice, or an unknown trader code.

### `dutyloom report actor-workload`

Who touched the book in the window, busiest first: the number of audited events per actor,
the events folded by action, the money that passed through the changes carrying an amount,
and when each was first and last active.

Counts, not scores. The same number means different things for a lodgement clerk and a
credit controller, so the report says what was done and leaves the judgement out.

Exit: 0 read; 2 a limit below one, or an instant that does not parse.

### `dutyloom report inspections`

Every hold for inspection in the window, read from the audit trail because a declaration
can be held more than once: when it was held, when it came off hold, how long it lasted,
and the reason given. An episode still open is counted with its age so far.

The totals say how many files were read, how many were held at all, how many episodes there
were, the median and longest duration, and how many are open now, with the reasons folded
into `by_reason`.

Exit: 0 read; 2 a limit below one, a negative `--top`, an instant that does not parse, or
an unknown trader.

### `dutyloom report holds`

Every declaration held for inspection, the longest-held first, with the reason, the state it
will resume into, the money still owed on it, and how many days it has waited. A hold stops
work without stopping the clock: the goods sit, the charge stays, and the broker is
answerable for both. Each line carries `review_by` - the held day plus the review window set
by `config set-hold-review` - and `overdue_days`, so a hold nobody has looked at is visible
as such instead of blending into the ones being worked.

`--by-reason` folds the held declarations into one row per reason typed on the hold, with
the count, the longest wait in that group, how many of them are past review, and the money
stuck behind them. The reason is free text, so case and repeated whitespace are collapsed
before grouping and an empty reason keeps its own `unstated` row. The `reasons` array is on
the payload with or without the flag: a reason that repeats is a process problem, and one
row makes that visible where ten declaration numbers do not.

`--by-trader` folds them by the trader whose goods they are, worst first by the money stuck
rather than the count: one hold on a large consignment costs the trader more than three on small
ones, and the report is read to decide what to deal with first. The `traders` array is on the
payload either way. One grouping at a time.

Exit: 0 read.

### `dutyloom report disputes`

Every charge the client is arguing about: declaration, trader, the money at stake, the
reason, who opened it, and how many days the argument has run, oldest first. An open
dispute is money nobody can act on - it cannot be written off and should not be chased -
and the age is the only part of it that is nobody's decision.

Exit: 0 read.

### `dutyloom report recoveries`

Every recovery of a written-off debt, one per line: which declaration, which write-off,
how much, when, and who took the money, oldest first, with `--since` and `--until` to
bound it. The trend report counts recoveries by month and the write-off report counts them
by trader; a reconciliation needs the movements themselves. They are read from the audit
trail, because a recovery has no table of its own.

`--by-trader` folds the recoveries per trader, largest total first: whose debt turned out to be
collectable after all. That is worth knowing before the next credit decision on the same
account, and it is the reason a write-off is not always the end of the story. The `traders`
array is on the payload either way.

Exit: 0 read; 2 an instant that does not parse.

### `dutyloom report refunds`

Every refund claim grouped by state - open, submitted, approved, rejected, paid - with the
count and the money in each, plus the open claims oldest first with the trader and the
declaration they came from. A rejected claim stays in its bucket because it is money the
trader asked for and did not get; it never appears in the open list, because nobody has to
act on it.

Options: `--trader CODE` narrows to one trader's claims.

`--by-reason` folds the claims by the reason the overpayment was explained with, through the
same fold the write-off reasons use, and moves the rows over to that view. Each row carries
what was claimed, what has actually been paid back and how many claims were refused, because a
reason that keeps being claimed and never paid is a process nobody has noticed and one number
could not say it. `--by-refusal` folds the refused claims by the note the decision was written
with instead, which is the only place the ledger says why a trader did not get their money
back; asking for both groupings at once is refused rather than guessed at. `--by-trader` folds
them per trader, the one with the most still waiting first: how many claims, how many are open,
what has come back, what was refused and what was asked for. The `reasons`, `refusals` and
`traders` arrays are on the payload either way.

Exit: 0 read.

### `dutyloom report trial-balance`

Opening includes every movement before the window. The charges line includes
only first versions. Add signed amendments and subtract voids as in `report month-close`.

One page for the end of a period: how much was charged, how much came in, how much went
back out as refunds and credit, how much was abandoned, and the position at the end.
The window includes its start and excludes its end. A date alone for `--until`
includes that whole desk day. The closing position includes all earlier movements,
even those before `--since`. Closing equals outstanding duty less the credit held.

- A receipt counts on its bank date. A reversal counts separately when it happens.
- A paid claim and a credit refund each reduce the money held for the trader.
- A recovery reinstates the recovered debt as the new receipt pays it.

Exit: 0 read; 2 an instant that does not parse.

### `dutyloom report bad-debt`

What the ledger gave up on, month by month: balances written off, recoveries for older
debts, and money handed back as credit. It ends with `--month` (default: this month) and
runs `--months` back (default six). One month's total says nothing on its own - a single
large abandonment and a dozen small recovered ones look the same in a figure - so the
months sit side by side and the trend is the point.

Exit: 0 read; 2 a month that does not parse, or a count below one.

### `dutyloom report credit-ceiling`

Each trader's ceiling against what they owe, worst position first: the limit, the exposure, the room
left, how much of the ceiling is used, and whether the trader is already past it. A trader at 80% or
more of their ceiling is flagged `nearly_full`, which is the warning worth having before the next
lodgement is refused.

Traders with no ceiling are listed apart in `without_ceiling`, because trading without one is a
decision too and it should be visible rather than absent from the list.

Exit: 0 read; the report reads even when a trader is past their ceiling.

### `dutyloom report credit`

Money the broker is holding and has not earned: a payment that no assessment claimed,
usually the difference a downward amendment left behind. Nobody chases it because
nothing is overdue - it is the broker's own liability - so the report ages it instead:
`oldest_days` is the age of the longest-held payment behind that trader's balance, and each
line carries the `bucket` it falls in (0-30, 31-90, 91-180, 180+) with a column total in
`buckets`. The longest-held comes first. `--min-days` narrows the list to money held at
least that long.

Exit: 0 read; 2 an unknown trader.

### `dutyloom report exposure`

One line per trader with anything on the books: `outstanding` (duty still owed),
`abandoned` (what is still written off after recoveries) and `credit` (money held that
no assessment has claimed), plus `declarations` behind the outstanding figure. The
three are never netted into one number: a credit is money the broker owes back and an
abandoned balance is money it decided not to collect. `net_due` is the only arithmetic
here - outstanding duty less the credit held, never below zero. `interest` is what each
trader's late balances have run up and `waived` counts the balances whose interest the broker
decided not to charge.

Options: `--trader CODE` narrows to one trader, `--min-interest AMOUNT` keeps only the
traders who owe at least that much interest - the list a collector works when the queue is
longer than the day.

Exit: 0 read; 2 an unknown trader.

### `dutyloom report write-offs`

One month of abandoned balances and recoveries, per trader. The two are reported
apart and never netted into one figure: a month that wrote off a debt and a month
that recovered an older one are different months, and the net is there to be
explained, not relied on. `still_abandoned` is what of this month's write-offs is
still given up on after any recoveries in the same window.

`--by-reason` turns the rows into the stated reasons instead of the traders, which is
the view that answers why the money was abandoned rather than who owed it. The reason
is free text typed by whoever made the decision, so case and runs of whitespace are
folded before grouping and a write-off with no reason becomes its own `unstated` row
rather than disappearing. `share_bp` is that reason's part of the abandoned money in
basis points, and the `reasons` array is always present, flag or not. `--reason` narrows
the month to one stated reason, matched through the same fold, and a recovery only counts
when it came against a write-off carrying that reason.

Exit: 0 read; 2 a month that does not parse, or an unknown trader.

### `dutyloom report dispute-outcomes`

```console
$ dutyloom report dispute-outcomes --since 2026-01-01T00:00:00Z
```

How the closed arguments ended, folded by state and by the words that closed them.
`report disputes` shows only what is still open, so a settled case used to vanish; this
is the record of how it ended. The age is reported per outcome rather than averaged
across them, because a fast withdrawal and a slow upheld case are different facts:
`mean_days` is the average for that row and `oldest_days` is its worst case. The
resolution text goes through the same fold the write-off reasons use, and a dispute
closed with no words is its own `unstated` row. The window reads `resolved_at`, so a
case belongs to the month it ended in.

Exit: 0 read; 2 an instant that does not parse.

### `dutyloom report cycle-time`

How long a declaration waits, split by whose wait it is: from the draft to the lodgement
(the broker's own speed) and from the lodgement to the release (the authority's), plus
the two added together. Each stage reports the count, median, mean and worst in whole
days, and `open_now` says how many files are still sitting in it.

A file still open is counted in the stage it is sitting in with its age so far, not
dropped. A voided declaration is left out, and `slowest` names the longest-running
files that have at least been lodged.

Every declaration created in the window is timed: a stage timed on a page of the book is
that page's speed, not the book's, so the command takes no page size.

Exit: 0 read; 2 a negative `--slowest`, an instant that does not parse, an unknown trader,
or an option the command does not take.

`--by-trader` folds the same waits per trader instead of by stage: files, the median wait
in each stage and the worst draft, slowest first. The stage view says how slow the book
is; this says whose files are slow.


### `dutyloom report punctuality`

```console
$ dutyloom report punctuality --since 2026-01-01T00:00:00Z
```

How long each trader takes to pay a charge, measured in days from the day it was raised to
the day it was covered in full, slowest first. Interest says what the lateness cost; this
says who caused it. `mean_days` is over the charges the trader actually settled and
`worst_days` is their worst case, so one bad month does not hide behind an average. A
trader whose charge is still open is listed with `still_open` and `open_amount` rather than
dropped. The window reads when the charge was raised, not when the money arrived.

Exit: 0 read; 2 an instant that does not parse.

### `dutyloom report reason-index`

```console
$ dutyloom report reason-index --since 2026-01-01T00:00:00Z
```

Every free-text reason the ledger writes down, from all four tables that carry one: a hold,
a void, a write-off and a dispute. Each of those already has its own report, read by a
different person on a different day, so the same sentence can be typed four times before
anyone notices it is the same sentence; this is the one place they meet.

The fold is the same one the individual reports use, case and repeated whitespace collapsed
with the words kept, but rows never merge across sources: a hold and a write-off are not the
same fact, and `source` says which is which. `sources` counts each table separately and
`amount` carries what that decision is holding, in the units the owning report uses.

Exit: 0 read; 2 an instant that does not parse.

### `dutyloom report scorecard`

```console
$ dutyloom report scorecard --trader ACME
```

One page per trader: how many declarations they lodged, held or voided, the duty declared,
what is still outstanding, what has been written off against them, how many charges they are
arguing about, and how long they usually take to pay. The individual reports answer one
question across the whole book, which is the wrong shape for somebody deciding whether to
renew a limit for a single trader.

Every figure comes from the rule its own report uses - the balance rule in `ledger.balances`,
the same open-dispute lookup, the same write-off rows - so a scorecard cannot disagree with
the report it summarises. `collection_ratio_bp` is the settled part of the declared duty in
basis points, and it is zero only when there is no duty to collect, which is a different
statement from "paid nothing". A trader with no declarations is left out: a row of zeroes is
noise in a list read to decide where to look.

Exit: 0 read; 2 an unknown trader or a limit below one.

### `dutyloom report licence-renewals`

The evidence behind each licence renewal coming up, one licence at a time.

A renewal application is not a form: the authority asks what the licence was used for, and the desk
answers with the declarations that cleared under it. The cases come from the licences inside
`--within-days` of their last day, soonest first and including the ones that have already lapsed -
a lapsed licence is the most urgent, not the least. Each row carries the trader, the heading, the
authority, the days left, and what was lodged under it: declarations, lines, quantity and duty, read
from the assessed lines that name its reference.

The rows are ordered by the duty behind them, so the case worth preparing first is at the top.

Exit: 0 report; 2 a negative window.

### `dutyloom report licence-gaps`

Which restricted headings a trader cannot lodge today, because no licence covers them. Every trader
is crossed with every restricted heading in the schedule, and a pair with no licence valid today is
a row: the trader, the heading, the authority and the `reason` - `no licence held`, an expired one
named with its end date, or one that starts later. "Expired" and "never held" are different phone
calls, so they are different rows. The payload counts the gaps and carries each trader's `gaps` and
`covered` headings, worst first.

Exit: 0 answered.

### `dutyloom report deadlines`

```console
$ dutyloom report deadlines --days 30
```

Every dated obligation inside the horizon on one list: active bonds, licences, open quotas and
bonded movements, soonest first, with `days_left` and a `status` of `overdue`, `due` or
`later`. The individual reports each answer their own question and each has to be remembered
and opened separately, which is how a licence renewal gets missed on a week when the bond was
the thing on everybody's mind; this one answers what is coming and says which report to open.

A date-only expiry lasts until the last second of its day, so a licence valid to the 31st is
not reported a day early. Nothing outside the horizon is listed, and an obligation already
past its date stays in while it is still inside the horizon: the row that has gone wrong is
the one that needs a decision today. `kinds` counts each table separately.

Exit: 0 read; 2 a negative horizon.

### `dutyloom report cover`

```console
$ dutyloom report cover --trader ACME
```

What is still owed beyond what the trader's active bonds could answer for. `report capacity`
asks whether a trader can lodge today; this asks the question a credit committee asks at month
end: of the money outstanding, how much sits behind a facility at all.

Headroom is not earmarked against a particular assessment, so `uncovered` is the outstanding
duty less the headroom on usable facilities, floored at zero - a large unused bond and a small
balance is not a debt. Only a bond that is active and not past its date counts towards
headroom; `lapsed_bonds` counts the rest, so a trader whose facility expired last week reads
differently from one who never had one. `cover_ratio_bp` is headroom as basis points of the
debt, capped at full cover, and it is zero only when there is nothing to cover. A trader owing
nothing is left out.

Exit: 0 read; 2 an unknown trader or a limit below one.

### `dutyloom report refund-gaps`

Money a trader has on account that nobody has claimed back. A downward amendment leaves a payment
bigger than the charge, and the difference sits on the account: the trader paid it, nothing owes it,
and until a refund claim is opened the broker is holding it without a reason. Each row carries the
trader, the `credit` balance, what is `claimed` by the claims standing against it, how many those
are and the `gap` between them, and the payload totals the gap. A withdrawn or refused claim gives
its money back to the gap, because nothing was paid out. `--all-traders` includes the ones with
nothing unclaimed.

Exit: 0 answered.

### `dutyloom report deferral-aging`

Bond room that was drawn and never released, by how long it has been held. A bond turns duty into
a promise: the goods clear and the money is owed on a date the facility defines, and the room only
comes back when the draw is released. Each row carries the bond, the declaration, the trader, the
amount and `days_held` with its `bucket` (`0-30`, `31-60`, `61-90`, `90+`), and the payload totals
what is held. The buckets are presentation; the money is whatever the ledger holds. A settle now
releases the oldest draws on the bond, so the room and the record of who held it stay in step, and
voiding a declaration still gives its draws back.

Exit: 0 answered.

### `dutyloom report top-traders`

```console
$ dutyloom report top-traders --by outstanding --limit 10
```

The traders ranked by `--by duty` (the default), `--by outstanding` or `--by declarations`, each
row carrying the position, the trader, the lodged count, the duty assessed and what is still
owed. The per-trader reports each sort by one fixed thing; this is the same book ranked the way
the person on the phone asked for it, and the ranking is a parameter because the rows are
identical and only the order changes.

A trader with nothing lodged in the window is left out rather than ranked last: a leaderboard of
a hundred traders where eighty have zero is a list nobody reads to the end. Ties break on the
trader code so two runs of the same report never disagree about who is third, and `--since` and
`--until` read the day each declaration was created.

Exit: 0 read; 2 an unknown ranking, a limit below one, or an instant that does not parse.

### `dutyloom report statements`

One statement per trader with a balance, biggest closing balance first, with the closing
balance, the interest, the waived count and the number of movements for each, plus the totals
across the book. The totals come from the same call as the individual statements, so a
month-end run cannot end up with a total that disagrees with the lines it is made of.
`--since` and `--until` set the window; everything before it becomes the opening balance.

Exit: 0 read.

### `dutyloom report plans`

Every payment plan that still owes money, with its instalments, the paid and outstanding
amounts, how many instalments are late, how much money those carry and how many days behind
the oldest one is, plus the next due date. The most overdue plan comes first. A plan with
nothing left to pay stays out even before it is closed, because the outstanding figure is
what the report is about.

Options: `--trader CODE` narrows to one trader's plans, `--overdue-only` keeps just the
plans with a late instalment - the queue a collector actually works.

Exit: 0 read.

### `dutyloom report plans-by-trader`

```console
$ dutyloom report plans-by-trader --trader ACME
```

The payment plans folded per trader, the one furthest behind first: how many plans, what is
still outstanding, how many are carrying a late instalment, the money in those instalments and
the worst lateness. `report plans` lists the plans themselves; this is the collector's view,
because a trader with three plans is one conversation about whether the arrangement is
working. The worst lateness is carried rather than an average, so one plan sixty days late
cannot hide behind two that are on time.

Exit: 0 read; 2 unknown trader.

### `dutyloom report waivers`

Every interest waiver ever recorded, newest first: the declaration, the trader, who decided,
why, the day it lapses and whether it is standing, expired or revoked, with `held_back` - the
interest that decision keeps off the books, computed with the waiver ignored, because a
report that asked the ledger what is owed would answer zero for every row. The lapsed list is
the useful one: a waiver nobody renewed is a charge that quietly started again.

Options: `--trader CODE` narrows to one trader, `--by-trader` adds the decisions up per
account - which trader's goodwill is worth the most, and how much of it has already lapsed.

`--by-reason` folds the decisions by the ground they were granted on and `--by-authority` by
the actor who granted them. The reason is free text, so it goes through the same fold the
write-off reasons use. Only standing decisions count towards `held_back` in either view: a
lapsed waiver costs nothing this month, and adding it in would make the largest row in the
report the one that no longer matters. An auditor asks who can give interest away before
asking why, so `--by-authority` exists beside the reason rather than instead of it.
`--by-month` folds them by the month they were granted in, oldest first, which is the view that
says whether the goodwill is growing: only standing decisions count towards the money, so a month
of waivers that have all lapsed does not read as an expensive month. One grouping at a time;
asking for two is refused.

Exit: 0 read.

### `dutyloom report drawback`

Drawback claims grouped by state - draft, submitted, approved, rejected, paid - with the
count and the claim money in each, plus every claim still in play with the days left in its
window, soonest first. `at_risk` is the money whose window closes within 14 days or has
already closed. A draft whose window has passed stays in the list and reads as late: that
is the row somebody has to be told about, and hiding it would make the report agree with
the ledger and lie to the trader.

Options: `--trader CODE` narrows to one trader's claims, `--state` keeps one state.

`--closing-only` keeps just the claims whose window shuts inside the warning period, late ones
included: the list somebody works through when there is still time to file. The state buckets are
still counted across every claim, so the headline figures do not shrink under the filter.

`--closing-days N` moves that warning period for one report, from the 14-day default out to a
month before a holiday or in to the week somebody is actually working. The payload carries a
`closing` block either way: `days` for the window in force, `count` and `amount` for the claims
inside it, `late_count` for the ones already past and `soonest_days` for the nearest deadline,
which is null when the window holds nothing so zero keeps meaning today. Two reports run with
the default agree about what "closing" means; only an explicit `--closing-days` moves it.

`--by-trader` folds the claims per trader and moves the rows over: how many, how many are
still open, what has been paid, what is at risk of lapsing and the soonest window left. One
account with four claims closing this month is one phone call, and `soonest_days` is the number
that call is about. A trader whose claims are all settled has `soonest_days` of null rather
than zero, because zero would read as closing today. The `traders` array is on the payload
either way.

Exit: 0 read.

### `dutyloom report interest`

Each unpaid layer has its own lodgement date and grace period. Compute simple
interest in whole cents on each layer, rounding down, then add the results.

What one month added to the late interest on each unpaid balance: `interest_in_month` is the
interest at the month's end less the interest at its start, with `interest_to_date` beside it
and the balance it was computed on. Waived and disputed balances are listed with nothing
accrued and a flag saying why, rather than dropped - a report that hid them would make a
decision look like a missing declaration. `--ignore-decisions` shows the figure those
decisions are holding back.

The basis is `balance_at_close`. Both endpoints use the principal at the close of
the month, or through today for this month. A later payment or reversal belongs to
its own month. A month that has not begun has no elapsed days and accrues zero.

Options: `--month YYYY-MM` (required), `--trader CODE`, `--ignore-decisions`.

Exit: 0 read.

### `dutyloom report instalment-calendar`

What the payment plans will collect, month by month, over the next `--months` months (6 by
default). Each month carries how many instalments are due, what they add up to, what has already
been paid against them and what is still outstanding, and the payload totals the window and counts
what is already late. Overdue instalments are reported apart from the calendar: they were scheduled
for months that have gone, and folding them into this month would make this month look better than
it is and the past look settled. Paid instalments are not scheduled again.

Exit: 0 answered; 2 a window of less than one month.

### `dutyloom report dwell`

How long goods sat between arriving and clearing. The desk controls the paperwork, not the vessel,
but it controls how long the paperwork takes, and that is the number a client asks about after the
second delay. Dwell is measured from the arrival instant to the last release on the shipment: a
consignment with four declarations is clear when the fourth is released, and averaging the four
would report a shipment that cleared in a day as one that took a week. Each row carries the
shipment, trader, arrival, `released_at`, `days` and `cleared`; the payload counts the cleared and
the waiting, gives the `average_cleared_days` and the `longest_wait`. A shipment that has not
arrived is not waiting, and one that has arrived without clearing has a wait counted to now, which
is the only number anybody can still shorten.

Exit: 0 answered.

### `dutyloom report digest`

`charged` includes first versions. `amendments` counts replacements and
`amendments_delta` gives their signed difference. Subtract `void_charge` for the
`voids` cancellations. Opening and closing agree with the trial balance.

```console
$ dutyloom report digest --month 2026-03
```

One month on one page: what was charged, what came in, what is still owed, the collection ratio,
how many declarations were voided and what duty left with them, how many were amended and the net
movement, how many are on hold and what is stuck behind them, how many items are on the desk's
list, and how many drawback windows are closing.

Voids and amendments count in their own month. Held amounts and closing drawback
windows use the position at that close. The exceptions queue is live and has no saved
monthly snapshot. Its count is available for the current month and is `null` for others.

Exit: 0 read; 2 a month that does not parse.

### `dutyloom report collections`

Money received in one month, split by how it arrived - cash, card, transfer, cheque, credit
note, bond draw - with the count, the total received, the reversed part and the net for each
method, biggest net first. A method nobody used is left out rather than shown as a zero
row. Reversals are counted in the method that received the money, so the net is what stayed.

Options: `--month YYYY-MM` (required), `--trader CODE` narrows to one trader.

`--by-trader` shows who paid instead of how they paid: one row per trader with the count, what
arrived, what was reversed, the net and the methods they actually used. The method view answers
how much of the month is safe; this one answers the other half of a collection call, and a
trader who has switched from cheque to transfer is visible as a change in that list. The
`traders` array is on the payload either way.

Exit: 0 read.

### `dutyloom report day`

The cash-up for one working day on the desk's calendar: what was lodged, what was assessed, what was
collected, what came back, what was abandoned, and what is still owed from that day's charges. The day
is cut in the operator's timezone, so a receipt taken at 00:10 belongs to the day the desk worked. The
answer says which calendar it used.

Only first lodgements enter assessed and the heading breakdown. Signed amendments and voids
have their own columns in the day and week books and exports. Opening and closing cover the
whole account. Outstanding follows the new charges of each day.

The answer also folds the duty by heading - which line cost what - because a lodgement that came out
higher than the quote is nearly always one heading. It lists the quotas the day drew on, heading by heading, with the room each gave up: that
is the figure that says the free window is closing.

`--by-trader` folds the same figures per trader, largest exposure first, so the question "who do I
chase" is one line per account rather than one per declaration.

Exit: 0 answered.

### `dutyloom report week`

A run of days ending on a chosen day, each counted on its own, with the run's total beside them. The
desk reads a week to find the slow day, so the days stay apart; the total is there so the same answer
can be read as one figure. `--days` defaults to seven. `--by-trader` folds the run per trader instead,
largest exposure first, which is the "who did the week" reading of the same run.

Exit: 0 answered.

### `dutyloom report cash`

`has_returns` is true when any payment was returned or any refund was paid.
It replaces the former `balanced` field. It says nothing about reconciliation.

What crossed the bank in one month: receipts, returned payments, refunds paid out,
what is still owed at the end, and the net that actually stayed. The three
movements are kept apart rather than netted, so the figures can be checked against a
statement.

Exit: 0 answered; 2 a malformed month or unknown trader.

### `dutyloom report dormant-traders`

Accounts that stopped lodging, and what they still hold here. A dormant trader is not a problem in
itself, but a dormant account with a bond, a credit balance or a licence is a problem nobody is
looking at: the bond keeps its room reserved, the credit sits unclaimed, and the renewal comes round
for an account that no longer trades. Dormancy is measured from the last lodgement - the act that
makes an account live - over `--days` (90 by default), and each row carries `last_lodged`,
`days_quiet`, `never_lodged`, `credit`, `bond_headroom` and the licence count. An account that never
lodged is listed apart from one that stopped: it has not gone quiet, it has not started, and the two
need different letters. The rows holding something come first.

Exit: 0 answered; 2 a window of less than one day.

### `dutyloom report capacity`

Whether this trader can lodge anything today: every bond with what is left on it
and whether it is usable now, the open quotas and their remaining quantity, and the
licences that still cover a heading with the days they have left. The verdict,
`lodge_ready`, is true only when a bond that is active and in date still has
headroom. `--trader` shows that trader's bonds, licences and quotas for headings
on their non-void declarations. A shared quota shows the quantity still available
to the desk after all traders' draws.

Exit: 0 answered; 2 an unknown trader.

### `dutyloom report forecast`

When the duty that is already owed is going to arrive: open instalments bucketed
into calendar weeks for `--weeks` ahead (default 8), the total falling due after
that window, and a separate undated line for money owed on an assessment the
trader never put on a plan. A dated instalment is never also counted as undated.
`--trader` narrows the undated balance to one trader.

Exit: 0 answered; 2 a week count below 1 or an unknown trader.

### `dutyloom report volume`

How many declarations the desk handled, month by month: created, lodged, released and
voided, oldest month first, with the totals across the window. A file can appear in the
lodged column of one month and the released column of the next, which is the shape a desk
with a backlog shows. `--months` keeps only the most recent months that had any activity.

Options: `--months N` (default 6), `--trader CODE` narrows to one trader.

`--by-trader` folds the work per trader instead, the one that lodged the most files first: volume
says how busy the desk was, and this says who kept it busy, which is where a fee review or a
staffing decision starts. The counts are the same ones the monthly rows use, so the two views
cannot disagree about how many files there were. The `traders` array is on the payload either
way.

Exit: 0 read.

### `dutyloom report licences`

Every licence the broker holds, soonest expiry first, with the authority, the trader, the
restricted heading, the covered days and how many are left, plus the counts of expired,
expiring and active. A licence whose last covered day is today still reads as expiring, not
expired: the goods can be lodged today, and a report that said otherwise would send someone
to the phone for nothing.

Options: `--trader CODE` narrows to one trader, `--expiring-days N` sets the warning window
(default 30).

Exit: 0 read.

### `dutyloom report transit`

Read unresolved journeys in deadline order. An overdue movement stays on this
report through a sweep. The exact deadline determines `overdue`. The warning
window for `closing` is `--closing-days` (seven by default).

Exit: 0 read.

### `dutyloom report shipments`

Every consignment with its mode, port, arrival, status and how many declarations are open
against it, the ones with nothing lodged first. `stuck` marks a consignment that has arrived,
has no open declaration and has been sitting longer than `--stuck-days` (default 7) - the
failure that costs demurrage rather than interest. An arrival date in the future reads as zero
days rather than a negative age, so a shipment that has not landed does not sort above the
ones actually at the port.

Options: `--trader CODE`, `--status expected|arrived|cleared|closed`, `--stuck-days N`.

`--by-port` folds the consignments into one row per port instead of one per shipment: the
count, how many are stuck, how many have nothing lodged against them, the oldest arrival and
the modes that port handles. Demurrage is charged by the day at the port, not by the trader,
so the pile that matters is the pile at one gate.

`--by-mode` folds the same book by transport mode instead: sea freight sitting for a fortnight
can be a late vessel, while air freight sitting for two days is already a problem somebody
chose not to solve. Both groupings apply the same stuck rule, so they never disagree about
which consignment is late, and `--by-port` with `--by-mode` is refused rather than guessed
at. The `ports` and `modes` arrays are on the payload either way.

`--by-trader` folds the same book per trader, the one waiting longest first: whose goods are at
the port, how many are stuck and how many have nothing lodged. The port view says where the
pile is, the mode view says what is moving, and this one says who gets the call. One grouping
at a time.

Exit: 0 read.

### `dutyloom report bonds`

Every bond, soonest expiry first, with the limit, what is drawn, what is available and the
days left, plus the totals a renewal needs. `status` is `closed` for a facility somebody shut,
`expired` once the last valid day has passed, `expiring` inside `--expiring-days` (default 30)
and `active` otherwise. A closed bond is listed last rather than dropped: an auditor asking why
a trader stopped lodging needs to see it closed, not absent.

Options: `--trader CODE` narrows to one trader, `--expiring-days N` sets the warning window.

Exit: 0 read.

### `dutyloom report actions`

A `plan_needed` row names the declaration and current unpaid amount after reassessment
cancels its payment plan. It has `due_soon` priority. A replacement plan or full
settlement clears the row.

Transits due within seven desk days are due soon. A transit past its deadline
blocks until its outcome is recorded. An expired bond with drawings or unresolved
transits and an expired licence named on an open declaration also block.

Everything waiting on a person: expiring licences and bonds, overdue instalments, open
refunds, held declarations, stale work, `credit_beside_abandoned_debt` - money
held on an account where a balance was written off, which is either a refund the
client is owed or a write-off that should never have happened - and
`credit_held_too_long`: unclaimed money held past `CREDIT_WARNING_DAYS` (90), because
the person who notices a credit that old is usually the client, by asking for it.

One list of everything waiting on a person, most urgent first: a licence or bond
running out, an instalment past its date, a refund approved and unpaid, a
declaration held for inspection, a declaration that has not moved in a fortnight.
Each row carries its priority (`blocking`, `due_soon`, `routine`), the date it
bites and the amount at stake. `--blocking-only` trims the routine work.

Exit: 0 answered.

### `dutyloom errors list`

Unexpected failures are recorded before the process exits: one JSON line per crash
in `$DUTYLOOM_ERROR_LOG` (default `<database>.errors.jsonl`), grouped by a
fingerprint built from the exception type, the message with its ids and numbers
masked, and the innermost frame. `errors list` prints the recent ones, `--counts`
groups them, and `errors show FINGERPRINT` prints the traceback that produced
them. The crashing command itself prints the fingerprint and the ledger path, so a
report from a colleague is one command to open.

When `DUTYLOOM_SENTRY_DSN` is set, the same crash is also posted to a
Sentry-compatible collector, with the fingerprint as the event id and the
environment taken from `DUTYLOOM_SENTRY_ENVIRONMENT`. Sending is best effort: an
unreachable collector never turns a broken command into a hung one, and the local
line is written either way.

Exit: 0 answered; 2 a limit below 1.

### `dutyloom errors show`

One recorded crash in full: the traceback, the command that ran and how many times
the fingerprint has occurred. The fingerprint is what the crashing command printed
on its way out, so opening a colleague's report is one command.

Exit: 0 answered; 2 an unknown fingerprint.

### `dutyloom audit summary`

The trail folded into counts by actor and by entity inside a `--since`/`--until` window, with
`--limit` rows per list. This is the supervisor's view rather than the record's: which actor
touched the most records, and which entity type was written to more than anybody expected, so
an unusual pattern shows up as a row instead of as an investigation.

`--by-day` shows the days instead of the actors, oldest first: how many events, how many
distinct actors, and the action that dominated the day. The day is the shape a total hides - a
month where every event lands on one afternoon is a bulk import rather than a busy month, and
the two look identical when they are added up. `--by-action` folds by what was done instead,
with how many entity types each action touched, which is the dimension that catches a run of
reversals or a burst of voids that no single record shows. One view at a time; asking for two
is refused. The `days` and `actions` arrays are on the payload either way.

Exit: 0 read.

### `dutyloom audit export`

Write the audit trail as hash-chained JSON Lines with a manifest naming the root
hash and the row count. Options narrow the export: `--entity`, `--since`,
`--until`, `--limit`.

Exit: 0 written; 2 a backwards window or a limit outside the accepted range.

### `dutyloom audit verify`

Re-walk an exported chain and report the first record that does not fit.

Exit: 0 intact; 1 a record was edited, removed, or the manifest disagrees; 2 the
file cannot be read.

### `dutyloom data invariants`

Does this ledger add up? Eight accounting identities are checked in one pass: every
charge equals duty plus tax plus fees, no payment is allocated more than it
received, no allocation exceeds the charge it settles, nothing is allocated to a
voided charge, no reversed payment still holds an allocation, and no refund is
larger than what was collected on its assessment, no bond has open deferrals above
the room it shows as used, and every trader's statement closes where aging and the
credit on the account say it should. A violation names the check and
the row, so the answer is a place to look. `data health` runs the same checks and
folds the verdict into its own report.

Exit: 0 every identity holds; 1 a violation was found.

### `dutyloom data metrics`

Show counters recorded in the current process. Use `--output prometheus` to
read the selected database without migrating it. The scrape lists overall health,
each health check, the applied schema version, open declarations and expiring
bonds before any process counters. See the [runbook](runbook.md#scraping-database-health)
for the gauge definitions.

Exit: 0 answered.

### `dutyloom report certificate-register`

Every preference certificate the lodged book has claimed on, with the programs it was used
for, the headings it covered, the declarations it appears on, the lines, the duty the claims
carried and the customs value behind them, biggest first.

`mixed_programs` marks a certificate used for two different programs, and `gaps` lists the
claims on a program that owes paper and has none - the finding an audit reaches first.

Exit: 0 read; 2 a limit below one, an instant that does not parse, or an unknown trader.

### `dutyloom report programs`

```console
$ dutyloom report programs --since 2026-01-01T00:00:00Z --until 2026-12-31T00:00:00Z
```

Duty per preference program over a window, largest first. The register is the list, so a
program nobody claimed appears too, at zero and undated: that row is the reduced rate that
sat unused while the goods paid full duty. `effective_rate_bp` is derived from the money the
claims carried, not restated from the program, and `last_claimed_at` says when the program
was last used. `--limit` caps how many programs are listed.

Exit: 0 read; 2 a limit below one, or a window that does not parse.

