"""Clearing a setting back to the default the program carries.

Every ``config set-*`` writes an override, and until now nothing could take one back. An override
that was wrong - a rate typed into the wrong key, a trial figure that should not survive the
trial - had to be corrected by writing the default by hand, which stops being the default the
moment the program's own figure changes.

So clearing deletes the row and says what the value was and what is in force now. An unknown key
is refused rather than reported as cleared, because "cleared" on a key that never existed reads
like success and hides the typo. Clearing a key that holds nothing is an answer, not a failure:
the override is not there, which is what the caller wanted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.store.settings_repo import SettingsRepo

__all__ = ["ClearResult", "ConfigAdmin"]


@dataclass
class ClearResult:
    """What was cleared, what it held, and what is in force now."""

    cleared: dict[str, str] = field(default_factory=dict)
    absent: list[str] = field(default_factory=list)
    in_force: dict[str, str | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cleared": self.cleared,
            "absent": self.absent,
            "in_force": self.in_force,
            "count": len(self.cleared),
        }


class ConfigAdmin:
    """Clears settings overrides."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def unset(self, key: str) -> ClearResult:
        """Remove one override, or say it was not there."""
        self._require_known(key)
        previous = self.repos.settings.delete_raw(key)
        result = ClearResult()
        if previous is None:
            result.absent.append(key)
        else:
            result.cleared[key] = previous
        result.in_force[key] = self.repos.settings.get_raw(key)
        return result

    def unset_all(self) -> ClearResult:
        """Remove every override on the book."""
        result = ClearResult()
        for key in self.repos.settings.keys_in_force():
            previous = self.repos.settings.delete_raw(key)
            if previous is not None:
                result.cleared[key] = previous
                result.in_force[key] = None
        return result

    def _require_known(self, key: str) -> None:
        if key not in SettingsRepo.KNOWN_KEYS:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no setting with that key; nothing was cleared",
                details={"key": key, "known": list(SettingsRepo.KNOWN_KEYS)},
            )
