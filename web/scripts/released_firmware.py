"""Print the final releases and what each reads from a look pack, as JSON (epm2mod.looks.records.released).

    python3 web/scripts/released_firmware.py

The build of the website and of the installer page runs it (web/packages/ui/releasedFirmware.ts). It exits with status 1 in a
checkout without release tags. Then run: git fetch --tags
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cli" / "src"))
from epm2mod.errors import BuildError  # noqa: E402
from epm2mod.looks.records import released  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402

try:
    print(json.dumps([vars(firmware) for firmware in released(RepoPaths(ROOT))]))
except BuildError as error:
    sys.exit(str(error))
