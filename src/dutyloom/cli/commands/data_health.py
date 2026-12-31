"""``dutyloom data health``, ``integrity``, ``invariants`` and ``metrics``: is this database sound.

Split out of :mod:`dutyloom.cli.commands.data` when that module passed the size a reviewer can
hold. These four answer one question - can the file be trusted today - and they are read together
because that is how a broken installation is diagnosed.
"""

from __future__ import annotations

import json

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain import health
from dutyloom.errors import ExitCode
from dutyloom.ledger import invariants
from dutyloom.metrics import METRICS, health_exposition
from dutyloom.store.db import Store


def register_data_health(group: click.Group) -> None:
    """Add the health, integrity, invariants and metrics commands to the data group."""

    @group.command("health")
    @click.pass_context
    def data_health(ctx: click.Context) -> int:
        """Report whether the database can be trusted today."""
        app = app_of(ctx)
        store = app.prepare()
        try:
            report = health.check(store)
        finally:
            store.close()
        payload = report.to_dict()
        payload["metrics"] = METRICS.snapshot()
        emit_payload(ctx, payload, title="health")
        return int(ExitCode.OK if report.healthy else ExitCode.PARTIAL)

    @group.command("integrity")
    @click.pass_context
    def data_integrity(ctx: click.Context) -> int:
        """Run SQLite's integrity check on the live database."""
        app = app_of(ctx)
        store = app.prepare()
        try:
            problems = store.integrity_check()
        finally:
            store.close()
        payload = {"rows": [{"problem": problem} for problem in problems], "problems": len(problems)}
        emit_payload(ctx, payload, title="integrity")
        return int(ExitCode.OK if not problems else ExitCode.PARTIAL)

    @group.command("invariants")
    @click.pass_context
    def data_invariants(ctx: click.Context) -> int:
        """Check the accounting identities: does this ledger add up?"""
        app = app_of(ctx)
        store = app.prepare()
        try:
            session = store.session("invariants")
            report = invariants.check(session)
        finally:
            store.close()
        emit_payload(ctx, report.to_dict(), title="accounting identities")
        return int(ExitCode.OK if report.holds else ExitCode.PARTIAL)

    @group.command("metrics")
    @click.option(
        "--output",
        "render_as",
        type=click.Choice(["json", "prometheus"]),
        default="json",
        show_default=True,
        help="json for a report, prometheus for a scraper.",
    )
    @click.pass_context
    def data_metrics(ctx: click.Context, render_as: str) -> int:
        """Show process counters or scrape database health and counters for Prometheus."""
        if render_as == "prometheus":
            app = app_of(ctx)
            with Store(
                app.settings.db_path, clock=app.clock, timezone=app.settings.tz(), read_only=True
            ) as store:
                text = health_exposition(health.check(store)) + METRICS.exposition()
            if app.settings.output_format == "json":
                click.echo(json.dumps({"exposition": text}))
            else:
                click.echo(text, nl=False)
            return int(ExitCode.OK)
        return emit_payload(
            ctx,
            {"rows": METRICS.snapshot(), "counters": len(METRICS.snapshot())},
            title="metrics",
        )


__all__ = ["register_data_health"]
