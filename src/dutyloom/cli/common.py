"""Helpers shared by every command module."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import click

from dutyloom.cli.context import AppContext
from dutyloom.cli.render import emit
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode, ExitCode
from dutyloom.metrics import METRICS
from dutyloom.spec.assessments import Assessment
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.traders import Trader

_T = TypeVar("_T")


WINDOW_END_HELP = "Stop before this ISO-8601 instant, or include the entire desk day for YYYY-MM-DD."


def _mark_planning() -> None:
    """Tell the application context that this command is planning, so its answer can say so."""
    context = click.get_current_context(silent=True)
    app = None if context is None else context.find_object(AppContext)
    if app is not None:
        app.planning = True


def _marked(ctx: click.Context, payload: dict[str, Any]) -> dict[str, Any]:
    """A payload from a planning command carries the flag, in one place for every door."""
    if not app_of(ctx).planning:
        return payload
    return {**payload, "dry_run": True}


def app_of(ctx: click.Context) -> AppContext:
    """The wired application context created by the root command."""
    context = ctx.find_object(AppContext)
    if context is None:
        raise click.ClickException("no application context; this is a wiring bug")
    return context


def fmt_of(ctx: click.Context) -> str:
    return app_of(ctx).settings.output_format


def plan_or_apply(repos: object, dry_run: bool, action: Callable[[], _T]) -> _T:
    """Run a command's own call, inside a savepoint when the caller asked to see it first.

    A dry run that reimplements the write is a second rule: it refuses what the write accepts and
    promises what the write refuses. So the plan is the write itself, rolled back - the caller
    passes the same closure either way.
    """
    session = repos.session  # type: ignore[attr-defined]
    if not dry_run:
        return action()
    _mark_planning()
    with session.savepoint():
        return action()


def emit_payload(
    ctx: click.Context,
    payload: dict[str, Any],
    *,
    title: str | None = None,
    rows_key: str = "rows",
) -> int:
    """Print a payload and return the exit status for a complete answer."""
    METRICS.record("command.completed", command=ctx.command_path)
    emit(_marked(ctx, payload), fmt=fmt_of(ctx), title=title, rows_key=rows_key)
    return int(ExitCode.OK)


def emit_partial(
    ctx: click.Context,
    payload: dict[str, Any],
    *,
    title: str | None = None,
) -> int:
    """Print a payload that answered only part of the question (exit status 1)."""
    METRICS.record("command.partial", command=ctx.command_path)
    emit(_marked(ctx, payload), fmt=fmt_of(ctx), title=title)
    return int(ExitCode.PARTIAL)


def require_limit(limit: int) -> int:
    """Refuse a listing limit below one.

    Twenty commands take a ``--limit`` and each wrote the same refusal, so the same bad number was
    answered in three slightly different ways. One helper, one answer.
    """
    if limit < 1:
        raise click.BadParameter("limit must be at least 1", param_hint="limit")
    return limit


def pages(limit: int, offset: int) -> tuple[int, int]:
    if limit < 1:
        raise click.BadParameter("limit must be at least 1")
    if offset < 0:
        raise click.BadParameter("offset cannot be negative")
    return limit, offset


def page_limit(ctx: click.Context, limit: int | None) -> int:
    """The listing limit: what the caller asked for, else the configured default.

    The global ``--page-size`` option existed on the root command and nothing read
    it, so a caller who set it saw no change. Every listing now resolves its limit
    through here.
    """
    if limit is not None:
        return limit
    app = app_of(ctx)
    return app.settings.page_size


def require_trader(repos: Repos, code: str) -> Trader:
    """Look a trader up by code, refusing an unknown one with a typed error."""
    return repos.traders.require_by_code(code)


def require_declaration(repos: Repos, number: str) -> Declaration:
    """Look a declaration up by number, refusing an unknown one."""
    return repos.declarations.require_by_number(number)


def current_assessment(repos: Repos, declaration: Declaration) -> Assessment:
    """The assessment a lifecycle command acts on, or a refusal naming the declaration.

    Four commands need exactly this and each wrote its own version of the same three
    lines; one helper keeps the refusal identical everywhere.
    """
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is None:
        raise DutyloomError(
            ErrorCode.ASSESSMENT_STALE,
            "this declaration has no current assessment",
            details={"declaration": declaration.number},
        )
    return assessment
