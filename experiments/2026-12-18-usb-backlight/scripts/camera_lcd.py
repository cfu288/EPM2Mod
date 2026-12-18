"""Camera steps of PLAN.md section 5 over the USB cable: one line per criterion, PASS or FAIL. Research code.

    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py probe       # P1-P5, current firmware, MTP
    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py idle SECONDS    # F2 (usb-lcd), MTP; SECONDS = 161
    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py watch SECONDS   # F4/F5: mode, level, GUI every 2 s
    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py press       # F6: waits for the owner's press
    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py storage     # F7 (usb-lcd), Storage
    uv run python experiments/2026-12-18-usb-backlight/scripts/camera_lcd.py log         # F8: usb_lcd records in the RAM rings

The words are read with peek (0x9484) in the uncached view: mode 0x605A5C70 (1 = Backlit LCD timer on) and level
0x605A5C74 (0 bright, 1 saved). Exit status 0 when every printed criterion passes.
"""

from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

from epm2mod import camlink, camprim, camrun, camshell
from epm2mod.eventlog import expand, load_dictionary

ROOT = Path(__file__).resolve().parents[3]
MODE, LEVEL = 0xA05A5C70, 0xA05A5C74  # 0x605A5C70/74 + 0x40000000
DICT = ROOT / "data" / "logdict" / "events-8b1f6c17a583ffce.json"
OPEN, CLOSE = 3, 0x200  # live: open our session only, end it
results: list[bool] = []


def verdict(cid: str, ok: bool, detail: str) -> None:
    """Print one criterion line."""
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {cid}  {detail}", flush=True)


def words(link: camlink.PtpTransport) -> tuple[int, int, int]:
    """The mode, the level and the GUI state."""
    mode, level = struct.unpack("<II", camprim.peek(link, MODE, 8))
    return mode, level, camprim.gui_state(link)


def link_for(mode: str) -> camlink.PtpTransport:
    """Open the camera in USB mode ``mode``."""
    allow = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text()))
    link = camlink.connect(allow, mode)
    if link is None:
        sys.exit(f"no {mode} link on this computer")
    return link


def lcd_seconds(link: camlink.PtpTransport) -> int:
    """Setting 161, Backlit LCD (8, 30, 60, 255 Hold), read inside our session."""
    return camprim.get_setting(link, 161, stored=False)


def step(name: str, action) -> None:
    """Run one clean-up action; when it fails, print why and go on, so one refused line cannot skip the others."""
    try:
        action()
    except Exception as error:  # noqa: BLE001  (every clean-up step must get its chance)
        results.append(False)
        print(f"FAIL {name}  {type(error).__name__}: {error}", flush=True)


def probe() -> None:
    """P1-P5 on the current firmware: arm the stock timer with A09 in a PC state and watch the level, one peek per
    wait (a peek is PTP traffic, which P4 tests on its own)."""
    link = link_for("mtp")
    camprim.live(link, OPEN)
    old = old_stored = None
    try:
        old = lcd_seconds(link)
        old_stored = camprim.get_setting(link, 161, stored=True)  # the guard sets back only values it read
        before = words(link)
        answer = camprim.start_save_lcd(link, 8)
        mode, level, gui = words(link)
        verdict("P1", "API_SUCCESS" in answer and mode == 1,
                f"GUI {gui:#x}, 161 was {old}, mode/level before {before[:2]}, A09: {answer.strip()!r}, mode {mode}")
        time.sleep(8 + 4)  # A09 wrote 8 s
        level = words(link)[1]
        verdict("P2", level == 1, f"level {level} 12 s after A09 (look at the screen now: dim or dark?)")
        for bit in (0, 1):
            camprim.ui_key(link, camprim.Key.UP, bit)
        woke = words(link)[1]
        time.sleep(8 + 6)  # the camera took more than 10 s to dim again after a wake (047 phase P)
        again = words(link)[1]
        verdict("P3", woke == 0 and again == 1, f"level {woke} after UP, {again} 14 s later")
        time.sleep(1)
        second = words(link)[1]  # P3's last peek came 1 s ago from a dimmed screen: did it wake it?
        verdict("P4", again == 1 and second == 1,
                f"level {again}, then {second} 1 s after that peek (0 = PTP traffic wakes the screen)")
    finally:
        def restore_161() -> None:
            now = lcd_seconds(link)
            if old is not None and now != old:  # A09 wrote 8: write the user's value back (stored, then current)
                camprim.set_setting(link, 161, old_stored, stored=True)
                camprim.set_setting(link, 161, old, stored=False)
            back = lcd_seconds(link)
            verdict("P5", back == old, f"161 back to {old} (A09 left {now}, reads {back})")

        def debug_log_on() -> None:
            was = camprim.get_setting(link, 447, stored=True)  # Debug Log On for phase F (read at the next start)
            for stored in (True, False):
                camprim.set_setting(link, 447, 1, stored=stored)
            print(f"Debug Log was {was} (1 On), now 1: write {was} back after phase F", flush=True)

        step("P5", restore_161)
        step("LOG", debug_log_on)
        step("CLOSE", lambda: camprim.live(link, CLOSE))


