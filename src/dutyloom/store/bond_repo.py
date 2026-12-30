"""Bonds: deferred-duty facilities and the movements they back.

Kept apart from the payment ledger because the two answer different questions: a
payment is money that arrived, a bond is room that a charge is using until it is
settled. The methods here are mixed into :class:`dutyloom.store.billing_repo.
BillingRepo`, so callers still reach them as ``repos.billing``.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.spec.billing import Bond
from dutyloom.spec.common import text_of
from dutyloom.spec.enums import BondState
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

_BOND_COLUMNS = (
    "id, trader_id, reference, kind, limit_cents, used_cents, valid_until, state, created_at, "
    "updated_at, renews_id, renewed_by_id"
)


class BondBook:
    """The bond side of the billing repository.

    It shares the session the payment side opened, so a draw and a payment in one
    transaction stay one transaction.
    """

    session: Session

    # -- bonds ------------------------------------------------------------
    def require_transfer(self, amount: Money) -> None:
        """Refuse a bonded movement of nothing.

        Moving room between two bonds is a movement of duty, so it carries an amount; the service
        that plans the move and the store that makes it each wrote this out.
        """
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "a transfer must be positive")

    def require_limit(self, limit: Money, used: Money) -> None:
        """The limit rule, checked wherever a limit is written.

        A facility's limit is money, so it is positive, and it can never be lowered under the
        duty already deferred against it - that would leave the bond holding more than it is
        worth and every report that reads its headroom would go negative. Setting a limit,
        renewing a bond and carrying a renewal's draws all wrote this rule out separately.
        """
        if limit.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "a bond limit must be positive")
        if limit.cents < used.cents:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "the new limit is below what is already deferred against this bond",
                details={"used": used.format(), "requested": limit.format()},
            )

    def set_limit(self, bond_id: str, limit: Money) -> Bond:
        """Set a bond's limit, refusing one that does not cover what is already deferred."""
        self.require_limit(limit, self.get_bond(bond_id).used)
        self.session.execute(
            "UPDATE bonds SET limit_cents = ?, updated_at = ? WHERE id = ?",
            (limit.cents, format_instant(self.session.clock.now()), bond_id),
        )
        return self.get_bond(bond_id)

    def set_valid_until(self, bond_id: str, valid_until: datetime) -> Bond:
        """Move a bond's expiry; the caller has already decided the date is acceptable."""
        self.session.execute(
            "UPDATE bonds SET valid_until = ?, updated_at = ? WHERE id = ?",
            (format_instant(valid_until), format_instant(self.session.clock.now()), bond_id),
        )
        return self.get_bond(bond_id)

    def create_bond(
        self,
        trader_id: str,
        reference: str,
        kind: str,
        limit: Money,
        valid_until: datetime,
    ) -> Bond:
        bond_id = self.session.ids.new(EntityPrefix.BOND)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO bonds (id, trader_id, reference, kind, limit_cents, used_cents,
                               valid_until, state, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                bond_id,
                trader_id,
                reference,
                kind,
                limit.cents,
                format_instant(valid_until),
                BondState.ACTIVE.value,
                now,
                now,
            ),
        )
        self.session.record("bond", bond_id, "create", {"trader_id": trader_id, "limit_cents": limit.cents})
        return self.get_bond(bond_id)

    def carry_renewal(self, old_id: str, new_id: str) -> Bond:
        """Move a bond's open draws onto its successor and close the old bond.

        A renewal is not a second facility. The duty already deferred keeps the same
        money behind it and the same draws, so the draws move rather than being copied,
        and the old bond ends holding nothing. Copying instead would count the same
        charge twice in everything that asks what the bonds are carrying, and a settle
        against the old reference would hand back room that the new bond is holding.
        """
        old = self.get_bond(old_id)
        successor = self.get_bond(new_id)
        self.require_limit(successor.limit, old.used)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE bond_deferrals SET bond_id = ? WHERE bond_id = ? AND released_at IS NULL",
            (new_id, old_id),
        )
        state = (
            BondState.EXHAUSTED.value if old.used.cents == successor.limit.cents else BondState.ACTIVE.value
        )
        self.session.execute(
            """
            UPDATE bonds SET used_cents = ?, state = ?, renews_id = ?, updated_at = ?
             WHERE id = ?
            """,
            (old.used.cents, state, old_id, now, new_id),
        )
        self.session.execute(
            """
            UPDATE bonds SET used_cents = 0, state = ?, renewed_by_id = ?, updated_at = ?
             WHERE id = ?
            """,
            (BondState.CLOSED.value, new_id, now, old_id),
        )
        self.session.record(
            "bond",
            new_id,
            "update",
            {"carried_cents": old.used.cents, "renews": old.reference},
        )
        return self.get_bond(new_id)

    def require_by_reference(self, reference: str) -> Bond:
        """The bond a caller named by reference, or the refusal every door gives.

        Two command modules each wrote this lookup and its refusal out, and one of them trimmed
        the reference before looking it up while the other did not.
        """
        bond = self.get_bond_by_reference(reference.strip())
        if bond is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no bond with that reference",
                details={"reference": reference},
            )
        return bond

    def get_bond(self, bond_id: str) -> Bond:
        row = self.session.query_one(f"SELECT {_BOND_COLUMNS} FROM bonds WHERE id = ?", (bond_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "bond not found", details={"id": bond_id})
        return Bond.from_row(row)

    def get_bond_by_reference(self, reference: str) -> Bond | None:
        """Look a bond up by its reference, which is unique."""
        row = self.session.query_one(
            f"SELECT {_BOND_COLUMNS} FROM bonds WHERE reference = ?", (reference.strip(),)
        )
        return Bond.from_row(row) if row is not None else None

    def bonds(self, trader_id: str | None = None, *, limit: int | None = 50) -> list[Bond]:
        """Bonds, soonest expiry first. ``limit=None`` reads every bond on the book.

        Headroom is the sum of what the bonds still guarantee, so the reports that add it up
        ask for all of them: a page would report a trader as under-guaranteed.
        """
        tail, tail_params = limit_tail(limit)
        if trader_id:
            rows = self.session.query(
                f"SELECT {_BOND_COLUMNS} FROM bonds WHERE trader_id = ? ORDER BY valid_until {tail}",
                (trader_id, *tail_params),
            )
        else:
            rows = self.session.query(
                f"SELECT {_BOND_COLUMNS} FROM bonds ORDER BY valid_until {tail}",
                tuple(tail_params),
            )
        return [Bond.from_row(row) for row in rows]

    def record_deferral(self, bond_id: str, declaration_id: str, amount: Money) -> str:
        """Remember that a declaration is using room on a bond.

        The room is only traceable if the draw is written down with the declaration
        it belongs to; without that, a voided declaration keeps its draw for ever.
        """
        deferral_id = self.session.ids.new(EntityPrefix.BOND)
        self.session.execute(
            """
            INSERT INTO bond_deferrals (id, bond_id, declaration_id, amount_cents, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                deferral_id,
                bond_id,
                declaration_id,
                amount.cents,
                format_instant(self.session.clock.now()),
            ),
        )
        self.session.record(
            "bond",
            bond_id,
            "update",
            {"deferred_cents": amount.cents, "declaration_id": declaration_id},
        )
        return deferral_id

    def transfer_deferral(
        self, from_bond_id: str, to_bond_id: str, declaration_id: str, amount: Money
    ) -> int:
        """Move open draws for one declaration from one bond to another.

        The room and the draw are two halves of one fact, so both move: the draws leave the old
        bond, splitting the oldest one when the amount is smaller than it, and the used quantity
        follows them. Anything else would leave one bond holding room it no longer carries and
        the other holding a charge with nothing behind it.
        """
        source = self.get_bond(from_bond_id)
        target = self.get_bond(to_bond_id)
        self.require_transfer(amount)
        if target.used.cents + amount.cents > target.limit.cents:
            raise DutyloomError(
                ErrorCode.BOND_LIMIT_EXCEEDED,
                "the bond receiving the transfer does not have that much room",
                details={
                    "bond": target.reference,
                    "available_cents": target.available().cents,
                    "requested_cents": amount.cents,
                },
            )
        rows = self.session.query(
            "SELECT id, amount_cents FROM bond_deferrals "
            "WHERE bond_id = ? AND declaration_id = ? AND released_at IS NULL "
            "ORDER BY created_at",
            (from_bond_id, declaration_id),
        )
        open_cents = sum(int(row["amount_cents"]) for row in rows)
        if open_cents < amount.cents:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "the declaration does not hold that much room on the bond it is moving from",
                details={"bond": source.reference, "open_cents": open_cents, "requested": amount.cents},
            )
        now = format_instant(self.session.clock.now())
        remaining = amount.cents
        moved = 0
        for row in rows:
            if remaining <= 0:
                break
            draw = int(row["amount_cents"])
            if draw <= remaining:
                self.session.execute(
                    "UPDATE bond_deferrals SET bond_id = ? WHERE id = ?",
                    (to_bond_id, text_of(row, "id")),
                )
                remaining -= draw
                moved += 1
                continue
            self.session.execute(
                "UPDATE bond_deferrals SET amount_cents = ? WHERE id = ?",
                (draw - remaining, text_of(row, "id")),
            )
            self.session.execute(
                """
                INSERT INTO bond_deferrals (id, bond_id, declaration_id, amount_cents, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    self.session.ids.new(EntityPrefix.BOND),
                    to_bond_id,
                    declaration_id,
                    remaining,
                    now,
                ),
            )
            remaining = 0
            moved += 1
        self.session.execute(
            "UPDATE bonds SET used_cents = ?, updated_at = ? WHERE id = ?",
            (max(0, source.used.cents - amount.cents), now, from_bond_id),
        )
        self.session.execute(
            "UPDATE bonds SET used_cents = ?, updated_at = ? WHERE id = ?",
            (target.used.cents + amount.cents, now, to_bond_id),
        )
        self.session.record(
            "bond",
            from_bond_id,
            "update",
            {"transferred_out_cents": amount.cents, "to": target.reference},
        )
        self.session.record(
            "bond",
            to_bond_id,
            "update",
            {"transferred_in_cents": amount.cents, "from": source.reference},
        )
        return moved

    def open_deferrals(self, declaration_id: str) -> Money:
        """Room this declaration is still using on any bond."""
        cents = self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM bond_deferrals "
            "WHERE declaration_id = ? AND released_at IS NULL",
            (declaration_id,),
        )
        return Money(cents)

    def open_deferrals_all(self) -> list[dict[str, object]]:
        """Every draw still held, with the bond and declaration it belongs to."""
        rows = self.session.query(
            """
            SELECT d.id             AS deferral_id,
                   d.bond_id        AS bond_id,
                   d.declaration_id AS declaration_id,
                   d.amount_cents   AS amount_cents,
                   d.created_at     AS created_at,
                   b.reference      AS bond_reference
              FROM bond_deferrals d
              JOIN bonds b ON b.id = d.bond_id
             WHERE d.released_at IS NULL
             ORDER BY d.created_at
            """
        )
        return [dict(row) for row in rows]

    def deferred_under(self, bond_id: str) -> int:
        """Cents one bond is still holding, as one aggregate.

        The list of draws is paged, because a person reads it; the total is not, because a total read
        off a page is a smaller number than the debt. A bond with more draws than a page used to look
        empty and could be closed with money still deferred under it.
        """
        return self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM bond_deferrals "
            "WHERE bond_id = ? AND released_at IS NULL",
            (bond_id,),
        )

    def open_deferrals_for(self, bond_id: str, *, limit: int | None = None) -> list[dict[str, object]]:
        """The draws one bond is still holding, oldest first, with the declaration each covers.

        Whole by default: what a bond still holds is a sum of these, and a page of draws read as
        the bond's exposure is how a bond gets closed with money still deferred under it.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT d.id             AS deferral_id,
                   d.declaration_id AS declaration_id,
                   d.amount_cents   AS amount_cents,
                   d.created_at     AS created_at,
                   dec.number       AS declaration,
                   dec.state        AS declaration_state,
                   t.code           AS trader
              FROM bond_deferrals d
              JOIN declarations dec ON dec.id = d.declaration_id
              LEFT JOIN traders t   ON t.id = dec.trader_id
             WHERE d.bond_id = ? AND d.released_at IS NULL
             ORDER BY d.created_at, d.id
             {tail}
            """,
            (bond_id, *tail_params),
        )
        return [dict(row) for row in rows]

    def release_deferrals(self, declaration_id: str) -> Money:
        """Give back every bond draw this declaration still holds."""
        rows = self.session.query(
            "SELECT id, bond_id, amount_cents FROM bond_deferrals "
            "WHERE declaration_id = ? AND released_at IS NULL",
            (declaration_id,),
        )
        released = Money.zero()
        for row in rows:
            amount = Money(int(row["amount_cents"]))
            self.session.execute(
                "UPDATE bond_deferrals SET released_at = ? WHERE id = ?",
                (format_instant(self.session.clock.now()), text_of(row, "id")),
            )
            self.release_bond(text_of(row, "bond_id"), amount)
            released = Money(released.cents + amount.cents)
        return released

    def draw_on_bond(self, bond_id: str, amount: Money) -> Bond:
        """Increase the used amount, refusing to cross the limit."""
        current = self.get_bond(bond_id)
        new_used = current.used.cents + amount.cents
        if new_used > current.limit.cents:
            raise DutyloomError(
                ErrorCode.BOND_LIMIT_EXCEEDED,
                "the bond does not have that much room left",
                details={
                    "bond_id": bond_id,
                    "available_cents": current.available().cents,
                    "requested_cents": amount.cents,
                },
            )
        state = BondState.EXHAUSTED.value if new_used == current.limit.cents else current.state.value
        touched = self.session.execute(
            """
            UPDATE bonds SET used_cents = ?, state = ?, updated_at = ?
             WHERE id = ? AND used_cents = ?
            """,
            (
                new_used,
                state,
                format_instant(self.session.clock.now()),
                bond_id,
                current.used.cents,
            ),
        )
        if touched != 1:
            raise DutyloomError(
                ErrorCode.BOND_LIMIT_EXCEEDED,
                "bond was drawn concurrently; retry",
                details={"bond_id": bond_id},
            )
        self.session.record("bond", bond_id, "update", {"drawn_cents": amount.cents, "used_cents": new_used})
        return self.get_bond(bond_id)

    def release_deferral_amount(self, bond_id: str, amount: Money) -> int:
        """Release the oldest open draws on a bond, up to the amount settled.

        The room and the record of who was holding it are two halves of the same fact: a settle
        that gave the limit back but left every draw open would leave the ageing report claiming
        money that the bond no longer carries. Draws are released oldest first, and a settle
        larger than the open draws releases what is there.
        """
        remaining = amount.cents
        released = 0
        rows = self.session.query(
            "SELECT id, amount_cents FROM bond_deferrals WHERE bond_id = ? AND released_at IS NULL "
            "ORDER BY created_at",
            (bond_id,),
        )
        now = format_instant(self.session.clock.now())
        for row in rows:
            if remaining <= 0:
                break
            draw = int(row["amount_cents"])
            if draw > remaining:
                break
            self.session.execute(
                "UPDATE bond_deferrals SET released_at = ? WHERE id = ?", (now, text_of(row, "id"))
            )
            remaining -= draw
            released += 1
        return released

    def release_bond(self, bond_id: str, amount: Money) -> Bond:
        """Give back room on a bond when the deferred duty is settled."""
        current = self.get_bond(bond_id)
        new_used = max(0, current.used.cents - amount.cents)
        state = BondState.ACTIVE.value if new_used < current.limit.cents else current.state.value
        self.session.execute(
            "UPDATE bonds SET used_cents = ?, state = ?, updated_at = ? WHERE id = ?",
            (new_used, state, format_instant(self.session.clock.now()), bond_id),
        )
        self.session.record(
            "bond", bond_id, "update", {"released_cents": amount.cents, "used_cents": new_used}
        )
        self.release_deferral_amount(bond_id, amount)
        return self.get_bond(bond_id)

    def close_bond(self, bond_id: str, reason: str) -> Bond:
        """Close a facility the broker is done with, recording why."""
        current = self.get_bond(bond_id)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE bonds SET state = ?, updated_at = ? WHERE id = ?",
            (BondState.CLOSED.value, now, bond_id),
        )
        self.session.record(
            "bond",
            bond_id,
            "close",
            {"from": current.state.value, "reason": reason},
        )
        return self.get_bond(bond_id)

    def expire_bonds(self, now: datetime) -> list[Bond]:
        """Mark every active bond whose validity has passed as expired."""
        rows = self.session.query(
            f"SELECT {_BOND_COLUMNS} FROM bonds WHERE state = ? AND valid_until < ?",
            (BondState.ACTIVE.value, format_instant(now)),
        )
        expired: list[Bond] = []
        for row in rows:
            bond = Bond.from_row(row)
            self.session.execute(
                "UPDATE bonds SET state = ?, updated_at = ? WHERE id = ?",
                (BondState.EXPIRED.value, format_instant(now), bond.id),
            )
            self.session.record("bond", bond.id, "transition", {"from": bond.state.value, "to": "expired"})
            expired.append(self.get_bond(bond.id))
        return expired
