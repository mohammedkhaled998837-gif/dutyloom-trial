"""The one rule every path that writes a file goes through.

An export, a backup and an audit dump all write a file the user named. Writing over a file that
is already there loses whatever it held, and no later command can bring it back - the worst kind
of mistake this tool can make, because nothing about it looks wrong until somebody opens the old
file. So a write refuses an existing path unless the caller asked for it to be replaced.
"""

from __future__ import annotations

from pathlib import Path

from dutyloom.errors import DutyloomError, ErrorCode

__all__ = ["require_writable"]


def require_writable(path: Path, *, force: bool = False) -> None:
    """Refuse to write over a file that is already there, unless ``force`` says to.

    The refusal names the file and the flag, because the person reading it needs both: which file
    is in the way, and how to replace it if that is what they meant.
    """
    if force or not path.exists():
        return
    raise DutyloomError(
        ErrorCode.FILE_WRITE_FAILED,
        "that file already exists; pass --force to replace it",
        details={"path": str(path), "force_flag": "--force"},
    )
