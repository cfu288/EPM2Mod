#!/usr/bin/env python3
"""Print what the ISO events of a Debug Log say, one line per ISO change, exposure calculation and frame.

    uv run epm2mod log /path/to/EPM2LOG.BIN --json > /path/to/log.json
    uv run python experiments/2026-12-04-iso-low/scripts/read_iso_log.py /path/to/log.json [--session N]

Research code for the builds iso-low-4 (NOTES.md section 12), iso-low-3 (section 10) and iso-low-2 (section 9): it
reads the fields of each dictionary. The events: iso_set, iso_exposure with iso_exposure_gain, iso_frame with
iso_frame_tone, and iso_playback (iso-low-4). After the lines it prints VERDICTS: what the log says about ISO Auto,
movie mode, a power cycle, the playback text, RAW Data Edit of a LOW RAW and lost records, one line each.
A line "LOST" stands where the ring lost records (a burst longer than the ring holds between two flushes).
`frames(doc)` returns the frame lines as records for analyse_iso_frames.py. Self-check: `read_iso_log.py --selftest`.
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
SETTERS = {"0x7E6FEA4B": "one setting written", "0x7E67F896": "one setting written",
           "0x7E68010D": "a set of settings loaded"}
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
    exact = abs(sv - 0x0600 - step * 256 / 3) < 1      # the camera has 0x0655 for 250 and 0x06AA for 320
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


def exposure(a, g):
    """One exposure calculation of either dictionary as tv, av, used, setting, sensor, f, program, over, bv."""
    x, i = a["exposure"], a["iso"]
    if "sensor" in i:                            # iso-low-3
        out = dict(tv=x["tv"], bv=x["bv"], used=num(i["used"]), sensor=num(i["sensor"]))
        if g:
            out.update(setting=num(g["iso"]["setting"]), f=g["iso"]["headroom"], av=g["state"]["av"],
                       program=g["state"]["program"], over=g["state"]["over_exp"])
        return out
    out = dict(tv=x["tv"], av=x["av"], used=num(i["used"]), setting=num(i["setting"]))
    if g:                                        # iso-low-2: no f in these records
        out.update(sensor=num(g["gain"]["sensor_iso"]), program=g["state"]["program"], over=g["state"]["over_exp"],
                   bv=g["state"]["bv"], value=g["gain"]["value"])
    return out


def frame(a, g):
    """One frame of either dictionary as iso, sensor, digital, and with g: offset, tone, cls, from_raw, type, f."""
    if "frame" in a:                             # iso-low-3
        out = dict(iso=num(a["frame"]["iso"]), sensor=num(a["sensor"]["iso"]), digital=a["frame"]["digital"])
        if g:
            r = g["record"]
            out.update(offset=g["tone"]["offset"], tone=g["tone"]["flag"], cls=r["gain_control"],
                       from_raw=r["from_raw"], type=r["type"])
        return out
    out = dict(iso=num(a["iso"]["frame"]), sensor=num(a["iso"]["sensor"]), digital=a["gain"]["digital"],
               offset=a["gain"]["offset"])
    if g:
        f = g["flags"]
        out.update(tone=f["tone"], cls=f["gain_control"], from_raw=f["from_raw"], type=g["record"]["type"],
                   f=g["record"]["headroom"])
    return out


def sensor_text(iso_sv, sensor, f):
    """What the sensor ISO value says about the offset rule, in words."""
    text = "sensor ISO value 0x%04X" % sensor
    if f is None:
        return text + " (%s under the ISO; f not in this log)" % stops(iso_sv - sensor)
    text += ", f = %d (%s)" % (f, stops(f))
    if iso_sv >= 0x05FF:
        return text + (": f taken off" if iso_sv - sensor == f else ": NOT the ISO less f")
    if sensor == 0x0600 - f:
        return text + ": ISO 200's value (0x0600 - f), %d units (%s) under the ISO" % (iso_sv - sensor,
                                                                                       stops(iso_sv - sensor))
    if sensor == iso_sv and f < 0x0600 - iso_sv:
        return text + ": LIMIT, f is under the distance to ISO 200, so nothing is taken off"
    if sensor == iso_sv:
        return text + ": nothing taken off, %s OVER ISO 200's value 0x%04X" % (stops(sensor - 0x0600 + f), 0x0600 - f)
    return text + ": not ISO 200's value 0x%04X" % (0x0600 - f)


def lines(doc, session=None):
    """Yield (kind, session, seconds, text, record) for the ISO events of a decoded log."""
    events = doc["events"]
    screen, calc, fs = {}, {}, {}
    for i, e in enumerate(events):
        if e.get("marker"):
            if e["marker"] == "gap":
                yield "lost", None, 0.0, "LOST: %s records of CPU %s at record %s" % (e.get("lost"), e.get("cpu"), e.get("seq")), {}
            continue
        s, name, a = e.get("session"), e.get("event"), e.get("args", {})
        if session is not None and s != session:
            continue
        t = e.get("time_us", 0) / 1e6
        nxt = events[i + 1] if i + 1 < len(events) else {}
        if name == "boot":
            yield "start", s, t, "the camera starts", {}
        elif name == "gui_state":
            if a["state"] not in LIVE:
                screen[s] = e.get("names", {}).get("state") or a["state"]
        elif name == "iso_set":
            who = SETTERS.get(a["caller"], "caller " + a["caller"])
            yield "set", s, t, "ISO setting %s -> %s (%s; screen: %s)" % (
                iso(a["change"]["old"]), iso(a["change"]["new"]), who, screen.get(s, "live view")), {
                    "new": num(a["change"]["new"])}
        elif name == "iso_playback":
            yield "play", s, t, "playback information shows LOW for a photo with the ISO number %s" % a["iso"], {
                "iso": a["iso"]}
        elif name == "iso_exposure":
            x = exposure(a, nxt.get("args") if nxt.get("event") == "iso_exposure_gain" else None)
            if "f" in x:
                fs[s] = x["f"]
            text = shutter(x["tv"]) + (" " + aperture(x["av"]) if "av" in x else "") + ", ISO " + iso(x["used"])
            if "setting" in x:
                text += " (setting %s)" % iso(x["setting"])
            if "program" in x:
                text = "program %s: %s; %s; bv %.2f%s" % (
                    PROGRAMS.get(x["program"], x["program"]), text, sensor_text(x["used"], x["sensor"], x.get("f")),
                    x["bv"] / 256, "; OVER the range of shutter speed and aperture" if x["over"] == 2 else "")
                if x["setting"] == 0 and x["used"] == 0x0600 and x["over"] == 2:
                    text += " (ISO Auto is at its lowest, 200)"
            calc[s] = (t, x["tv"], x.get("av"))
            yield "calc", s, t, "exposure calculation, " + text, x
        elif name == "iso_frame":
            x = frame(a, nxt.get("args") if nxt.get("event") == "iso_frame_tone" else None)
            f = x.get("f", fs.get(s))
            if x.get("tone") and x.get("offset"):            # the offset this frame had (a RAW carries its own)
                f = x["offset"]
                fs.setdefault(s, f)
            rec = {"session": s, "time_s": t, "iso": iso(x["iso"]), "sv": x["iso"], "sensor": x["sensor"], "f": f,
                   "digital": x["digital"] / 256, "kind": "captured"}
            text = "ISO %s, %s, digital gain %.2f" % (iso(x["iso"]), sensor_text(x["iso"], x["sensor"], f),
                                                      x["digital"] / 256)
            if "tone" in x:
                if x["from_raw"] and x["type"] in TYPES:
                    rec["kind"] = TYPES[x["type"]]
                rec.update(cls=x["cls"], tone=x["tone"], offset=x["offset"])
                text += ", tone flag %d, offset before the digital gain %s, class %s" % (
                    x["tone"], stops(x["offset"]), CLASSES.get(x["cls"], x["cls"]))
            if rec["kind"] == "captured" and s in calc:
                text += "; last calculation logged %.1f s before: %s%s" % (
                    t - calc[s][0], shutter(calc[s][1]), " " + aperture(calc[s][2]) if calc[s][2] is not None else "")
            yield "frame", s, t, "FRAME (%s): %s" % (rec["kind"], text), rec


def verdicts(doc):
    """What the pin needs from the log, one plain line each."""
    recs = list(lines(doc))
    out, auto, movie, plays, lost = [], [], [], [], [r for r in recs if r[0] == "lost"]
    setting, started, kept = {}, set(), []       # per session: the ISO setting last seen; sessions that start at LOW
    for kind, s, _, _, r in recs:
        if kind == "calc" and "setting" in r:
            if r.get("program") == 76:
                movie.append(r)
            elif r["setting"] == 0:
                auto.append(r)
            if s not in started:
                started.add(s)
                if r["setting"] == 0x0500 and setting.get(s - 1) == 0x0500:
                    kept.append(s)
            setting[s] = r["setting"]
        elif kind == "set":
            started.add(s)
            setting[s] = r["new"]
        elif kind == "play":
            plays.append(r["iso"])
    if auto:
        low = min(r["used"] for r in auto)
        out.append("ISO Auto: %s (%d calculations with ISO Auto, the lowest ISO %s; %d at the top of the light range)" % (
            "never under 200" if low >= 0x0600 else "WENT UNDER 200", len(auto), iso(low),
            sum(1 for r in auto if r.get("over") == 2)))
    else:
        out.append("ISO Auto: NOT SEEN (no still exposure calculation with the setting Auto in the log)")
    if movie:
        ok = all(r["setting"] != 0x0500 and r["used"] >= 0x0600 for r in movie)
        out.append("Movie mode: %s (%d calculations in movie mode, settings %s, the lowest ISO %s)" % (
            "LOW is not used" if ok else "LOW IS USED", len(movie), "/".join(sorted({iso(r["setting"]) for r in movie})),
            iso(min(r["used"] for r in movie))))
    else:
        out.append("Movie mode: NOT SEEN (no exposure calculation in movie mode in the log)")
    out.append("Power cycle: %s" % ("LOW is kept: session %s starts with the setting LOW after a session that ended "
                                    "with it" % ", ".join(str(s) for s in kept) if kept else
                                    "NOT SEEN (no session starts with LOW after a session that ended with LOW)"))
    out.append("Playback text: %s" % ("the viewer showed LOW %d times (ISO number %s)" % (
        len(plays), "/".join(str(v) for v in sorted(set(plays)))) if plays else
        "NOT SEEN (no iso_playback record: a LOW photo was not viewed with the overall display and Debug Log On)"))
    edit = [r for kind, _, _, _, r in recs if kind == "frame" and r["kind"] != "captured" and r["iso"] == "LOW"]
    out.append("RAW Data Edit of a LOW RAW: %s" % ("%d records (%s): sensor ISO value %s, digital gain %s, class %s" % (
        len(edit), ", ".join(sorted({r["kind"] for r in edit})), "/".join(sorted({"0x%04X" % r["sensor"] for r in edit})),
        "/".join(sorted({"%.2f" % r["digital"] for r in edit})), "/".join(sorted({str(r.get("cls")) for r in edit})))
        if edit else "NOT SEEN in the log"))
    out.append("Log: %s" % ("no record lost" if not lost else "%d places with LOST records" % len(lost)))
    return out


def frames(doc):
    """The frame records of a decoded log, in the log's order. Two equal records within 1.5 s are one photo."""
    out = []
    for kind, _, _, _, rec in lines(doc):
        if kind != "frame" or rec["kind"] != "captured":
            continue
        last = out[-1] if out else None
        same = last and all(last[k] == rec[k] for k in ("session", "sv", "sensor", "digital"))
        if not (same and rec["time_s"] - last["time_s"] < 0.15):
            out.append(rec)
    return out


