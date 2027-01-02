"""Check EPM2Mod.app in a disk image from make-dmg.sh, so a release cannot ship without its camera for calls.

    /usr/bin/python3 check-dmg.py DMG [--signed] [--after EARLIER_DMG]

Checks: the app's program is the Swift program (no AppleScript applet); the menu bar app is in
Contents/Library/LoginItems with LSUIElement; the camera extension is in
Contents/Library/SystemExtensions with the extension's Info.plist (SYSX, CMIOExtension) and a Mach service under its
app group; the extension's entitlements (sandbox, network client, the app group); the app and menu bar app share one
bundle version (a whole number), and with the extension one short version (the date); with --after, the app's bundle
version is greater than the earlier image's and the extension's is not lower; the signature verifies. With
--signed (a release), also: a Developer ID signature with the hardened runtime on both, both provisioning profiles
embedded, the app's install entitlement, and each entitlement of a restricted kind allowed by its profile.
Exit 0: every check passed; 1: one failed (each failure is printed). Runs on Apple's Python 3.9, standard library only.
"""

import plistlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXT_ID = "io.github.cfu288.epm2mod.camera.extension"
#: --after DMG: an earlier disk image (the newest release's) to compare the bundle versions with.
AFTER = sys.argv[sys.argv.index("--after") + 1] if "--after" in sys.argv[:-1] else ""
failures = []


def check(ok, line):
    """Print the check's line with PASS or FAIL, and remember a failure."""
    print(("PASS: " if ok else "FAIL: ") + line)
    if not ok:
        failures.append(line)


def entitlements(path):
    """The entitlements of a signed bundle, as a dict ({} when it has none)."""
    out = subprocess.run(
        ["codesign", "-d", "--entitlements", "-", "--xml", str(path)], capture_output=True, check=False
    ).stdout
    return plistlib.loads(out) if out.strip() else {}


def details(path):
    """codesign -dvv's lines (Authority, flags)."""
    return subprocess.run(["codesign", "-dvv", str(path)], capture_output=True, text=True, check=False).stderr


def profile(path):
    """The Entitlements of an embedded provisioning profile, or None when there is none."""
    if not path.is_file():
        return None
    # The profile is a signed CMS message with its plist stored whole inside. Reading it directly needs no keychain:
    # `security cms -D` fails in CI once the signing keychain, the only one in the search list, is deleted.
    data = path.read_bytes()
    start, end = data.find(b"<?xml"), data.find(b"</plist>")
    if start < 0 or end < start:
        return {}
    return plistlib.loads(data[start : end + len(b"</plist>")]).get("Entitlements", {})


def allowed(granted, wanted):
    """True if each restricted entitlement (com.apple.developer.*, application-identifier) matches the profile."""
    for key, value in wanted.items():
        if not (key.startswith("com.apple.developer.") or key == "com.apple.application-identifier"):
            continue
        given = granted.get(key)
        if isinstance(given, str) and given.endswith("*"):
            if not str(value).startswith(given[:-1]):
                return False
        elif given != value and not (isinstance(given, list) and value in given):
            return False
    return True


def main(dmg, signed):
    """Mount the disk image read-only, check its app, and detach it."""
    with tempfile.TemporaryDirectory() as mount:
        subprocess.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint", mount, dmg], check=True)
        try:
            check_app(Path(mount) / "EPM2Mod.app", signed)
        finally:
            subprocess.run(["hdiutil", "detach", "-quiet", mount], check=False)


def numbers(version):
    """A bundle version as numbers, to compare the way macOS does (2026.11.30 is (2026, 11, 30))."""
    return tuple(int(p) if p.isdigit() else 0 for p in version.split("."))


def dmg_versions(dmg):
    """The CFBundleVersion of EPM2Mod.app and of its camera extension in another disk image."""
    with tempfile.TemporaryDirectory() as mount:
        subprocess.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint", mount, dmg], check=True)
        try:
            app = Path(mount) / "EPM2Mod.app/Contents"
            plists = [app, app / f"Library/SystemExtensions/{EXT_ID}.systemextension/Contents"]
            return [
                plistlib.loads((p / "Info.plist").read_bytes()).get("CFBundleVersion", "") if p.is_dir() else ""
                for p in plists
            ]
        finally:
            subprocess.run(["hdiutil", "detach", "-quiet", mount], check=False)


