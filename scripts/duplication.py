"""Print the duplication measurement. Informational: it never fails a build."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from dutyloom.quality.duplication import hotspots, measure


def main(argv: list[str]) -> int:
    roots = [Path(item) for item in (argv or ["src", "tests"])]
    report = measure(roots)
    payload = report.to_dict()
    for key, value in payload.items():
        if key == "near_duplicates":
            continue
        print(f"{key:16} {value}")
    for label, count in hotspots(roots):
        print(f"hotspot          {label} {count}")
    rows = payload["near_duplicates"]
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                print(f"near-duplicate   {row['left']} ~ {row['right']} {row['similarity']}")
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
