"""Print the Myset timeline of a decoded Debug Log of the build myset-button-4.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run python experiments/2026-12-06-myset-button-4/scripts/read_myset_log.py /path/to/log.json [--session N]

One line per start, press, mode change, menu recall and save, with the six rows that travel with a Myset as the
menus show them, and one line per write of the Spot Hilight setting (402) and of the old one (660) with the code
that made it. The function names come from the table KNOWN below (NOTES.md section 3) and, when the function map
is there (build/map/, made by `python3 tools/fwmap.py build`), from the strings that the function loads.

Research code. The events and their fields: NOTES.md section 3.
"""

import argparse
import bisect
import csv
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
EVENTS = ("myset_press", "myset_mode", "myset_recall", "myset_save", "myset_start", "myset_check")
MODES = {0: "none", 1: "P", 2: "A", 3: "S", 4: "M", 10: "movie", 42: "SCN", 49: "iAUTO", 51: "ART",
         53: "Myset1", 54: "Myset2", 55: "Myset3", 56: "Myset4"}
PEAKING = {1: "Off", 2: "Red", 3: "White", 4: "Yellow", 5: "Blue"}             # gen/peaking/mkspec_colours.py
DISTANCE = ["2m", "2.5m", "3.5m", "5m", "INF", "Hyperfocal", "1m", "1.5m"]      # gen/snap-focus/mkspec.py, VAL
SPEEDS = ['Auto', '60"', '50"', '40"', '30"', '25"', '20"', '15"', '13"', '10"', '8"', '6"', '5"', '4"', '3.2"',
          '2.5"', '2"', '1.6"', '1.3"', '1"', '1/1.3', '1/1.6', '1/2', '1/2.5', '1/3', '1/4', '1/5', '1/6', '1/8',
          '1/10', '1/13', '1/15', '1/20', '1/25', '1/30', '1/40', '1/50', '1/60', '1/80', '1/100', '1/125', '1/160',
          '1/200', '1/250', '1/320', '1/400', '1/500', '1/640', '1/800', '1/1000', '1/1250', '1/1600', '1/2000',
          '1/2500', '1/3200', '1/4000']                                         # gen/lss-menu/mkspec.py
KEYS = {0x2E: "Fn", 0x22: "the record button"}                                # seen in the emulator; L-Fn: not known
OUTCOME = {"on": "ON", "off": "OFF", "refused_never_saved": "refused: this Myset holds no settings (No Data)",
           "refused_wrong_mode": "refused: the mode is not P, A, S or M, or another Myset is on",
           "no_change": "nothing changed although the Myset is saved"}
# function start -> what it is (read in the firmware and seen in the emulator's trace)
KNOWN = {
    0x7E6FEA37: "the mode controller's write of one setting: a menu row, or stock code that sets a value",
    0x7E706B10: "list walker: a bank's values go to the menu values (a mode change, the end of a Myset)",
    0x7E706BDB: "list walker: a Myset's values go to the menu values (lists A and B)",
}
SETTING = {402: "Spot Hilight (402)", 660: "the old Spot Hilight setting (660)"}


def on_off(v):
    return {0: "Off", 1: "On"}.get(v, "value %d" % v)


def rows(r):
    """The six rows of one myset_rows record, as the menus show them."""
    a, b = r["args"]["a"], r["args"]["b"]
    lss = SPEEDS[a["lss"]] if a["lss"] < len(SPEEDS) else "value %d" % a["lss"]
    dist = DISTANCE[b["distance"]] if b["distance"] < len(DISTANCE) else "value %d" % b["distance"]
    return ("Peaking %s, Lowest S/S %s, Spot %s, Spot Hilight %s, Spot Shadow %s, Preset MF %s" % (
        PEAKING.get(a["peaking"], "value %d" % a["peaking"]), lss, on_off(a["spot"]), on_off(a["hilight"]),
        on_off(b["shadow"]), dist), b["old660"])


