#!/usr/bin/env python3
"""Make kept Debug Log dictionaries compact: each event and table once, in the definitions file.

    uv run python tools/logdict_compact.py data/logdict/events-BUILDID.json [FILE...]

Each FILE then names its events and tables by key, and the definitions file beside it (the manifest's
`event_definitions`) holds them. `epm2mod log` reads both forms. A file that is compact already does not change.
Name a file only when no generator writes it and no script reads it without `epm2mod.eventlog.expand`.
Not for the current dictionary (the manifest's `events`): the generators read it as it is.
"""
import json
import sys
from pathlib import Path

import _package  # noqa: F401
from epm2mod import eventlog
from epm2mod.paths import RepoPaths


def main(files: list[str]) -> int:
    """Compact the files; return the exit status."""
    paths = RepoPaths(Path(__file__).resolve().parents[1])
    kept = paths.event_definitions
    definitions = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}
    for name in files:
        path = Path(name).resolve()
        if path in (paths.events, kept) or not path.is_file():
            print(f"tools/logdict_compact.py: {name} is not a kept dictionary", file=sys.stderr)
            return 2
        raw = json.loads(path.read_text(encoding="utf-8"))
        small = eventlog.compact(raw, definitions)
        assert eventlog.expand(small, definitions) == raw, name
        path.write_text(json.dumps(small, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    # one definition per line: a new build adds lines and changes none
    lines = [
        f" {json.dumps(key)}: {json.dumps(definitions[key], ensure_ascii=False, separators=(',', ':'))}"
        for key in sorted(definitions)
    ]
    kept.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
