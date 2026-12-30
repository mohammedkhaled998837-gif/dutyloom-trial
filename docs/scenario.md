# A working day, run end to end

The suite has hundreds of small tests, and each of them answers a question about one command. None of
them answers the question a desk actually asks at six in the evening: *do the books close?*

`tests/scenario/` is that question. It seeds a real day - two traders, two headings, a bond, a licence,
a quota, three shipments, two declarations with real quantities and real prices - walks the day in the
order a broker walks it, and then asks every surface to agree about the same fact.

## What the day covers

The walkthrough in `test_a_working_day.py` runs the paths a desk runs, in order:

1. **Standing data.** Exchange rate for the day, traders with tax identifiers, the tariff schedule, a
   surety bond, a licence for the restricted heading, and a quota with a limit and a window.
2. **Lodgement.** A declaration for ten pallets of laptops at 42,500 EUR, and a second for 18,000 litres
   of sweetened water that needs both the licence and the quota.
3. **Assessment and collection.** The charge is computed, a payment is recorded against it, and the
   declaration reaches `paid` because the money settled it - not because a flag was set.
4. **Amendment.** A quantity is corrected, the declaration goes back through lodge and assess, and the
   trader's balance moves by the difference.
5. **Refusal.** A water line with no licence is refused at lodgement, and the refusal leaves a draft:
   no charge, no ageing row, nothing in the close.

## What "the books close" means

`checks.py` holds the closing checks, and each one compares two surfaces a person would use rather
than two functions in the same module:

- the ageing report, the forecast, the trader's duty list and the trader's balance state the same debt;
- the month's cash report, the receipts behind it and the month close count the same money;
- no declaration is sitting in a state that owes money without an assessment behind it;
- the money a payment holds is the credit on the balance, so nothing is recorded and unaccounted;
- the day book, which is the six o'clock figure, agrees with the month close about the day they
  both cover, its heading breakdown adds back up to the duty it assessed, and the week it belongs to
  ends on it;
- the CSV the desk exports names the declarations the list counts, and the day file it keeps is the
  day book it read, down to the total row, and the week file is the week report day for day;
- the close asked twice, with other reports read in between, answers the same number.

## The day's edges

`test_the_day_edges.py` pins the two minutes that used to be wrong. The desk works in `Africa/Cairo`,
two hours ahead of UTC, and the month window used to be cut in UTC: a payment taken at 00:10 on the
first of the month was counted in the month before. The window now takes the desk's calendar, states it
in its own payload, and the two cases hold either side of midnight.

## The quota, and the rule that was in two places

The scenario's water line is a specific-duty heading under a free quota, and the first run of the day
showed the quota untouched: the rule that decides whether a quota is worth using compared ad valorem
basis points, which a specific-duty heading does not have, so every in-quota rate looked equal to it.
The rule now lives in `duty.quota_lowers_the_charge`, the assessment and the lodgement preview both ask
it, and the scenario checks that the quota the preview named is the quota the charge consumed - and
that the day book names the same quota when it reports the day's burn.
