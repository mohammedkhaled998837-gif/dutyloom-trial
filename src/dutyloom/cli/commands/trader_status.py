"""Trader status: hold a trader and lift the hold.

Split from registration because these two commands move a trader between states rather than
describe one, and both offer a plan: holding a trader stops every new declaration at the door, so
the desk wants to see the report before the freeze lands.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.domain.validation import require_code
from dutyloom.spec.enums import TraderStatus
from dutyloom.spec.traders import Trader


def register_trader_status(group: click.Group) -> None:
    """Add the hold and release commands to the traders group."""

    @group.command("hold")
    @click.argument("code")
    @click.option("--reason", default=None, help="Why the trader is being held.")
    @click.option("--dry-run", is_flag=True, help="Hold the trader and undo it, so the report is real.")
    @click.pass_context
    def trader_hold(ctx: click.Context, code: str, reason: str | None, dry_run: bool) -> int:
        """Freeze a trader: no new declarations may be lodged."""
        app = app_of(ctx)
        with app.write() as repos:
            trader = require_trader(repos, require_code(code))

            def hold() -> Trader:
                held = repos.traders.set_status(trader.id, TraderStatus.BLOCKED)
                if reason:
                    repos.session.record("trader", trader.id, "update", {"hold_reason": reason})
                return held

            held = plan_or_apply(repos, dry_run, hold)
        detail = held.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(ctx, {"rows": [detail], "trader": held.code}, title="trader")

    @group.command("release")
    @click.argument("code")
    @click.option("--dry-run", is_flag=True, help="Lift the hold and undo it, so the report is real.")
    @click.pass_context
    def trader_release(ctx: click.Context, code: str, dry_run: bool) -> int:
        """Lift a hold so the trader can trade again."""
        app = app_of(ctx)
        with app.write() as repos:
            trader = require_trader(repos, require_code(code))
            released = plan_or_apply(
                repos, dry_run, lambda: repos.traders.set_status(trader.id, TraderStatus.ACTIVE)
            )
        detail = released.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(ctx, {"rows": [detail], "trader": released.code}, title="trader")


__all__ = ["register_trader_status"]
