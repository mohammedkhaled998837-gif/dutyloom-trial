# Guard files

The files below are what a person reads when something is wrong or when they are
learning the tool. Each one is guarded by a test that fails if the file loses the
cases it documents or disappears from the tree, and every guard is named here so
the pairing is visible rather than implied.

| File | What it must keep | Guarded by |
| --- | --- | --- |
| `docs/commands.md` | one `###` entry for every command in the parser, and nothing that no longer exists | `tests/test_command_docs.py` |
| `docs/runbook.md` | every operational command it names resolves to a real command | `tests/test_guards.py` |
| `docs/guards.md` | this table, and each file it lists exists | `tests/test_guards.py` |
| `README.md` | the sections that answer install, first run, operation and the crash ledger | `tests/test_guards.py` |
| `CHANGELOG.md` | every command it announces exists and has a test that runs it | `tests/test_every_command_reachable.py` |
| `CONTRIBUTING.md` | the gates it lists are the gates the CI runs | `tests/test_guards.py` |
| `docs/one-rule.md` | the table of rules and where each one lives, and that each file it names exists | `tests/test_guards.py` |
| every write door | a `--dry-run` that runs the real write inside a savepoint | `tests/test_write_door_plan_guard.py` |
| every `report` command | it opens a read session and nothing else | `tests/test_report_read_guard.py` |
| `docs/commands.md` | every `--flag` written under a command exists on that command | `tests/test_doc_flags_exist.py` |
