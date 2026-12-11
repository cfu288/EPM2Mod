"""mkflow.py: write host/before-flow.txt and host/restore.txt, the first and the last cable script of a release flow.

before-flow.txt reads the camera before the first arm: the shutter count, the whole settings table, and each setting
that the flow may change, both stores, with a save step each. restore.txt, the last step of the flow, recalls those
values, writes them back, reads them back, then reads the shutter count and the settings table again: the outer check
FLOW (release_check.py --flow) compares the two tables. The settings are every id that the release scripts set, that
the cable scripts set, that expected.json lets a run or the taps change, and Debug Log (447), which the card runner
turns On, less the ids that the camera guard (data/cam/allow.json) does not let a script write. Run it again when a script changes: `uv run python tools/release-test/mkflow.py`.
"""

import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = {447}  # the card runner turns Debug Log On by itself


def ids():
    """Return the sorted setting ids that a release flow may change."""
    found = set(RUNNER)
    for path in glob.glob(os.path.join(HERE, "release-*.src")):
        found |= {int(m) for m in re.findall(r"^\s*set (\d+) ", open(path).read(), re.M)}
    for path in glob.glob(os.path.join(HERE, "host", "*.txt")):
        if os.path.basename(path) in ("before-flow.txt", "restore.txt"):
            continue
        found |= {int(m) for m in re.findall(r"Set_Camera(?:User)?Info (\d+) ", open(path).read())}
    with open(os.path.join(HERE, "expected.json")) as fh:
        want = json.load(fh)
    for key, part in want.items():
        if isinstance(part, dict):
            found |= set(part.get("settings", []))
    # The camera guard refuses a Set of an id that the allow-list does not let a value be written to (337).
    with open(os.path.join(HERE, "..", "..", "data", "cam", "allow.json")) as fh:
        writable = {int(k) for k, v in json.load(fh)["settings"].items() if "values" in v}
    return sorted(found & writable)


def reads():
    """The flow's outer reads: the shutter count and the whole settings table."""
    return ["send sdk api l06", "expect API_MAINTENANCE_RELEASE", "send app tool getmodeinfo", "expect @E"]


def main():
    """Write the two scripts."""
    settings = ids()
    head = "# Written by tools/release-test/mkflow.py; do not edit. Settings: %s\n" % " ".join(map(str, settings))
    before = [head + "# The first cable step of a release flow: what the camera holds before the test.",
              *reads()]
    restore = [head + "# The last cable step of a release flow: the camera's own values back, then the outer reads."]
    for i in settings:
        before += ["send app Get_CameraUserInfo %d" % i, "save u%d value:(-?\\d+)" % i,
                   "send app Get_CameraInfo %d" % i, "save c%d value:(-?\\d+)" % i]
        restore += ["recall u%d" % i, "recall c%d" % i,
                    "send app Set_CameraUserInfo %d {u%d}" % (i, i), "send app Set_CameraInfo %d {c%d}" % (i, i),
                    "send app Get_CameraUserInfo %d" % i, "expect value:{u%d}\\b" % i]
    restore += reads()
    for name, lines in (("before-flow.txt", before), ("restore.txt", restore)):
        with open(os.path.join(HERE, "host", name), "w") as fh:
            fh.write("\n".join(lines) + "\n")
    print("wrote host/before-flow.txt and host/restore.txt: %d settings" % len(settings))


if __name__ == "__main__":
    main()
