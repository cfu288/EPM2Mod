"""Write data/cam/script-screens.json: the frame hash of each destructive screen that `epm2mod script check` refuses.

    uv run python gen/card-runner/screens.py WORKDIR
    WORKDIR  scratch folder for the emulator runs (outside the repository)

The file's `walks` give the keys from live view to each screen (never the last OK) and the MENU presses back. This
script runs each walk by the card runner itself in the emulator, on the build of mkspec.py (NAME), and writes the
frame hash of the screen at the walk's end. It needs the emulator (uv run epm2mod init). It runs after mkspec.py.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import _package  # noqa: E402,F401
from epm2mod import scriptlab  # noqa: E402
from epm2mod.paths import RepoPaths  # noqa: E402

NAME = "myset-panel-10"                # the release build: myset-panel-9 with the Debug Log kept off the card after a USB session


def main():
    work = Path(sys.argv[1]).resolve()
    os.makedirs(work, exist_ok=True)
    # the image and the emulator states go into the scratch folder: a state of an earlier image is not used
    paths = RepoPaths(ROOT).with_locations(out_dir=work / "out")
    lab = scriptlab.open_lab(paths, paths.build(NAME), False, lambda data: [])
    out = paths.location("script_screens")
    d = json.load(open(out))
    d["build"], d["screens"] = NAME, scriptlab.screen_hashes(lab, d["walks"], work)
    with open(out, "w") as fh:
        json.dump(d, fh, indent=1)
        fh.write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(d["screens"]), "screens")


if __name__ == "__main__":
    main()
