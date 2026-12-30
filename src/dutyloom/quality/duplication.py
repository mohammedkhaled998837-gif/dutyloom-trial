"""A duplication measurement small enough to be read and trusted.

Duplication is a smell, not a build failure: a repo can be honest and still repeat
a shape in twenty places, and a red build that never goes green teaches people to
ignore the build. This measures the number, prints every figure it counted, and
leaves the judgement to a person.

Two measures, both on token windows so formatting and renames do not hide a copy:

* a *block* is a run of ``WINDOW`` consecutive tokens that appears at more than one
  place in the tree;
* a *pair* is two files sharing more than ``PAIR_THRESHOLD`` of their blocks.

Tokens are words and punctuation, with comments, docstrings and blank lines gone,
so a copy with a different comment still counts.
"""

from __future__ import annotations

import hashlib
import io
import re
import tokenize
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

WINDOW = 40
PAIR_THRESHOLD = 0.25
# Caps are shares, not counts: a tree twice the size has twice the windows, and a
# fixed count would turn red for growth rather than for repetition.
BLOCK_SHARE_CAP = 0.05
PAIR_CAP = 0
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+|\S")


@dataclass(frozen=True)
class Block:
    """One window of tokens seen at more than one place."""

    digest: str
    places: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Report:
    """Every number the measurement produced, plus the caps it was judged by."""

    files: int
    tokens: int
    blocks: int
    pairs: int
    filtered: int
    near_duplicates: tuple[tuple[str, str, float], ...]

    @property
    def windows(self) -> int:
        return self.blocks + self.filtered

    @property
    def block_share(self) -> float:
        return self.blocks / self.windows if self.windows else 0.0

    @property
    def over_cap(self) -> bool:
        return self.block_share > BLOCK_SHARE_CAP or self.pairs > PAIR_CAP

    def to_dict(self) -> dict[str, object]:
        return {
            "files": self.files,
            "tokens": self.tokens,
            "filtered": self.filtered,
            "blocks": self.blocks,
            "windows": self.windows,
            "block_share": round(self.block_share, 4),
            "block_share_cap": BLOCK_SHARE_CAP,
            "pairs": self.pairs,
            "pair_cap": PAIR_CAP,
            "near_duplicates": [
                {"left": left, "right": right, "similarity": round(share, 3)}
                for left, right, share in self.near_duplicates
            ],
            "over_cap": self.over_cap,
        }


def tokens_of(path: Path) -> list[str]:
    """The tokens of one Python file, without comments or docstrings.

    A file that will not tokenise is measured on its raw text instead: a broken
    file is somebody else's failure to report, not a reason to skip the tree.
    """
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    try:
        collected: list[str] = []
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in {
                tokenize.COMMENT,
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENCODING,
                tokenize.ENDMARKER,
            }:
                continue
            if token.type == tokenize.STRING and token.string.startswith(('"""', "'''")):
                continue
            collected.append(token.string)
        return collected
    except (tokenize.TokenError, IndentationError):
        return _TOKEN.findall(source)


def logic_tokens(path: Path) -> list[str]:
    """The tokens of one file with its import statements removed.

    Import headers repeat in every module by design: the future import and one
    import per collaborator are how a package is wired, not logic copied twice.
    Counting them measures the wiring, so the blocks below are counted on what is
    left.
    """
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    try:
        collected: list[str] = []
        skipping = False
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type is tokenize.NEWLINE:
                skipping = False
                continue
            if token.type in {
                tokenize.COMMENT,
                tokenize.NL,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENCODING,
                tokenize.ENDMARKER,
            }:
                continue
            if token.type == tokenize.NAME and token.string in {"import", "from"} and not skipping:
                skipping = True
                continue
            if skipping:
                continue
            if token.type == tokenize.STRING and token.string.lstrip().startswith(('"""', "'''")):
                continue
            collected.append(token.string)
        return collected
    except (tokenize.TokenError, IndentationError):
        return _TOKEN.findall(source)


def _python_files(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".py":
            found.append(root)
            continue
        found.extend(sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts))
    return found


def hotspots(roots: list[Path], *, window: int = WINDOW, limit: int = 10) -> list[tuple[str, int]]:
    """The files holding the most repeated windows, worst first.

    A count on its own says nothing about where to look; this names the files, so
    the number is actionable instead of a score.
    """
    files = _python_files(roots)
    places: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for path in files:
        tokens = logic_tokens(path)
        for start in range(0, max(0, len(tokens) - window + 1)):
            digest = hashlib.sha256(" ".join(tokens[start : start + window]).encode()).hexdigest()
            places[digest].append((str(path), start))
    counts: dict[str, int] = defaultdict(int)
    for spots in places.values():
        if len(spots) < 2:
            continue
        for label, _ in spots:
            counts[label] += 1
    return sorted(counts.items(), key=lambda item: item[1], reverse=True)[:limit]


def measure(roots: list[Path], *, window: int = WINDOW) -> Report:
    """Measure duplication under every root."""
    files = _python_files(roots)
    places: dict[str, list[tuple[str, int]]] = defaultdict(list)
    per_file: dict[str, set[str]] = defaultdict(set)
    total_tokens = 0
    for path in files:
        tokens = logic_tokens(path)
        total_tokens += len(tokens)
        label = str(path)
        for start in range(0, max(0, len(tokens) - window + 1)):
            digest = hashlib.sha256(" ".join(tokens[start : start + window]).encode()).hexdigest()
            places[digest].append((label, start))
            per_file[label].add(digest)
    repeated = {digest: spots for digest, spots in places.items() if len(spots) > 1}
    pairs: list[tuple[str, str, float]] = []
    labels = sorted(per_file)
    for index, left in enumerate(labels):
        for right in labels[index + 1 :]:
            shared = per_file[left] & per_file[right]
            if not shared:
                continue
            smaller = min(len(per_file[left]), len(per_file[right])) or 1
            share = len(shared) / smaller
            if share >= PAIR_THRESHOLD:
                pairs.append((left, right, share))
    return Report(
        files=len(files),
        tokens=total_tokens,
        blocks=len(repeated),
        pairs=len(pairs),
        filtered=len(places) - len(repeated),
        near_duplicates=tuple(sorted(pairs, key=lambda item: item[2], reverse=True)),
    )
