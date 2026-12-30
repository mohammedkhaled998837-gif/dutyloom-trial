"""Entry point for ``python -m dutyloom``."""

from dutyloom.cli.app import main

if __name__ == "__main__":
    # The return value is the exit status. Dropping it made every failing command
    # look successful to a shell, a script, or a CI step running `python -m dutyloom`.
    raise SystemExit(main())
