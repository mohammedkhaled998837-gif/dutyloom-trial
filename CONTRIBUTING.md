# Contributing

Dutyloom is a money ledger, so the bar for a change is higher than "it works on my
machine". Every number in it has to be reconcilable to the penny, and every write
has to be explainable a year later from the audit trail alone.

## Set up

```bash
uv sync --extra dev
export DUTYLOOM_ACTOR=your.name
export DUTYLOOM_DB_PATH=./dutyloom.db
```

`.editorconfig` sets the house style: UTF-8, LF, four spaces in Python, a final
newline, and no trailing whitespace. Editors that read it (VS Code, PyCharm, Vim)
will stop reformatting whole files in a pull request that changes three lines.

## The gates

A change lands only when all of these pass, and CI runs the same list:

The sweeps that walk every command are marked `slow`; CI runs them, and
`uv run pytest -m "not slow"` skips them locally when you are in a hurry. Nothing
that guards correctness is ever excluded from CI.

```bash
uv run ruff format --check .
uv run ruff check .                  # includes the S security rule set
uv run mypy                          # strict, no per-module relaxations
uv run pytest                        # the coverage gate lives here
```

The same four gates are behind one script, which is what a release runs:

```bash
scripts/gate.sh                      # every window, skipping the ones already green
scripts/gate.sh tests 3              # one window of the suite
scripts/gate.sh status               # what is recorded for this commit
```

The suite takes about two minutes on one core, so `scripts/gate.sh` cuts it into windows and keeps
each window's verdict under `.git/dutyloom-gate-windows/<commit>/`. A window that already passed on
this commit is not run again, so the release gate is fast the second time it is asked and a killed
call costs one window rather than the whole suite. Moving HEAD starts a fresh set: a verdict is
never carried across commits.

### Dependencies

Runtime dependencies are the three in `[project] dependencies` - click, rich and
structlog - and they are the only ones a user installs. The development toolchain
(pytest, hypothesis, mypy, ruff, pip-audit) is in the `dev` extra and never ships.

- **Auditing.** `python scripts/audit_runtime.py` builds the runtime requirement set
  from the package metadata and runs `pip-audit -r` on exactly that set, so a dev
  tool's advisory cannot turn the build red. CI runs this step on every push. A
  finding in the runtime set is fixed by upgrading; it is never suppressed. A
  dev-only advisory is recorded by package and id in `SECURITY.md`.
- **Updating.** The maintainer reviews the audit and the lockfile at each release
  (`uv lock --upgrade` for the dev extra, a deliberate version bump for a runtime
  dependency), then re-runs `python scripts/audit_runtime.py`, the test suite and
  `scripts/release.py`. A runtime bump gets its own commit and its own release note,
  because it changes what a user installs; a dev-tool bump does not.

### Cutting a release

`python scripts/release.py <version> --message "..."` is the only path to a tag: it
refuses a dirty tree, a version that disagrees with the package or the changelog, an
existing tag, and any red gate. After tagging it checks that the tag sits on `HEAD`
(`git describe --tags --exact-match HEAD`) and writes
`/tmp/<repo>-v<version>.bundle` with `git bundle create --all`, so a release can be
measured from its history rather than from a working copy.

The gates run in phases, because one long test run is one long silence:

    scripts/release.py --check-gates        # run the gates, record them on this commit
    scripts/release.py 0.8.0 --tag          # tag, if the ledger covers this commit
    scripts/release.py 0.8.0                # both, in one go
    scripts/release.py 0.8.0 --bundle-only  # finish a release cut off after the tag

Each run writes `.git/dutyloom-gates.json`: the commit, every gate, its verdict and a
hash over all of it. The tag phase refuses a ledger written on another commit, one
older than thirty minutes, one missing a gate, one with a failure, and one whose hash
does not match its contents. `--reuse-gates` tags on an existing ledger under exactly
those conditions, so a release can be split across two commands without ever letting
one commit wear another commit's green run. The test gate itself is split across
`--gate-parts` calls (default three) over groups of test files: same tests, same
numbers, several shorter calls that each record their own verdict.

### The clean-environment gate

A suite green only in the developer's own environment answers a weaker question than it
looks like: that environment has every dependency, often at a version nobody declared.
`python scripts/clean_venv_check.py` builds a throwaway virtualenv, installs the package
the way a user does (`pip install -e .[dev]`), and runs the whole suite there with no
inherited `PYTHONPATH`. It needs the network, so it is a **CI-only** gate: it blocks a
push and cannot block a tag. Optional and development dependencies are pinned to a
range (`>=x,<y`), never open-ended, and the code copes with a different version of a
library instead of assuming one API.

Two kinds of gate exist, and each is declared in exactly one place:

- **Local gates** run on the release machine with no network and no docker - the
  five commands above. They are in `scripts/release.py` and in the CI, with the same
  numbers in both, so a tag can never be cut on a tree that would fail a push.
- **CI-only gates** need the network or docker: the dependency audit and the image
  build. They block a push and cannot block a tag, because the release machine has
  neither. That is a property of the environment, not a licence to soften them.

`continue-on-error` is reserved for a gate that is red by a recorded decision - the
duplication measurement is the only one - and the exception is named in
`tests/test_gate_consistency.py`, which compares the two lists and fails if they
drift apart.

## How to change the schema

1. Add the migration step; never edit an existing one. A step that has shipped is
   part of other people's databases.
2. Keep it idempotent where the engine allows it.
3. Add a test that opens a database at the previous version and migrates it.
4. Update `docs/architecture.md` if the shape of a table changed.

## Money, rates and quantities

- Money is integer cents. Never a float, never a rounded `Decimal` in the database.
- Rates are integer basis points.
- Quantities are integer milli-units.
- A computation that needs more precision keeps it in integers until the final
  rounding step, and that step is tested against a hand-computed case.

If you find yourself writing `float(`, stop and look at `dutyloom/money.py`.

## Jurisdiction neutrality

Nothing in the code may hardcode a country's rule. A rate, a threshold, a
preference program, a quota window or a drawback term is data that arrives from a
schedule file or a configuration command. A pull request that adds
`if country == "EG"` will be asked to become a column instead.

## Reports

A new report earns its place by answering a question the existing ones cannot. It
must state its window, keep both directions of money apart rather than netting them,
and never invent a date the ledger does not hold - money with no due date goes in
its own line.

## Errors and logs

Do not print tracebacks to a terminal and call it handling. Raise a
`DutyloomError` with a code the caller can act on; if something truly unexpected
escapes, the crash handler records it in the ledger and the operator can open it
with `dutyloom errors show`. Log lines are structured events with a request id, not
prose, so they can be filtered.

## Commits

Conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`). One idea per
commit; the message says what changed and why, not which files moved. Do not amend
or rebase a commit that has been pushed - a newer commit that fixes an older one is
honest about what happened.
