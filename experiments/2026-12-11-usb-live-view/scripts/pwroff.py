"""pwroff.py off OUT | check OUT: the camera probe of POWEROFF.md, a clean power-off over USB.

    uv run python experiments/2026-12-11-usb-live-view/scripts/pwroff.py off ~/usb-live/pwr1
    (switch the camera on with its ON/OFF button)
    uv run python experiments/2026-12-11-usb-live-view/scripts/pwroff.py check ~/usb-live/pwr1

macOS, camera in USB mode MTP, usb-tools-5 or later, through the camera agent (``macptp.open_mtp``).

off: live 0x101 (shooting, movie card writes off); Exposure compensation (setting 2): kept when its stored value is
in neither flash bank, else changed to the other of its two allowed values (0, 170); its table row (current, stored, bank 0, bank 1, -); ``camrecipes.power_off``; then the camera must
stop answering within 20 s. Writes OUT/pwroff.json.

check: live 0x101, the row again: bank 0 or bank 1 must hold the new value (that it was not there before is
checked too); then the old value is written back and the session ends (live 0x200).

Research code: one PASS or FAIL line per check; exit status = the number of FAILs.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camlink, camrecipes, camshell, macptp

ROOT = Path(__file__).resolve().parents[3]
SETTING, VALUES = 2, (0, 170)
FAILS: list[str] = []


def verdict(name: str, passed: bool, text: str) -> None:
    """One PASS or FAIL line."""
    print(f"{'PASS' if passed else 'FAIL'} {name}: {text}", flush=True)
    if not passed:
        FAILS.append(name)


def open_cam() -> camrecipes.Cam:
    """The camera over MTP with our session open (live 0x101)."""
    allow = camshell.AllowList.load(
        json.loads((ROOT / "data" / "cam" / "allow.json").read_text("utf-8"))
    )
    link = macptp.open_mtp(allow)
    code = link.live(1 | camlink.WRITES_OFF)
    if code != camlink.OK:
        link.close()
        raise SystemExit(f"live answered 0x{code:04X}: nothing was changed")
    return camrecipes.Cam(link)


def off(out: Path) -> None:
    """Change the setting, read its row, switch the camera off, check that it leaves USB."""
    cam = open_cam()
    row = camrecipes.snapshot_settings(cam)[SETTING]
    old = row[1]
    if old in row[2:4]:
        # the stored value is already in a flash bank: change it, so the bank must change at the power-off
        new = VALUES[1] if old != VALUES[1] else VALUES[0]
        camrecipes.set_setting(cam, SETTING, new)
        row = camrecipes.snapshot_settings(cam)[SETTING]
    else:
        new = old  # the stored value differs from both banks already (camera 2026-12-12: 170 stored, banks 0)
    print(
        f"setting {SETTING}: {old} -> {new}; row before the power-off {row}", flush=True
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "pwroff.json").write_text(
        json.dumps({"old": old, "new": new, "row_before": list(row)})
    )
    try:
        camrecipes.power_off(cam)  # sdk api A02 1 3
    except camlink.StartError as error:
        verdict("off", False, str(error))
        cam.link.close()
        return
    start, gone = time.monotonic(), False
    while time.monotonic() - start < 20:
        try:
            cam.link.peek(camlink.WRITES_OFF_WORD, 4)
        except Exception:  # noqa: BLE001 - the camera left USB
            gone = True
            break
        time.sleep(0.5)
    verdict(
        "off",
        gone,
        f"the camera {'left USB' if gone else 'still answered'} {time.monotonic() - start:.1f} s after the power-off",
    )
    if not gone:
        print("the camera stayed on: writing the old value back", flush=True)
        camrecipes.set_setting(cam, SETTING, old)
        cam.link.close()
        return
    try:
        cam.link.close()
    except Exception:  # noqa: BLE001 - already gone
        pass
    print(
        "now switch the camera on with its ON/OFF button, then run: pwroff.py check OUT",
        flush=True,
    )


def check(out: Path) -> None:
    """The row after the power cycle; then the old value back."""
    saved: dict[str, Any] = json.loads((out / "pwroff.json").read_text())
    cam = open_cam()
    try:
        row = camrecipes.snapshot_settings(cam)[SETTING]
        before = saved["row_before"]
        new = saved["new"]
        print(f"row after the power cycle {row} (before {before})", flush=True)
        verdict(
            "banks",
            new in row[2:4] and new not in before[2:4],
            f"bank columns {row[2:4]} hold {new}; before the power-off {before[2:4]}",
        )
        verdict("stored", row[1] == new, f"stored value {row[1]}")
        old = saved[
            "old"
        ]  # read from this camera by `off`: the guard is told so, as camera run's recall does
        camrecipes.restore_settings(cam, {SETTING: (old, old)}, [SETTING], cam.link.guard)  # type: ignore[attr-defined]
        print(f"setting {SETTING} written back to {old}", flush=True)
    finally:
        cam.link.close()


def main() -> int:
    """Run the step named on the command line."""
    if len(sys.argv) != 3 or sys.argv[1] not in ("off", "check"):
        print(__doc__)
        return 2
    (off if sys.argv[1] == "off" else check)(Path(sys.argv[2]))
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