def idle(lcd: int) -> None:
    """F2: in MTP with no session of ours, the level reads 1 at the Backlit LCD time ``lcd`` (as P1 printed it) + 3 s
    from now. No shell line: our session (live 3) would stop the timer at the next GUI event."""
    link = link_for("mtp")
    mode, level, gui = words(link)
    print(f"GUI {gui:#x}, mode {mode}, level {level}")
    time.sleep(lcd + 3)
    mode, level, gui = words(link)
    verdict("F2", mode == 1 and level == 1, f"after {lcd + 3} s: GUI {gui:#x}, mode {mode}, level {level}")


def watch(seconds: float) -> None:
    """F4/F5: print mode, level and GUI every 2 s (run beside the webcam session)."""
    link = link_for("mtp")
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        mode, level, gui = words(link)
        print(f"{time.strftime('%H:%M:%S')} GUI {gui:#x} mode {mode} level {level}", flush=True)
        time.sleep(2)


def press() -> None:
    """F6: wait (up to 120 s) for the level to go to 0 after the owner's press, then for 1 again."""
    link = link_for("mtp")
    mode, level, _ = words(link)
    if level != 1:
        sys.exit(f"the level is {level}, not 1: run idle first")
    print("ask the owner to press UP once now", flush=True)
    t0 = time.monotonic()
    while words(link)[1] == 1 and time.monotonic() - t0 < 120:
        time.sleep(0.5)
    woke = time.monotonic() - t0
    t1 = time.monotonic()
    while words(link)[1] == 0 and time.monotonic() - t1 < 75:
        time.sleep(0.5)
    verdict("F6", woke < 120 and words(link)[1] == 1, f"woke after {woke:.1f} s of waiting, dimmed again "
            f"{time.monotonic() - t1:.1f} s after the wake")


def storage() -> None:
    """F7: in Storage, mode 0 and level 0 after the Backlit LCD time + 3 s (the shell answers in Storage)."""
    link = link_for("storage")
    lcd = camprim.get_setting(link, 161, stored=False)
    time.sleep(lcd + 3)
    mode, level, gui = words(link)
    verdict("F7", mode == 0 and level == 0, f"GUI {gui:#x}, after {lcd + 3} s: mode {mode}, level {level}")


def log() -> None:
    """F8: the usb_lcd records still in the RAM rings, and no firmware error."""
    link = link_for("mtp")
    defs = json.loads((ROOT / "data" / "logdict" / "definitions.json").read_text())
    words_ = load_dictionary(expand(json.loads(DICT.read_text()), defs))
    rings = camrun.Rings(link, words_)
    rings.seen = [0, 0]  # every record the rings still hold
    records = rings.poll()
    lcd = [r for r in records if r["event"] == "usb_lcd"]
    for r in lcd:
        print(json.dumps({k: r[k] for k in ("time_us", "args", "names") if k in r}))
    errors = [r for r in records if r.get("level") == "error"]
    actions = {r["args"]["what"] >> 16 & 0xFF for r in lcd}
    verdict("F8", {1, 3, 4} <= actions and not errors,
            f"{len(lcd)} usb_lcd records, actions {sorted(actions)}; {len(errors)} error records")


if __name__ == "__main__":
    step = sys.argv[1]
    steps = {"probe": probe, "press": press, "storage": storage, "log": log,
             "idle": lambda: idle(int(sys.argv[2])), "watch": lambda: watch(float(sys.argv[2]))}
    steps[step]()
    sys.exit(0 if all(results) else 1)