def selftest():
    assert [iso(v) for v in (0, 0x500, 0x600, 0x655, 0x6AB, 0x700, 0x755, 0xD00)] == \
        ["AUTO", "LOW", "200", "250", "320", "400", "500", "25600"], [iso(v) for v in (0x655, 0x6AB)]
    assert iso(0x06AA) == "320" and iso(0x0656) == "250"
    assert iso(0x0612).startswith("21") and shutter(768) == "1/8 s" and shutter(1024) == "1/15 s"
    assert shutter(-256) == "2 s" and aperture(512) == "f/2.0" and aperture(435) == "f/1.8"
    assert row(0x04AB) == "row 0" and row(0x0556) == "row 1 + 2/256" and row(0x0600) == "row 3"
    old = {"events": [
        {"session": 1, "time_us": 1000000, "event": "gui_state", "args": {"state": "0x00005705"},
         "names": {"state": "ShootingMenu: live control (OK)"}},
        {"session": 1, "time_us": 2000000, "event": "iso_set",
         "args": {"change": {"old": "0x0600", "new": "0x0500"}, "caller": "0x7E6FEA4B"}},
        {"session": 1, "time_us": 2000100, "event": "iso_exposure",
         "args": {"exposure": {"tv": 768, "av": 512}, "iso": {"used": "0x0500", "setting": "0x0500"}}},
        {"session": 1, "time_us": 2000101, "event": "iso_exposure_gain",
         "args": {"gain": {"sensor_iso": "0x0500", "value": 0},
                  "state": {"program": 3, "offset_applied": 0, "over_exp": 0, "bv": 0}}},
        {"marker": "gap", "cpu": 0, "seq": 9, "lost": 4},
        {"session": 1, "time_us": 5000000, "event": "iso_frame",
         "args": {"iso": {"frame": "0x0600", "sensor": "0x04AB"}, "gain": {"digital": 256, "offset": 341}}},
        {"session": 1, "time_us": 5000001, "event": "iso_frame_tone",
         "args": {"record": {"type": 4097, "headroom": 341}, "flags": {"gain_control": 1, "tone": 1, "from_raw": 1}}}]}
    out = [text for _, _, _, text, _ in lines(old)]
    assert out[0] == "ISO setting 200 -> LOW (one setting written; screen: ShootingMenu: live control (OK))", out[0]
    assert out[1].startswith("exposure calculation, program P: 1/8 s f/2.0, ISO LOW (setting LOW); sensor ISO value "
                             "0x0500 (0.00 stop under the ISO; f not in this log)"), out[1]
    assert out[2] == "LOST: 4 records of CPU 0 at record 9", out[2]
    assert out[3].startswith("FRAME (captured): ISO 200, sensor ISO value 0x04AB, f = 341 (1.33 stop): f taken off, "
                             "digital gain 1.00, tone flag 1, offset before the digital gain 1.33 stop, class 1 (Low "
                             "gain up); last calculation logged 3.0 s before: 1/8 s f/2.0"), out[3]
    assert frames(old)[0]["cls"] == 1
    v = verdicts({"events": old["events"] + [
        {"session": 2, "time_us": 100, "event": "iso_exposure",
         "args": {"exposure": {"tv": 768, "av": 512}, "iso": {"used": "0x0500", "setting": "0x0500"}}},
        {"session": 2, "time_us": 101, "event": "iso_exposure_gain",
         "args": {"gain": {"sensor_iso": "0x0500", "value": 0},
                  "state": {"program": 4, "offset_applied": 0, "over_exp": 0, "bv": 0}}},
        {"session": 2, "time_us": 200, "event": "iso_playback", "args": {"iso": 100, "viewer": 1}}]})
    assert v[0].startswith("ISO Auto: NOT SEEN") and v[1].startswith("Movie mode: NOT SEEN"), v
    assert v[2].startswith("Power cycle: LOW is kept: session 2"), v[2]
    assert v[3] == "Playback text: the viewer showed LOW 1 times (ISO number 100)", v[3]
    assert v[5] == "Log: 1 places with LOST records", v[5]
    new = {"events": [
        {"session": 1, "time_us": 100, "event": "iso_exposure",
         "args": {"exposure": {"bv": 768, "tv": 1536}, "iso": {"sensor": "0x04AB", "used": "0x0500"}}},
        {"session": 1, "time_us": 101, "event": "iso_exposure_gain",
         "args": {"iso": {"setting": "0x0500", "headroom": 341}, "state": {"program": 4, "over_exp": 0, "av": 512}}},
        {"session": 1, "time_us": 5000000, "event": "iso_frame",
         "args": {"frame": {"digital": 322, "iso": "0x0500"}, "sensor": {"iso": "0x04AB", "next": "0x0000"}}},
        {"session": 1, "time_us": 5000001, "event": "iso_frame_tone",
         "args": {"tone": {"flag": 0, "offset": 0}, "record": {"gain_control": 0, "from_raw": 1, "type": 4097}}}]}
    out = [text for _, _, _, text, _ in lines(new)]
    assert out[0] == ("exposure calculation, program A: 1/60 s f/2.0, ISO LOW (setting LOW); sensor ISO value 0x04AB, "
                      "f = 341 (1.33 stop): ISO 200's value (0x0600 - f), 85 units (0.33 stop) under the ISO; bv 3.00"), out[0]
    assert out[1].startswith("FRAME (captured): ISO LOW, sensor ISO value 0x04AB, f = 341 (1.33 stop): ISO 200's "
                             "value (0x0600 - f), 85 units (0.33 stop) under the ISO, digital gain 1.26, tone flag 0, "
                             "offset before the digital gain 0.00 stop, class 0 (EXIF GainControl None)"), out[1]
    assert "LIMIT" in sensor_text(0x0500, 0x0500, 200) and "OVER ISO 200's value" in sensor_text(0x0500, 0x0500, 341)
    print("selftest: pass")


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    session = int(argv[2]) if len(argv) == 3 and argv[1] == "--session" else None
    doc = json.load(open(argv[0]))
    for kind, s, t, text, _ in lines(doc, session):
        print(text if kind == "lost" else "session %d %8.2f s  %s" % (s or 0, t, text))
    if session is None:
        print("\nVERDICTS")
        for v in verdicts(doc):
            print("  " + v)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
