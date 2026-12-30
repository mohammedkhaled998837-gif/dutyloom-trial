"""Tag a release, or explain why it cannot be tagged.

This is the only path to a tag: it refuses a dirty tree, a version that disagrees
with the package or the changelog, a tag that already exists, and any red gate.

The gates run in phases so a long test run cannot take the release down with it:

    scripts/release.py --check-gates       run the gates, record them on this commit
    scripts/release.py 0.8.0 --tag         tag, if the ledger covers this commit
    scripts/release.py 0.8.0               both, in one go

`--reuse-gates` tags on a ledger that is already there, and refuses it unless it was
written on the same commit, with the same gates, and is recent. A ledger from another
commit never tags this one.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from dutyloom.quality import gate_ledger
from dutyloom.quality.gate_ledger import Ledger, head_of
from dutyloom.quality.release import (
    GATES,
    bundle,
    head_tag,
    preflight,
    run_records,
    tag,
    tag_name,
)


def _record(root: Path, parts: int) -> Ledger:
    """Run every gate on this commit and write the ledger that says so."""
    records = run_records(root, GATES, parts=parts)
    ledger = Ledger(head=head_of(root), gates=tuple(records), written_at=time.time())
    path = gate_ledger.write(root, ledger)
    print(f"gates recorded in {path}")
    return ledger


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tag a release after the gates pass.")
    parser.add_argument("version", nargs="?", help="the version to tag, for example 0.8.0")
    parser.add_argument("--dry-run", action="store_true", help="run every check, write no tag")
    parser.add_argument("--message", default="", help="tag message")
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument("--skip-gates", action="store_true", help="checks only, no test run")
    parser.add_argument("--no-bundle", action="store_true", help="do not write the history bundle")
    parser.add_argument(
        "--bundle-to",
        default=None,
        help="write the history bundle here instead of ~/bundles",
    )
    parser.add_argument("--check-gates", action="store_true", help="run the gates and stop")
    parser.add_argument(
        "--bundle-only",
        action="store_true",
        help="write the history bundle for an existing tag and stop",
    )
    parser.add_argument("--tag", action="store_true", help="tag using the recorded gates")
    parser.add_argument(
        "--reuse-gates",
        action="store_true",
        help="tag on the existing ledger, if it covers this commit",
    )
    parser.add_argument(
        "--gate-parts",
        type=int,
        default=3,
        metavar="N",
        help="how many calls to split the test gate into (default: 3)",
    )
    return parser


def _destination(options: argparse.Namespace) -> Path | None:
    """Where the bundle goes, when the caller does not want the home directory.

    A release on a server writes into ~/bundles; a test, or a machine where the home directory is
    not the operator's, says where instead of writing somewhere nobody asked for.
    """
    return Path(options.bundle_to) if options.bundle_to else None


def _bundle_only(options: argparse.Namespace, root: Path) -> int:
    """Finish an interrupted release: write the bundle for a tag already written."""
    if options.version is None:
        print("a version is required with --bundle-only")
        return 2
    print(f"bundle {bundle(root, options.version, _destination(options))}")
    return 0


def _check_gates(root: Path, parts: int) -> int:
    ledger = _record(root, parts)
    failed = [record.name for record in ledger.failed()]
    if failed:
        print("gates that failed: " + ", ".join(failed))
        return 1
    print("every gate passed on " + ledger.head[:12])
    return 0


def _ledger_for(options: argparse.Namespace, root: Path) -> Ledger | None:
    """The ledger this release will stand on: freshly run, reused, or none at all."""
    if options.reuse_gates or options.tag:
        return gate_ledger.read(root)
    if options.skip_gates:
        return None
    return _record(root, options.gate_parts)


def _tag_release(options: argparse.Namespace, root: Path) -> int:
    if options.dry_run:
        print(f"would tag {options.version}: every check passed")
        return 0
    tag(root, options.version, options.message or f"{options.version}")
    print(f"tagged {options.version}")
    # The tag has to sit on HEAD, not one commit behind it: a tool that measures a
    # release asks the commit it was handed what release it is.
    landed = head_tag(root)
    if landed != tag_name(options.version):
        print(f"refused [tag_not_on_head]: HEAD is at {landed or 'no tag'}")
        return 1
    print(f"tag on HEAD: {landed}")
    if not options.no_bundle:
        print(f"bundle {bundle(root, options.version, _destination(options))}")
    return 0


def main(argv: list[str]) -> int:
    options = _build_parser().parse_args(argv)
    root = Path(options.root).resolve()

    if options.bundle_only:
        return _bundle_only(options, root)
    if options.check_gates:
        return _check_gates(root, options.gate_parts)
    if options.version is None:
        print("a version is required unless --check-gates is used")
        return 2

    stopped = _refusals(options, root)
    return stopped if stopped is not None else _tag_release(options, root)


def _refusals(options: argparse.Namespace, root: Path) -> int | None:
    """Everything that stops this release, printed; None when nothing does."""
    refusals = preflight(root, options.version)
    if refusals:
        for refusal in refusals:
            print(f"refused [{refusal.rule}]: {refusal.detail}")
        return 1
    ledger = _ledger_for(options, root)
    if ledger is None:
        if options.skip_gates:
            return None
        print("refused [gate_ledger]: no gate ledger to tag on")
        return 1
    problems = gate_ledger.problems(ledger, root, tuple(gate.name for gate in GATES))
    for problem in problems:
        print(f"refused [gate_ledger]: {problem}")
    return 1 if problems else None


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
