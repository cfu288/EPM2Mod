"""The emulator lab checks of tools/release-test/rawtherapee-films.src (NOTES.md). Exit status 0 when both pass.

    uv run epm2mod build make webcam-7-pin-hole-wb --disable-ibis
    emulator/mkstate build/webcam-7-pin-hole-wb-no-stabilizer.BIN build/emu/state/w7-p.json p
    uv run python experiments/2026-12-17-rawtherapee-develop/scripts/lab.py OUT

1. Keep Warm Color: read the 800 user values, set Keep Warm Color Off in its picker (Custom Menu G), read them again:
   only 429 changes, from 1 to 0. Then 429 = 0 set by cable in both stores reads back 0.
2. Two RAWs, LUTC9998 (dated 2026:01:01) and LUTC9999 (2026:02:02), developed by the keys of the
   script's DEV steps: the first with no LEFT, the second with LEFT once per picture after it (the first
   RAW and its JPEGs). Each JPEG must carry the date of the RAW its development picked. The emulator fails a RAW save
   now and then (experiments/2026-11-20-raw-edit-art-bkt/NOTES.md 8.3), so a pre-run counts the first develop's JPEGs.
"""

import json
import os
import re
import shutil
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "emulator"))
import emuenv  # noqa: E402

IMAGE = os.path.join(REPO, "build", "webcam-7-pin-hole-wb-no-stabilizer.BIN")
STATE = os.path.join(REPO, "build", "emu", "state", "w7-p.json")
SDKRUN = os.path.join(REPO, "experiments", "2026-12-07-sdk-api", "scripts", "sdkrun.mjs")
RAW = os.path.join(REPO, "emulator", "testraw", "PB130001.ORF")
DATES = (0x814, 0xBC5, 0xBD9)  # DateTimeOriginal, CreateDate and ModifyDate of PB130001.ORF, 19 bytes each
RAWS = {"LUTC9998.ORF": "2026:01:01 10:00:00", "LUTC9999.ORF": "2026:02:02 20:00:00"}
SCRIPT = os.path.join(REPO, "tools", "release-test", "rawtherapee-films-1.src")


def dev_keys():
    """The keys and waits of the script's step DEV 1, as artbkt.mjs steps, split at its Sel. Image: the keys to Sel.
    Image, and the keys after it (RAW menu, RAW Data Edit, ART BKT, Yes, the run, No, the half press)."""
    text = open(SCRIPT).read().split('step "DEV 1')[1].split("\nstep ")[0]
    steps = []
    for line in text.splitlines()[1:]:
        verb, _, rest = line.strip().partition(" ")
        if verb == "key":
            steps += [f"key:{k}" for k in rest.split()]
        elif verb == "wait":
            steps.append(f"w:{int(float(rest) * 1000)}")
        elif verb == "down" and rest == "HALF":
            steps.append("key:S1")
    # Sel. Image is the screen after the third OK (the full menu, Edit, then Sel. Image)
    at = [i for i, s in enumerate(steps) if s == "key:OK"][2] + 2
    return steps[:at], steps[at:]


TO_SEL, DEVELOP = dev_keys()
# Custom Menu G, Keep Warm Color (row F), its picker, Off, OK
KEEP_WARM = ["@press MENU", "@press RIGHT", "@press OK"] + ["@press DOWN"] * 3 + ["@press RIGHT"] + ["@press DOWN"] * 6 + \
    ["@press RIGHT"] + ["@press DOWN"] * 5 + ["@press RIGHT", "@press DOWN", "@press OK"]


def keep_warm(out):
    """Check 1; return the failures."""
    scan = [f"app Get_CameraUserInfo {i}" for i in range(800)]
    cable = ["app Set_CameraUserInfo 429 1", "app Set_CameraInfo 429 1", "app Set_CameraUserInfo 429 0",
             "app Set_CameraInfo 429 0", "app Get_CameraUserInfo 429", "app Get_CameraInfo 429"]
    lines = [":", *scan, *KEEP_WARM, *scan, "@press MENU", "@press MENU", *cable]
    env = emuenv.tool_env(IMAGE, {"E101_STATE": STATE, "TAILMS": "0", "CMDMS": "3000"})
    p = subprocess.run(emuenv.tool_command(SDKRUN, [out, *lines]), env=env, capture_output=True, text=True, check=True)
    answers = [json.loads(line).get("console", "") for line in p.stdout.splitlines() if '"line":"app ' in line]
    values = [int(m[1]) if (m := re.search(r"value:\s*(-?\d+)", a)) else None for a in answers]
    changed = [(i, values[i], values[800 + i]) for i in range(800) if values[i] != values[800 + i]]
    fails = [] if changed == [(429, 1, 0)] else [f"the picker changed {changed}, expected only 429 from 1 to 0"]
    return fails + ([] if values[-2:] == [0, 0] else [f"429 = 0 by cable read back {values[-2:]}"])


def lab(out, card, steps):
    """Run emulator/boot/artbkt.mjs; return the dates in each JPEG's head, by file name."""
    shutil.rmtree(out, ignore_errors=True)
    env = emuenv.tool_env(IMAGE, {"E101_STATE": STATE, "E101_CARD": card, "E101_RTC": "2026-12-17T12:00:00",
                                  "SYMS": os.path.join(REPO, "data", "specs", "raw-edit-art-bkt-3.json"),
                                  "STANDIN": "1", "HEADS": os.path.join(out, "heads"), "SHOTS": out})
    subprocess.run(emuenv.tool_command("artbkt.mjs", steps), env=env, capture_output=True, text=True, check=True)
    heads = os.path.join(out, "heads")
    names = sorted(os.listdir(heads)) if os.path.isdir(heads) else []
    return {n: set(re.findall(rb"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d", open(os.path.join(heads, n), "rb").read())) for n in names}


def two_raws(out):
    """Check 2; return the failures."""
    card = os.path.join(out, "card")
    os.makedirs(os.path.join(card, "DCIM", "100OLYMP"))
    raw = bytearray(open(RAW, "rb").read())
    for name, date in RAWS.items():
        for at in DATES:
            raw[at:at + 19] = date.encode()
        open(os.path.join(card, "DCIM", "100OLYMP", name), "wb").write(raw)
    first = lab(os.path.join(out, "pre"), card, [*TO_SEL, *DEVELOP])
    # the script steps back 14 per develop (the RAW and its 13 JPEGs); the emulator writes fewer JPEGs, so here it is
    # the JPEGs this develop wrote, and the RAW itself
    back = len(first) + 1
    both = lab(os.path.join(out, "run"), card, [*TO_SEL, *DEVELOP, *TO_SEL] +
               ["key:LEFT", "w:800"] * back + ["shot:picked", *DEVELOP])
    want = [RAWS["LUTC9999.ORF"]] * len(first)
    got = [b" ".join(sorted(d)).decode() for d in both.values()]
    fails = [] if first and got[:len(first)] == want else [f"first develop: {got[:len(first)]}, expected {want}"]
    rest = got[len(first):]
    if not rest or any(d != RAWS["LUTC9998.ORF"] for d in rest):
        fails.append(f"second develop after {back} LEFT: {rest}, expected {RAWS['LUTC9998.ORF']}")
    print(f"two RAWs: {len(first)} JPEG(s) of LUTC9999, then {back} LEFT, then {len(rest)} JPEG(s): {rest}")
    return fails


if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1])
    shutil.rmtree(out, ignore_errors=True)
    fails = keep_warm(os.path.join(out, "keep-warm")) + two_raws(out)
    print("\n".join(fails) or "lab: PASS")
    sys.exit(1 if fails else 0)
