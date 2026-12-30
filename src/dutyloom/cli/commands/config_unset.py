"""``dutyloom config unset``: clearing an override back to the default.

Its own module because the config module is at the size a reviewer can hold: this is one
command with its own rules rather than another line on that page.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.config_admin import ConfigAdmin


def register_config_unset(group: click.Group) -> None:
    """Add the unset command to the config group."""

    @group.command("unset")
    @click.argument("key", required=False)
    @click.option("--all", "clear_all", is_flag=True, help="Clear every override on the book.")
    @click.option("--dry-run", is_flag=True, help="Clear the setting and undo it, so the report is real.")
    @click.pass_context
    def config_unset(ctx: click.Context, key: str | None, clear_all: bool, dry_run: bool) -> int:
        """Remove one setting, or every setting, back to the program's default."""
        if (key is None) == (not clear_all):
            raise click.BadParameter("name one key or pass --all, not both", param_hint="KEY")
        app = app_of(ctx)
        with app.write() as repos:
            admin = ConfigAdmin(repos)
            result = plan_or_apply(
                repos, dry_run, lambda: admin.unset_all() if clear_all else admin.unset(key or "")
            )
        payload = result.to_dict()
        return emit_payload(ctx, payload, title="settings cleared")


__all__ = ["register_config_unset"]
