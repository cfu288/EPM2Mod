#!/usr/bin/env python3
"""Print what the ISO events of a Debug Log say, one line per ISO change, exposure calculation and frame.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py /path/to/log.json [--session N]

Research code for the build iso-low-2 (NOTES.md section 9). The events: iso_set, iso_exposure with
iso_exposure_gain, iso_frame with iso_frame_tone. `frames(doc)` returns the frame lines as records for
analyse_iso_frames.py. Self-check: `read_iso_log.py --selftest`.
"""
import json
import sys

ISOS = [200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400, 8000, 10000, 12800,
        16000, 20000, 25600]
TIMES = ["60", "50", "40", "30", "25", "20", "15", "13", "10", "8", "6", "5", "4", "3.2", "2.5", "2", "1.6", "1.3", "1",
         "1/1.3", "1/1.6", "1/2", "1/2.5", "1/3", "1/4", "1/5", "1/6", "1/8", "1/10", "1/13", "1/15", "1/20", "1/25",
         "1/30", "1/40", "1/50", "1/60", "1/80", "1/100", "1/125", "1/160", "1/200", "1/250", "1/320", "1/400", "1/500",
         "1/640", "1/800", "1/1000", "1/1250", "1/1600", "1/2000", "1/2500", "1/3200", "1/4000"]
FNOS = ["1.0", "1.1", "1.2", "1.4", "1.6", "1.8", "2.0", "2.2", "2.5", "2.8", "3.2", "3.5", "4.0", "4.5", "5.0", "5.6",
        "6.3", "7.1", "8.0", "9.0", "10", "11", "13", "14", "16", "18", "20", "22"]
PROGRAMS = {3: "P", 4: "A", 5: "S", 6: "M", 76: "movie P"}
CLASSES = {0: "0 (EXIF GainControl None)", 1: "1 (Low gain up)", 2: "2 (High gain up)"}
TYPES = {4099: "RAW Data Edit, preview", 4111: "RAW Data Edit, saved JPEG"}
SETTERS = {"0x7E6FEA4B": "one setting written", "0x7E68010D": "a set of settings loaded"}
LIVE = ("0x00005000", "0x00005100")              # GUI states of the plain live view


def num(text):
    """Return the number of a hex field ("0x0500") or of a number."""
    return int(text, 16) if isinstance(text, str) else int(text)


def iso(sv):
    """The ISO as the camera shows it: AUTO, LOW, or the number of the 1/3 EV list."""
    sv = num(sv)
    if sv == 0:
        return "AUTO"
    if sv == 0x0500:
        return "LOW"
    step = round((sv - 0x0600) * 3 / 256)
    exact = sv == 0x0600 + (step * 256 + (1 if step > 0 else -1)) // 3 if step % 3 else sv == 0x0600 + step * 256 // 3
    if 0 <= step < len(ISOS) and exact:
        return str(ISOS[step])
    return "%.0f (0x%04X)" % (100 * 2 ** ((sv - 0x0500) / 256), sv)


def shutter(tv):
    """The shutter speed of a Tv in 1/256 EV, as the nearest 1/3 EV name."""
    step = round(tv * 3 / 256) + 18              # TIMES[18] is 1 s
    return (TIMES[step] if 0 <= step < len(TIMES) else "2^%.2f" % (-tv / 256)) + " s"


def aperture(av):
    """The f-number of an Av in 1/256 EV (Av 0x0200 = f/2), as the nearest 1/3 EV name."""
    step = round(av * 3 / 256)
    return "f/" + (FNOS[step] if 0 <= step < len(FNOS) else "%.1f" % 2 ** (av / 512))


def row(sensor):
    """The row of the sensor gain table for an ISO value, as 0x7E695262 takes it."""
    x = 3 * (min(max(num(sensor), 0x0500), 0x0D00) - 0x0500)
    return "row %d" % (x >> 8) + (" + %d/256" % (x & 255) if x & 255 else "")


def stops(q8):
    return "%.2f stop" % (q8 / 256)


