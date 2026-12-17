"""Tests of the Mac disk image check (release/mac/check-dmg.py) that need no Mac.

    uv run python -m unittest discover -s cli/tests -p test_check_dmg.py
"""

import importlib.util
import plistlib
import tempfile
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "release" / "mac" / "check-dmg.py"


def load():  # type: ignore[no-untyped-def]
    """The check-dmg.py module."""
    spec = importlib.util.spec_from_file_location("check_dmg", PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProfileTests(unittest.TestCase):
    """profile() reads the Entitlements of a provisioning profile without a keychain."""

    def test_reads_the_plist_inside_the_der_wrapper(self) -> None:
        ent = {"com.apple.developer.system-extension.install": True}
        plist = plistlib.dumps({"Name": "EPM2Mod Developer ID", "Entitlements": ent})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "embedded.provisionprofile"
            path.write_bytes(b"\x30\x82\x1f\x00\x06\x09" + plist + b"\xa0\x82\x0c\x00signature")
            self.assertEqual(load().profile(path), ent)
            self.assertIsNone(load().profile(Path(tmp) / "missing"))


if __name__ == "__main__":
    unittest.main()
