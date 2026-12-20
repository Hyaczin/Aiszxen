#!/usr/bin/env python3
"""Import a ``mitm_record`` JSON-Lines capture into Aiszxen's ``offensive_traffic`` table.

Run from the Aiszxen project root with the project venv (so ``aiszx`` is importable):

    .venv/bin/python contrib/mitmproxy-record/import_traffic.py /path/to/traffic.jsonl
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make the project root importable when this script is run from its subdirectory (as pentest.py does
# at the root). parents[2] = <repo>/contrib/mitmproxy-record -> contrib -> <repo>.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aiszx.app import AppContext
from aiszx.offensive.store import OffensiveStore
from aiszx.offensive.traffic import import_traffic_records, parse_traffic_lines


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"not found: {path}", file=sys.stderr)
        return 2
    app = AppContext.create()
    store = OffensiveStore(app.db, app.config.data_dir)
    records = parse_traffic_lines(path.read_text(encoding="utf-8"))
    written = import_traffic_records(store, records)
    print(f"imported {written} traffic record(s)")
    app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
