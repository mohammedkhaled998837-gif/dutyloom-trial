"""Wiring: settings, the store, and a session per command.

Every command goes through :class:`AppContext`. Reads use ``read()``, writes use
``write()`` which opens the one transaction the command is allowed, and both hand
back the same :class:`~dutyloom.domain.context.Repos` bundle.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import click

from dutyloom.clock import Clock, FixedClock, SystemClock
from dutyloom.config import Settings
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError
from dutyloom.store.db import Store
from dutyloom.store.migrations import apply_migrations, latest_version


@dataclass
class AppContext:
    """Everything a command needs to reach the data."""

    settings: Settings
    clock: Clock
    # True while the running command is planning a write instead of making it.
    planning: bool = False

    def store(self) -> Store:
        store = Store(self.settings.db_path, clock=self.clock, timezone=self.settings.tz())
        store.connect()
        return store

    def prepare(self) -> Store:
        """Open the database and bring the schema up to date."""
        store = self.store()
        # A schema change is the tool's own doing, not a person's, so it is recorded under
        # "system" when the run has no actor yet: refusing here would stop a plain read.
        try:
            apply_migrations(store, actor=self.settings.actor or "system")
        except BaseException:
            store.close()
            raise
        return store

    def require_actor(self) -> str:
        """The audit name this run needs, refused the way a bad option is refused.

        Every session carries the name into the audit trail, reads included, so a run without one
        is a usage mistake and exits the way a missing option does rather than as a crash.
        """
        try:
            return self.settings.require_actor()
        except DutyloomError as exc:
            raise click.UsageError(f"{exc.code.value}: {exc.message}") from exc

    @contextmanager
    def read(self) -> Iterator[Repos]:
        self.require_actor()
        store = self.prepare()
        try:
            yield Repos.of(store.read(self.settings.actor))
        finally:
            store.close()

    @contextmanager
    def write(self) -> Iterator[Repos]:
        self.require_actor()
        store = self.prepare()
        try:
            with store.transaction(self.settings.actor) as session:
                yield Repos.of(session)
        finally:
            store.close()

    def schema_version(self) -> int:
        return latest_version()


def build_context(settings: Settings, *, clock: Clock | None = None) -> AppContext:
    if clock is not None:
        return AppContext(settings=settings, clock=clock)
    if settings.pinned_now is not None:
        return AppContext(settings=settings, clock=FixedClock(settings.pinned_now))
    return AppContext(settings=settings, clock=SystemClock())
