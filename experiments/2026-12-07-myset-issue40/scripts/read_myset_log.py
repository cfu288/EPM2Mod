"""Print the Myset timeline of a decoded Debug Log of the build myset-issue40, with a verdict per criterion.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run python experiments/2026-12-07-myset-issue40/scripts/read_myset_log.py /path/to/log.json \
        [--looks /path/to/EPM2LOOK.BIN] [--session N]

One line per mode-screen open, step and choice, and per Myset start, press, mode change, menu recall and save. At each
Myset load it prints what the Myset holds and what the camera works with now (shooting mode, film simulation, WB, WB
shift, exposure compensation, AF target, highlight and shadow), and at each leave what came back. The last lines give
the verdict of criteria 1, 2 and 4 to 8 and 11 of NOTES.md in plain words. --looks names the film of each ART entry
from the look pack on the card.

Research code, after experiments/2026-12-06-myset-button-4/scripts/read_myset_log.py. Events: NOTES.md section 5.
"""

import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
EVENTS = ("myset_press", "myset_mode", "myset_recall", "myset_save", "myset_start", "myset_check", "myset_screen")
MODES = {0: "none", 1: "P", 2: "A", 3: "S", 4: "M", 10: "movie", 42: "SCN", 49: "iAUTO", 51: "ART",
         53: "Myset1", 54: "Myset2", 55: "Myset3", 56: "Myset4"}
API = {2: "iAUTO", 3: "SCN", 5: "movie", 9: "P", 10: "A", 11: "S", 12: "M", 15: "ART",
       16: "Myset1", 17: "Myset2", 18: "Myset3", 19: "Myset4"}
SHOOT = {3: "P", 4: "A", 5: "S", 6: "M"}
WB = {0: "Auto"}
TEXTS = {1328: "iAUTO's text", 604: "Myset1", 605: "Myset2", 606: "Myset3", 607: "Myset4"}
OUTCOME = {"on": "ON", "off": "OFF", "refused_never_saved": "refused: this Myset holds no settings (No Data)",
           "refused_wrong_mode": "refused: the mode is not P, A, S or M, or another Myset is on",
           "no_change": "nothing changed although the Myset is saved"}
FIELDS = ("shooting mode", "film simulation", "WB", "WB shift", "exposure compensation", "AF target",
          "highlight", "shadow")
CRIT = {"shooting mode": 4, "film simulation": 5, "WB": 6, "WB shift": 6, "exposure compensation": 6, "AF target": 6,
        "highlight": 7, "shadow": 7}


def s8(v):
    return v - 256 if v > 127 else v


def ev(v):
    v = v - 65536 if v > 32767 else v
    return "%+.1f" % (v / 256)


def film_names(path):
    """ART entry (0 = ART1) -> the film's name, from a look pack."""
    if not path:
        return {}
    sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
    from epm2mod.looks.lookfile import unpack  # noqa: E402
    return {look.slot: look.name for look in unpack(open(path, "rb").read())}


def values(store_records, films):
    """The criterion values of one store, as text by field, from its myset_vals and myset_vals2 records."""
    v, w = store_records.get("myset_vals"), store_records.get("myset_vals2")
    if not v or not w:
        return None
    a, b, c, d = v["args"]["a"], v["args"]["b"], w["args"]["a"], w["args"]["b"]
    if a["picture"] == 100:
        film = "ART%d" % (a["art_entry"] + 1)
        if a["art_entry"] in films:
            film += " (%s)" % films[a["art_entry"]]
    else:
        film = "Picture Mode %d" % a["picture"]
    return {
        "shooting mode": SHOOT.get(a["mode"], "mode %d" % a["mode"]),
        "film simulation": film,
        "WB": WB.get(a["wb"], "WB %d" % a["wb"]),
        "WB shift": "A%+d/%+d G%+d/%+d" % (s8(c["wb_a1"]), s8(c["wb_a2"]), s8(d["wb_g1"]), s8(d["wb_g2"])),
        "exposure compensation": ev(c["expcomp"]),
        "AF target": "position %d" % b["af_target"],
        "highlight": "%+d" % s8(b["highlight"]),
        "shadow": "%+d" % s8(b["shadow"]),
    }, SHOOT.get(d["exp_mode"], "mode %d" % d["exp_mode"])


