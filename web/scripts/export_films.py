"""Write data/films/film-records.json, the films that look files are packed from (epm2mod.looks.lookpack.web_data).

    uv run python web/scripts/export_films.py               all of it. After a change of data/films/catalogue.json or a fit
    python3 web/scripts/export_films.py --firmware          only the list of released firmware. After a final release

The CLI (`epm2mod install`, `epm2mod films set`), the local app and the web site all read it. The list of released
firmware comes from the tags of the final releases, so fetch the tags first. The website's workflow makes the list
again before it builds the site. cli/tests/component/test_lookfile.py fails while the file is out of date.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod.paths import RepoPaths  # noqa: E402
from epm2mod.releasing import firmware_list  # noqa: E402

paths = RepoPaths(ROOT)
out = paths.film_records
firmware = firmware_list(paths)
if not firmware:
    sys.exit("no tag of a final release here: git fetch --tags")
if sys.argv[1:] == ["--firmware"]:
    data = json.loads(out.read_text())
else:
    from epm2mod.looks.lookpack import web_data

    data = web_data(paths)
out.write_text(json.dumps({"firmware": firmware, "films": data["films"], "slots": data["slots"]}, indent=1) + "\n")
print("wrote", out.relative_to(ROOT))
