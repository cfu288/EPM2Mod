"""Does switching the monitor's backlight off (``sdk api A11 0``) slow the battery's drain while the camera is on USB?

Run on the Mac, camera in USB mode MTP, from the repository root:

    uv run --extra usb python experiments/2026-12-13-backlight/scripts/backlight_probe.py OUT.jsonl [MINUTES]

Opens our session without shooting (live 3), switches the backlight off, logs the battery (level, vbat16, vbat8)
every 60 s for MINUTES (default 10), switches it on, logs MINUTES more, ends the session (live 0x200) and prints the
vbat16 slope of each half. The GUI state is logged every 10 s, to see whether a USB screen redraws and turns the
light on again. Research code.
"""

import json
import sys
import time
from pathlib import Path

from epm2mod import camprim, camrecipes, camshell, macptp

out = Path(sys.argv[1])
minutes = int(sys.argv[2]) if len(sys.argv) > 2 else 10
allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
link = macptp.open_mtp(allow)
cam = camrecipes.Cam(link)
t0 = time.monotonic()


def log(kind: str, **fields: object) -> None:
    """Append one record to OUT and print it."""
    record = {"t": round(time.monotonic() - t0, 1), "kind": kind, **fields}
    with out.open("a") as f:
        f.write(json.dumps(record) + "\n")
    print(record, flush=True)


def half(light: int) -> list[tuple[float, int]]:
    """Switch the backlight to ``light``, then log the battery each minute and the GUI state every 10 s."""
    log(
        "backlight",
        on=light,
        answer=camprim.backlight(link, light).strip().splitlines()[-1],
    )
    points = []
    start = time.monotonic()
    while time.monotonic() - start < minutes * 60 + 1:
        if int(time.monotonic() - start) % 60 < 10:
            b = camrecipes.read_battery(cam)
            points.append((time.monotonic() - t0, b.vbat16))
            log("battery", on=light, level=b.level, vbat16=b.vbat16, vbat8=b.vbat8)
        log("gui", on=light, state=hex(camprim.gui_state(link)))
        time.sleep(10)
    return points


def slope(points: list[tuple[float, int]]) -> float:
    """Least-squares slope of vbat16 in counts per minute."""
    n = len(points)
    mt = sum(t for t, _ in points) / n
    mv = sum(v for _, v in points) / n
    den = sum((t - mt) ** 2 for t, _ in points) or 1.0
    return 60 * sum((t - mt) * (v - mv) for t, v in points) / den


try:
    camrecipes.open_session(cam)
    off = half(0)
    on = half(1)
    log("slopes", off_per_min=round(slope(off), 3), on_per_min=round(slope(on), 3))
finally:
    camprim.backlight(link, 1)
    camprim.live(link, 0x200)  # end our session
    link.close()