def show(vals):
    return ", ".join("%s %s" % (k, vals[k]) for k in FIELDS)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log", help="the output of `epm2mod log FILE --json`")
    ap.add_argument("--looks", help="the look pack EPM2LOOK.BIN of the card, for the films' names")
    ap.add_argument("--session", type=int, help="only this session")
    a = ap.parse_args()
    films = film_names(a.looks)
    doc = json.load(open(a.log))
    events = [e for e in (doc["events"] if isinstance(doc, dict) else doc) if "event" in e]
    if a.session is not None:
        events = [e for e in events if e.get("session") == a.session]
    session, shown = None, 0
    seen = {"choices": set(), "screen_text": set(), "loads": [], "leaves": []}
    before = None                                  # bank 0 at the last load: the settings from before the Myset
    for i, e in enumerate(events):
        name = e["event"]
        if name not in EVENTS:
            continue
        if e.get("session") != session:
            session = e.get("session")
            print("session %s" % session)
        t = "%9.3f s  " % (e["time_us"] / 1e6)
        shown += 1
        if name == "myset_screen":
            w, s = e["args"]["what"], e["args"]["shown"]
            kind = w["kind"]
            label = TEXTS.get(s["text"], "text %d" % s["text"])
            row = "row On" if w["row"] == 1 else "row Off"
            if kind == "open":
                print(t + "mode screen opened (%s): the iAUTO position shows %s (%s, picture %d)" % (
                    row, API.get(w["mode"], w["mode"]), label, s["picture"]))
                if w["row"] == 1 and w["mode"] >= 16:
                    seen["screen_text"].add(label)
            elif kind == "step":
                print(t + "mode screen, up/down on the Myset entry: now %s (%s)" % (API.get(w["mode"], w["mode"]), label))
                seen["screen_text"].add(label)
            else:
                print(t + "mode screen, OK on entry %d: %s chosen (%s)" % (w["entry"], API.get(w["mode"], w["mode"]), row))
                if w["mode"] >= 16:
                    seen["choices"].add(w["mode"] - 15)
            continue
        mode = e["args"]["mode"]
        own = {}
        for x in events[i + 1:i + 13]:
            if x["event"] not in ("myset_rows", "myset_vals", "myset_vals2"):
                break
            own.setdefault(x["args"]["b"]["store"], {})[x["event"]] = x
        by = {k: values(r, films) for k, r in own.items()}
        if name == "myset_press":
            p = e["args"]["press"]
            text = "button: Myset%d %s (%s -> %s)" % (p["myset"], OUTCOME.get(p["outcome"], p["outcome"]),
                                                      MODES.get(p["before"], p["before"]), MODES.get(p["after"], p["after"]))
        elif name == "myset_mode":
            text = "mode change: %s -> %s" % (MODES.get(mode["last"], mode["last"]), MODES.get(mode["dial"], mode["dial"]))
        elif name == "myset_recall":
            text = "menu recall (Reset/Myset, %s, Yes)" % MODES.get(e["args"]["loaded"]["myset"], "?")
        elif name == "myset_save":
            text = "save (Reset/Myset, %s, Set)" % MODES.get(e["args"]["saved"]["myset"], "?")
        elif name == "myset_start":
            text = "start: mode %s" % MODES.get(mode["dial"], mode["dial"])
        else:
            text = "check: %s is on and no button holds it; back to the mode from before" % MODES.get(mode["dial"], "?")
        print(t + text)
        pad = " " * len(t) + "    "
        now = by.get(1)
        if now:
            print(pad + "the camera works with: %s (exposure mode %s)" % (show(now[0]), now[1]))
        dial = mode["dial"]
        bank = by.get(dial - 32) if dial >= 53 else None
        if name == "myset_recall":
            bank = by.get(e["args"]["loaded"]["myset"] - 32)
        if bank:
            print(pad + "the Myset holds:        %s" % show(bank[0]))
        if now and bank and name in ("myset_mode", "myset_press", "myset_start", "myset_recall"):
            diff = [k for k in FIELDS if now[0][k] != bank[0][k] and not (name == "myset_recall" and k == "shooting mode")]
            seen["loads"].append((name, dial, diff))
            print(pad + ("LOADED: every value is the Myset's" if not diff else "DIFFERS from the Myset: " + ", ".join(diff)))
            before = by.get(16)
        if name in ("myset_mode", "myset_check") and mode["last"] >= 53 and dial < 53 and now and before:
            diff = [k for k in FIELDS if now[0][k] != before[0][k]]
            seen["leaves"].append(diff)
            print(pad + ("LEFT: every value from before the Myset is back" if not diff else
                         "LEFT, but these differ from before the Myset: " + ", ".join(diff)))
    if not shown:
        print("no Myset record in this log: is it from the build myset-issue40, with Debug Log On?", file=sys.stderr)
        return 1
    print("\nVERDICT")
    ch = sorted(seen["choices"])
    print("criterion 1 (a Myset chosen on the mode screen loads it): %s" % (
        "yes, Myset%s" % ", Myset".join(map(str, ch)) if ch else "not seen: no Myset was chosen on the mode screen"))
    print("criterion 2 (four Mysets reachable): %s" % ("yes, all four were chosen" if len(ch) == 4 else
                                                     "%d of 4 chosen in this log" % len(ch)))
    loads = [l for l in seen["loads"] if l[0] != "myset_recall"]
    for c in (4, 5, 6, 7):
        names = [k for k in FIELDS if CRIT[k] == c]
        bad = [l for l in loads if set(l[2]) & set(names)]
        print("criterion %d (%s come with the Myset): %s" % (c, ", ".join(names), "not seen: no Myset load" if not loads
              else "yes, in %d of %d loads" % (len(loads) - len(bad), len(loads)) if not bad else
              "NO in %d of %d loads" % (len(bad), len(loads))))
    lv = seen["leaves"]
    print("criterion 8 (leaving brings back the settings from before): %s" % (
        "not seen" if not lv else "yes, %d of %d" % (sum(1 for d in lv if not d), len(lv))))
    st = sorted(seen["screen_text"])
    print("criterion 11 (the entry names the Myset): %s" % ("the screen was given the text %s" % ", ".join(st) if st
                                                            else "not seen"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
