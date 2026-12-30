"""Identifier allocation, bound to the injected clock.

Repositories never call :class:`~dutyloom.ids.IdFactory` directly: they ask the
allocator, which stamps every identifier with the instant the clock reports so
ordering inside one transaction is stable and tests are deterministic.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field

from dutyloom.clock import Clock
from dutyloom.ids import IdFactory


@dataclass
class IdAllocator:
    """Hands out identifiers for any entity prefix, stamped from one clock."""

    clock: Clock
    random_bytes: Callable[[int], bytes] = secrets.token_bytes
    _factories: dict[str, IdFactory] = field(default_factory=dict)

    def new(self, prefix: str) -> str:
        factory = self._factories.get(prefix)
        if factory is None:
            factory = IdFactory(prefix, random_bytes=self.random_bytes)
            self._factories[prefix] = factory
        return factory.new(self.clock.now())