def lines(doc, session=None):
    """Yield (kind, session, seconds, text, record) for the ISO events of a decoded log."""
    events = [e for e in doc["events"] if not e.get("marker")]
    screen, calc = {}, {}
    for i, e in enumerate(events):
        s, name, a = e.get("session"), e.get("event"), e.get("args", {})
        if session is not None and s != session:
            continue
        t = e.get("time_us", 0) / 1e6
        if name == "boot":
            yield "start", s, t, "the camera starts", {}
        elif name == "gui_state":
            if a["state"] not in LIVE:
                screen[s] = e.get("names", {}).get("state") or a["state"]
        elif name == "iso_set":
            who = SETTERS.get(a["caller"], "caller " + a["caller"])
            yield "set", s, t, "ISO setting %s -> %s (%s; screen: %s)" % (
                iso(a["change"]["old"]), iso(a["change"]["new"]), who, screen.get(s, "live view")), {}
        elif name == "iso_exposure":
            g = events[i + 1].get("args", {}) if i + 1 < len(events) and events[i + 1].get("event") == "iso_exposure_gain" else None
            x, used, setting = a["exposure"], num(a["iso"]["used"]), num(a["iso"]["setting"])
            text = "%s %s, ISO %s (setting %s)" % (shutter(x["tv"]), aperture(x["av"]), iso(used), iso(setting))
            if g:
                st, sensor = g["state"], num(g["gain"]["sensor_iso"])
                text = "program %s: %s; offset %s (%s), sensor gain %s, value %d; bv %.2f%s" % (
                    PROGRAMS.get(st["program"], st["program"]), text, stops(used - sensor),
                    "taken off" if st["offset_applied"] else "none", row(sensor), g["gain"]["value"], st["bv"] / 256,
                    "; OVER the range of shutter speed and aperture" if st["over_exp"] == 2 else "")
                if setting == 0 and used == 0x0600 and st["over_exp"] == 2:
                    text += " (ISO Auto is at its lowest, 200)"
            calc[s] = (t, x["tv"], x["av"])
            yield "calc", s, t, "exposure calculation, " + text, {}
        elif name == "iso_frame":
            g = events[i + 1].get("args", {}) if i + 1 < len(events) and events[i + 1].get("event") == "iso_frame_tone" else None
            frame, sensor, gain = num(a["iso"]["frame"]), num(a["iso"]["sensor"]), a["gain"]
            rec = {"session": s, "time_s": t, "iso": iso(frame), "sensor": sensor, "row": row(sensor),
                   "offset_stops": gain["offset"] / 256, "digital": gain["digital"] / 256, "kind": "captured"}
            text = "ISO %s, sensor gain %s (ISO value 0x%04X), offset %s, digital gain %.2f" % (
                iso(frame), row(sensor), sensor, stops(gain["offset"]), gain["digital"] / 256)
            if g:
                f = g["flags"]
                if f["from_raw"]:
                    rec["kind"] = TYPES.get(g["record"]["type"], "from a RAW, type %d" % g["record"]["type"])
                rec.update(cls=f["gain_control"], tone=f["tone"], headroom_stops=g["record"]["headroom"] / 256)
                text += ", tone flag %d, class %s; this body's headroom %s" % (
                    f["tone"], CLASSES.get(f["gain_control"], f["gain_control"]), stops(g["record"]["headroom"]))
            if rec["kind"] == "captured" and s in calc:
                text += "; last calculation logged %.1f s before: %s %s" % (t - calc[s][0], shutter(calc[s][1]),
                                                                           aperture(calc[s][2]))
            yield "frame", s, t, "FRAME (%s): %s" % (rec["kind"], text), rec


def frames(doc):
    """The frame records of a decoded log, in the log's order."""
    return [rec for kind, _, _, _, rec in lines(doc) if kind == "frame"]


def selftest():
    assert [iso(v) for v in (0, 0x500, 0x600, 0x655, 0x6AB, 0x700, 0x755, 0xD00)] == \
        ["AUTO", "LOW", "200", "250", "320", "400", "500", "25600"], [iso(v) for v in (0x655, 0x6AB)]
    assert iso(0x0612).startswith("21") and shutter(768) == "1/8 s" and shutter(1024) == "1/15 s"
    assert shutter(-256) == "2 s" and aperture(512) == "f/2.0" and aperture(435) == "f/1.8"
    assert row(0x04AB) == "row 0" and row(0x0556) == "row 1 + 2/256" and row(0x0600) == "row 3"
    doc = {"events": [
        {"session": 1, "time_us": 1000000, "event": "gui_state", "args": {"state": "0x00005705"},
         "names": {"state": "ShootingMenu: live control (OK)"}},
        {"session": 1, "time_us": 2000000, "event": "iso_set",
         "args": {"change": {"old": "0x0600", "new": "0x0500"}, "caller": "0x7E6FEA4B"}},
        {"session": 1, "time_us": 2000100, "event": "iso_exposure",
         "args": {"exposure": {"tv": 768, "av": 512}, "iso": {"used": "0x0500", "setting": "0x0500"}}},
        {"session": 1, "time_us": 2000101, "event": "iso_exposure_gain",
         "args": {"gain": {"sensor_iso": "0x0500", "value": 0},
                  "state": {"program": 3, "offset_applied": 0, "over_exp": 0, "bv": 0}}},
        {"session": 1, "time_us": 5000000, "event": "iso_frame",
         "args": {"iso": {"frame": "0x0600", "sensor": "0x04AB"}, "gain": {"digital": 256, "offset": 341}}},
        {"session": 1, "time_us": 5000001, "event": "iso_frame_tone",
         "args": {"record": {"type": 4097, "headroom": 341}, "flags": {"gain_control": 1, "tone": 1, "from_raw": 0}}}]}
    out = [text for _, _, _, text, _ in lines(doc)]
    assert out[0] == "ISO setting 200 -> LOW (one setting written; screen: ShootingMenu: live control (OK))", out[0]
    assert out[1].startswith("exposure calculation, program P: 1/8 s f/2.0, ISO LOW (setting LOW); offset 0.00 stop "
                             "(none), sensor gain row 0, value 0"), out[1]
    assert out[2].startswith("FRAME (captured): ISO 200, sensor gain row 0 (ISO value 0x04AB), offset 1.33 stop, "
                             "digital gain 1.00, tone flag 1, class 1 (Low gain up); this body's headroom 1.33 stop; "
                             "last calculation logged 3.0 s before: 1/8 s f/2.0"), out[2]
    assert frames(doc)[0]["cls"] == 1
    print("selftest: pass")


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    session = int(argv[2]) if len(argv) == 3 and argv[1] == "--session" else None
    doc = json.load(open(argv[0]))
    for m in [e for e in doc["events"] if e.get("marker")]:
        print("MARKER %s: %s" % (m["marker"], {k: v for k, v in m.items() if k != "marker"}))
    for kind, s, t, text, _ in lines(doc, session):
        print("session %d %8.2f s  %s" % (s or 0, t, text))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