class FunctionMap:
    """Names for code addresses: KNOWN, and the strings of build/map when it is there."""

    def __init__(self):
        self.starts, self.strings = [], {}
        folder = os.path.join(ROOT, "build", "map")
        try:
            with open(os.path.join(folder, "functions.tsv")) as f:
                self.starts = sorted(int(row["addr"], 16) for row in csv.DictReader(f, delimiter="\t"))
            with open(os.path.join(folder, "strrefs.tsv")) as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    self.strings.setdefault(int(row["fn"], 16), []).append(row["text"].strip())
        except OSError:
            pass

    def name(self, addr):
        fn = None
        if self.starts:
            i = bisect.bisect_right(self.starts, addr) - 1
            fn = self.starts[i] if i >= 0 else None
        else:
            below = [k for k in KNOWN if k <= addr < k + 0x200]
            fn = max(below) if below else None
        if fn is None:
            return "0x%08X" % addr
        text = KNOWN.get(fn) or "; ".join(self.strings.get(fn, [])[:2]) or "no name"
        return "0x%08X in function 0x%08X (%s)" % (addr, fn, text)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log", help="the output of `epm2mod log FILE --json`")
    ap.add_argument("--session", type=int, help="only this session")
    a = ap.parse_args()
    doc = json.load(open(a.log))
    events = [e for e in (doc["events"] if isinstance(doc, dict) else doc) if "event" in e]
    if a.session is not None:
        events = [e for e in events if e.get("session") == a.session]
    fmap, session, shown = FunctionMap(), None, 0
    n = len(events)
    for i, e in enumerate(events):
        name = e["event"]
        if name not in EVENTS and name != "set_write":
            continue
        if e.get("session") != session:
            session = e.get("session")
            print("session %s" % session)
        t = "%9.3f s  " % (e["time_us"] / 1e6)
        shown += 1
        if name == "set_write":
            w = e["args"]["what"]
            print("%s  write: %s, %s := %s (%d), by %s" % (
                t, SETTING.get(w["id"], "setting %d" % w["id"]),
                "menu value" if w["store"] == "user" else "active value",
                on_off(w["value"]) if w["id"] == 402 else str(w["value"]), w["value"],
                fmap.name(int(e["args"]["caller"], 16))))
            continue
        mode = e["args"]["mode"]
        if name == "myset_mode" and i + 5 < n and any(
                x["event"] == "myset_press" and x["time_us"] - e["time_us"] < 100000 for x in events[i + 1:i + 6]):
            shown -= 1
            continue                             # this mode change belongs to the press that follows: one line
        own = []
        for x in events[i + 1:i + 5]:            # the rows records right after this record
            if x["event"] != "myset_rows":
                break
            own.append(x)
        if name == "myset_press":
            p = e["args"]["press"]
            text = "%s pressed: Myset%d %s (%s -> %s)" % (
                KEYS.get(int(p["key"], 16), "key %s" % p["key"]), p["myset"], OUTCOME.get(p["outcome"], p["outcome"]),
                MODES.get(p["before"], p["before"]), MODES.get(p["after"], p["after"]))
            if not own:                          # the rows are those of the mode change just before
                k = max((k for k in range(max(0, i - 6), i) if events[k]["event"] == "myset_mode"), default=None)
                if k is not None:
                    own = [x for x in events[k + 1:i] if x["event"] == "myset_rows"]
        elif name == "myset_mode":
            text = "mode change without a button (the mode screen, or the check): %s -> %s" % (
                MODES.get(mode["last"], mode["last"]), MODES.get(mode["dial"], mode["dial"]))
        elif name == "myset_recall":
            m = e["args"]["loaded"]
            text = "menu recall (Reset/Myset, %s, Yes), result %s, mode %s" % (
                MODES.get(m["myset"], m["myset"]), m["result"], MODES.get(mode["dial"], mode["dial"]))
        elif name == "myset_save":
            m = e["args"]["saved"]
            text = "save (Reset/Myset, %s, Set), mode %s" % (MODES.get(m["myset"], m["myset"]), MODES.get(mode["dial"], mode["dial"]))
        elif name == "myset_start":
            text = "start of the log: mode %s" % MODES.get(mode["dial"], mode["dial"])
        else:
            text = "check: %s is on and no button holds it; the camera goes back to the mode from before" % MODES.get(
                mode["dial"], mode["dial"])
        by = {x["args"]["b"]["store"]: rows(x) for x in own}
        line = t + text
        if 0 in by:
            line += " | now: %s" % by[0][0]
            if by[0][1]:
                line += " [660 = %d]" % by[0][1]
        print(line)
        pad = " " * len(t) + "    "
        if 0 in by and 1 in by and by[1] != by[0]:
            print(pad + "THE ACTIVE VALUES DIFFER from the menu values: %s [660 = %d]" % by[1])
        for store, label in ((21, "Myset1"), (22, "Myset2"), (23, "Myset3"), (24, "Myset4")):
            if store in by:
                print(pad + "%s holds: %s" % (label, by[store][0]) + (" [660 = %d]" % by[store][1] if by[store][1] else ""))
        if 16 in by and mode["dial"] >= 53:
            print(pad + "from before the Myset (comes back at off): %s" % by[16][0])
    if not shown:
        print("no Myset record in this log: is it from the build myset-button-4, with Debug Log On?", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
