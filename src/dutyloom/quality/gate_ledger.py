"""A record of the gates that ran, bound to the commit they ran on.

Two problems meet here. A test run that takes longer than a tool's patience gets cut
off halfway, and a release that then tags whatever is checked out can tag a tree no
gate ever saw. The ledger answers both: each gate writes its verdict down against the
commit it ran on, and the tag phase refuses unless every gate is present, passed, and
was measured on the commit being tagged.

The ledger lives inside `.git`, so it is machine state, never a committed artefact.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

LEDGER_NAME = "dutyloom-gates.json"

#: How long a ledger stays usable. A green run from an hour ago describes a machine
#: that has since installed packages, moved files, or changed its interpreter.
MAX_AGE_SECONDS = 30 * 60


@dataclass(frozen=True)
class GateRecord:
    """One gate's verdict, in the words a person can act on."""

    name: str
    passed: bool
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass(frozen=True)
class Ledger:
    """What ran, on which commit, and when."""

    head: str
    gates: tuple[GateRecord, ...]
    written_at: float

    def names(self) -> tuple[str, ...]:
        return tuple(record.name for record in self.gates)

    def failed(self) -> tuple[GateRecord, ...]:
        return tuple(record for record in self.gates if not record.passed)

    def digest(self) -> str:
        """A hash over the commit, the gate list and the verdicts, in a fixed order."""
        body = json.dumps(
            {
                "head": self.head,
                "gates": [[record.name, record.passed, record.detail] for record in self.gates],
            },
            sort_keys=True,
        )
        return hashlib.sha256(body.encode()).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "head": self.head,
            "gates": [record.to_dict() for record in self.gates],
            "written_at": self.written_at,
            "digest": self.digest(),
        }


def _git_dir(root: Path) -> Path:
    result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
        (shutil.which("git") or "git", "rev-parse", "--git-dir"),
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return root / ".git"
    path = Path(result.stdout.strip())
    return path if path.is_absolute() else root / path


def path_for(root: Path) -> Path:
    return _git_dir(root) / LEDGER_NAME


def write(root: Path, ledger: Ledger) -> Path:
    path = path_for(root)
    path.write_text(json.dumps(ledger.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def read(root: Path) -> Ledger | None:
    path = path_for(root)
    if not path.exists():
        return None
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
        gates = tuple(
            GateRecord(
                name=str(item["name"]),
                passed=bool(item["passed"]),
                detail=str(item.get("detail", "")),
            )
            for item in body["gates"]
        )
        ledger = Ledger(head=str(body["head"]), gates=gates, written_at=float(body["written_at"]))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None
    # A ledger that does not hash to what it says has been edited, and an edited
    # record of a green run is not a record of anything.
    if body.get("digest") != ledger.digest():
        return None
    return ledger


def head_of(root: Path) -> str:
    result = subprocess.run(  # noqa: S603 - fixed arguments, never user text
        (shutil.which("git") or "git", "rev-parse", "HEAD"),
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip()


def problems(ledger: Ledger | None, root: Path, gate_names: tuple[str, ...]) -> list[str]:
    """Every reason this ledger cannot stand behind a tag, in plain words."""
    if ledger is None:
        return ["no gate ledger: run the gates before tagging"]
    found: list[str] = []
    head = head_of(root)
    if ledger.head != head:
        found.append(f"the gates ran on {ledger.head[:12]}, but HEAD is {head[:12]}")
    missing = [name for name in gate_names if name not in ledger.names()]
    if missing:
        found.append("gates that never ran: " + ", ".join(missing))
    failed = [record.name for record in ledger.failed()]
    if failed:
        found.append("gates that failed: " + ", ".join(failed))
    age = time.time() - ledger.written_at
    if age > MAX_AGE_SECONDS:
        found.append(f"the ledger is {int(age // 60)} minutes old; the limit is {MAX_AGE_SECONDS // 60}")
    if age < -60:
        found.append("the ledger is dated in the future")
    return found


__all__ = [
    "LEDGER_NAME",
    "MAX_AGE_SECONDS",
    "GateRecord",
    "Ledger",
    "head_of",
    "path_for",
    "problems",
    "read",
    "write",
]