def check_app(app, signed):
    """Every check on the app."""
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    program = app / "Contents/MacOS" / info.get("CFBundleExecutable", "")
    check(info.get("CFBundleExecutable") == "EPM2Mod" and program.is_file(), "the app's program is Contents/MacOS/EPM2Mod")
    check(not (app / "Contents/MacOS/applet").exists(), "no AppleScript applet is left")
    archs = subprocess.run(["lipo", "-archs", str(program)], capture_output=True, text=True, check=False).stdout.split()
    check(sorted(archs) == ["arm64", "x86_64"], f"the program runs on Apple silicon and Intel ({' '.join(archs)})")

    ext = app / "Contents/Library/SystemExtensions" / f"{EXT_ID}.systemextension"
    check(ext.is_dir(), f"the camera extension is at {ext.relative_to(app)}")
    if not ext.is_dir():
        return
    ext_info = plistlib.loads((ext / "Contents/Info.plist").read_bytes())
    check(ext_info.get("CFBundleIdentifier") == EXT_ID, "the extension's bundle ID")
    check(ext_info.get("CFBundlePackageType") == "SYSX", "the extension is a system extension (SYSX)")
    check((ext / "Contents/MacOS" / ext_info.get("CFBundleExecutable", "")).is_file(), "the extension's program is there")
    service = ext_info.get("CMIOExtension", {}).get("CMIOExtensionMachServiceName", "")
    ext_ent = entitlements(ext)
    groups = ext_ent.get("com.apple.security.application-groups", [])
    check(bool(service) and any(service.startswith(g) for g in groups), f"the Mach service {service} is under an app group {groups}")
    check(ext_ent.get("com.apple.security.app-sandbox") is True, "the extension runs in the app sandbox")
    check(ext_ent.get("com.apple.security.network.client") is True, "the extension may read the webcam stream on 127.0.0.1")
    menubar = app / "Contents/Library/LoginItems/EPM2Mod Webcam.app"
    bar_info = plistlib.loads((menubar / "Contents/Info.plist").read_bytes()) if menubar.is_dir() else {}
    check(bar_info.get("CFBundleIdentifier") == "io.github.cfu288.epm2mod.menubar", f"the menu bar app is at {menubar.relative_to(app)}")
    check(bar_info.get("LSUIElement") is True, "the menu bar app has no Dock icon (LSUIElement)")
    versions = [i.get("CFBundleVersion", "") for i in (info, bar_info)]
    camera = ext_info.get("CFBundleVersion", "")
    shorts = [i.get("CFBundleShortVersionString", "") for i in (info, ext_info, bar_info)]
    check(
        len(set(versions)) == 1 and versions[0].isdigit(),
        f"one bundle version, a whole number, for the app and menu bar app {versions}",
    )
    check(camera.isdigit(), f"the camera extension's own bundle version is a whole number ({camera})")
    check(
        len(set(shorts)) == 1 and re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", shorts[0]) is not None,
        f"one short version, the build's date YYYY.MM.DD, for the three {shorts}",
    )
    if AFTER:
        last, last_camera = dmg_versions(AFTER)
        check(
            numbers(versions[0]) > numbers(last),
            f"the bundle version {versions[0]} is greater than {last} of {Path(AFTER).name}",
        )
        check(
            numbers(camera) >= numbers(last_camera),
            f"the camera extension's bundle version {camera} is not lower than {last_camera} of {Path(AFTER).name}",
        )
    bar_program = menubar / "Contents/MacOS" / bar_info.get("CFBundleExecutable", "-")
    check(bar_program.is_file(), "the menu bar app's program is there")
    verify = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], capture_output=True, text=True)
    check(verify.returncode == 0, f"the app's signature verifies {verify.stderr.strip()}")
    if not signed:
        print("note: the Developer ID, the profiles and the app's install entitlement are checked with --signed")
        return

    app_ent = entitlements(app)
    check(app_ent.get("com.apple.developer.system-extension.install") is True, "the app may install the extension")
    lines = details(menubar)
    check("Authority=Developer ID Application" in lines, "the menu bar app has a Developer ID signature")
    check("runtime" in lines.split("flags=")[-1].split("\n")[0], "the menu bar app has the hardened runtime")
    for name, bundle, ent in (("app", app, app_ent), ("extension", ext, ext_ent)):
        lines = details(bundle)
        check("Authority=Developer ID Application" in lines, f"the {name} has a Developer ID signature")
        check("runtime" in lines.split("flags=")[-1].split("\n")[0], f"the {name} has the hardened runtime")
        granted = profile(bundle / "Contents/embedded.provisionprofile")
        check(granted is not None, f"the {name} embeds its provisioning profile")
        check(granted is not None and allowed(granted, ent), f"the {name}'s profile allows its entitlements")
    gate = subprocess.run(["spctl", "--assess", "--type", "execute", "-vv", str(app)], capture_output=True, text=True)
    check(gate.returncode == 0, f"Gatekeeper accepts the app {gate.stderr.strip()}")
    helper = app / "Contents/Resources/EPM2Mod/cli/src/epm2mod/EPM2Mod Camera Helper"
    # The type install: with execute, Gatekeeper rejects each program that is not in an app bundle of its own.
    gate = subprocess.run(["spctl", "--assess", "--type", "install", "-vv", str(helper)], capture_output=True, text=True)
    check(gate.returncode == 0, f"Gatekeeper accepts the camera helper {gate.stderr.strip()}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: check-dmg.py DMG [--signed] [--after EARLIER_DMG]", file=sys.stderr)
        sys.exit(2)
    main(sys.argv[1], "--signed" in sys.argv[2:])
    sys.exit(1 if failures else 0)
