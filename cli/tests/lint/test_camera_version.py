"""The Mac's camera extension has a new bundle version when its code changes, and only then.

macOS replaces the camera when its version changes, and programs that are already running lose a replaced camera until
they start again: FaceTime and Zoom showed no picture after an app update that changed nothing in it (2026-12-27).
"""

from __future__ import annotations

import hashlib
import plistlib
import unittest

from support import ROOT

FOLDER = ROOT / "release/mac/camera-extension/extension"
#: Each bundle version and the sha256 of its files. Add a row for a change; never edit a row that was in a release.
VERSIONS = {
    202612270001: "ef32b621bcde4cb4ab1799844d42b56b4948f5c16973d471df5154a1d2a59335",
}


def sources() -> str:
    """The sha256 of the extension's files, their names included, without the version itself."""
    version = plistlib.loads((FOLDER / "Info.plist").read_bytes())["CFBundleVersion"]
    total = hashlib.sha256()
    for path in sorted(p for p in FOLDER.iterdir() if p.suffix in (".swift", ".plist")):
        total.update(path.name.encode() + b"\0")
        total.update(path.read_bytes().replace(version.encode(), b"") + b"\0")
    return total.hexdigest()


class CameraVersion(unittest.TestCase):
    """The version in Info.plist belongs to the files beside it."""

    def test_the_version_changes_with_the_code(self) -> None:
        """The newest row of VERSIONS is Info.plist's version and the files' sha256."""
        version = int(plistlib.loads((FOLDER / "Info.plist").read_bytes())["CFBundleVersion"])
        self.assertEqual(version, max(VERSIONS))
        self.assertEqual(
            VERSIONS[version],
            sources(),
            "the camera extension changed: raise CFBundleVersion in its Info.plist and add a row to VERSIONS",
        )


if __name__ == "__main__":
    unittest.main()
