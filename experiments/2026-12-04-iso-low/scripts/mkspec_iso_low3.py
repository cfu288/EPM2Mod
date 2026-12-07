"""Write the third ISO LOW candidate (experiments/2026-12-04-iso-low/NOTES.md section 10): the spec
data/specs/iso-low-gain.json, its log dictionary data/logdict/events-BUILDID.json and the build description
data/builds/iso-low-3.json.

    uv run python experiments/2026-12-04-iso-low/scripts/mkspec_iso_low3.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

Research code. It runs the main() of mkspec_iso_log.py with other inputs: the spec goes after the specs of
data/builds/iso-low.json and takes the place of iso-low-log (the second candidate's spec). It holds isolow3.s:
  1. ISOOFF: LOW gets ISO 200's sensor value (the offset function 0x7E69553A jumps to it);
  2. SCAL: SensorCalibration's second number follows the digital gain (a call in the stage routine 0x7E562715);
  3. the Debug Log events of the second candidate, with other fields;
and two plain edits that give the EXIF GainControl class its stock values at ISO 200 and above, and None at LOW.
"""

import sys

import mkspec_iso_log as M

SV = M.SV
Q8 = M.Q8
M.NAME, M.SPEC, M.LABEL = "iso-low-3", "iso-low-gain", "2026.12.19"
M.ASM, M.SECTION, M.GEN = "isolow3.s", "section 10", "mkspec_iso_low3.py"
M.SYMBOLS = ("ISOEXP", "EXPREC", "ISOFRM", "ISOSET", "ISOOFF", "SCAL", "LP")
M.AREAS = {
    ".w": (0x7E69E86F, 0x7E69E92A, "the exposure module's debug capture 0x7E69E86F",
           "ISOEXP and EXPREC (iso_exposure, iso_exposure_gain; the entry is the address that exp_cal_still "
           "0x7E693D00 calls at 0x7E693E2E), ISOSET (iso_set), SCAL (SensorCalibration's second number)"),
    ".x": (0x7E69E96F, 0x7E69E9EA, "the debug capture's still printer 0x7E69E96F",
           "ISOFRM (iso_frame, iso_frame_tone), ISOOFF (the sensor ISO value of an ISO below 200)"),
}
M.SITES = dict(M.SITES)
M.SITES[".soff"] = (0x7E69553A, "92f06218cd", "the offset function 0x7E69553A (one caller, exp_cal_still at "
                    "0x7E693E99): its first instructions `mov a0,a2; movhu (a2),d0; exth d0` and the first byte of "
                    "its call -> `jmp ISOOFF`. The 27 bytes after them stay and do not run")
M.SITES[".stag"] = (0x7E562778, "f8ed01c908fcac88e05060fa738a11", "the stage routine 0x7E562715, where it chooses "
                    "SensorCalibration's second number: `btst 1,d1; bne +8; movhu (0x6050E088),d0; movhu "
                    "d0,(4490,a3)` -> `call SCAL; movhu d0,(4490,a3); nop x4`")
M.EDITS = [
    (0x7E710828, "2c0005", "2c0006", "still recording 0x7E7107C9, the base ISO of the GainControl class: `mov "
     "1280,d0` (iso-low, as the E-PL6) -> `mov 1536,d0` (stock): ISO 200 is None and ISO 250 to 400 Low gain up "
     "again"),
    (0x7E71083D, "c9", "c5", "the same routine: `bne` -> `bhi` after `cmp d0,d3` (the frame's ISO number against "
     "200): an ISO number of 200 or less gives class 0 (None), so LOW is None; stock gave LOW class 1"),
]
M.RAMNOTE = M.RAMNOTE.replace("since the last frame or ISO change", "since the last ISO change (a frame sets it to "
                              "2, so one calculation is logged after it)")
M.WHAT = ("; LOW uses the sensor gain of ISO 200 (its RAW is one stop brighter than ISO 200's at the camera's own "
          "exposure, not 1.33 stop), and EXIF GainControl is as on the stock firmware at ISO 200 and above; with "
          "Debug Log On the log records each still exposure, each recorded or developed frame and each change of "
          "the ISO setting with the ISO, the sensor gain and the digital gain it used")
M.DESC = (
    "ISO LOW, third candidate (%s section 10). 1. LOW with ISO 200's sensor gain: the offset function 0x7E69553A "
    "jumps to ISOOFF, which takes off f at ISO 200 and above as stock (f = the headroom offset of 0x7E550957, 341) "
    "and below ISO 200 takes off f - (0x0600 - Sv), or nothing when that is negative; LOW (Sv 0x0500) so gets the "
    "sensor value 0x0600 - f that ISO 200 has, and the stock recording code then gives it the digital gain "
    "2^((f - 256)/256) = 1.26. 2. SCAL: SensorCalibration's second number (context +4490) is 646 x 256 / digital "
    "gain for a frame without the tone flag: 513 at LOW, 646 as stock when the gain is 1.0; with the tone flag 256 "
    "as stock. 3. EXIF GainControl: the base ISO of the class is 200 again and a frame at or below it gets None. "
    "4. The Debug Log events iso_exposure, iso_exposure_gain, iso_frame, iso_frame_tone and iso_set of the second "
    "candidate with the sensor ISO value and f in each pair. %d B of code in segment 1 in place of the exposure "
    "module's debug capture 0x7E69E86F and its still printer 0x7E69E96F, where the second candidate's code ran on "
    "the camera, and a 5-byte jump in the free bytes at 0x7E69ED17; four sites in segment 1 (exp_cal_still calls "
    "the capture's entry already). The build id %s of data/logdict/events-%s.json in the log's block header. With "
    "Debug Log Off no record is written. Needs the specs of data/builds/%s.json before it, and not iso-low-log.")

for ev in M.EVENTS:
    ev["args"], ev["doc"] = {
        "iso_exposure": (
            [{"name": "exposure", "format": "hex", "fields": [
                {"name": "bv", "shift": 0, "bits": 16, "format": "sdec"},
                {"name": "tv", "shift": 16, "bits": 16, "format": "sdec"}]},
             {"name": "iso", "format": "hex", "fields": [
                 {"name": "sensor", "shift": 0, "bits": 16, "format": "hex"},
                 {"name": "used", "shift": 16, "bits": 16, "format": "hex"}]}],
            "The still exposure routine exp_cal_still 0x7E693D00 is done: at a start, a changed setting, a "
            "half-press and a release. Three are logged after a start or an ISO change and one after a recorded "
            "frame. exposure.bv = the metered brightness and exposure.tv = the shutter speed, " + Q8 + " (tv 0x0600 = "
            "1/64 s). iso.used = the ISO the program gives; iso.sensor = the ISO value the sensor "
            "gain is set for: " + SV + ". At ISO 200 and above it is iso.used less the headroom offset f; at LOW "
            "it is 0x0600 less f, ISO 200's value, or 0x0500 when f is under one stop (256). iso_exposure_gain "
            "follows"),
        "iso_exposure_gain": (
            [{"name": "iso", "format": "hex", "fields": [
                {"name": "setting", "shift": 0, "bits": 16, "format": "hex"},
                {"name": "headroom", "shift": 16, "bits": 16, "format": "dec"}]},
             {"name": "state", "format": "hex", "fields": [
                 {"name": "program", "shift": 0, "bits": 8, "format": "dec"},
                 {"name": "over_exp", "shift": 8, "bits": 8, "format": "dec"},
                 {"name": "av", "shift": 16, "bits": 16, "format": "sdec"}]}],
            "The second record of iso_exposure. iso.setting = the ISO setting, 0 = Auto (" + SV + "); "
            "iso.headroom = the headroom offset f, 1/256 EV (0x7E550957). state.program = the exposure program "
            "(3 P, 4 A, 5 S, 6 M); state.over_exp = the routine's result 'over_exp': 2 = the light is over the "
            "range of the shutter speeds and apertures, so the photo is over-exposed (with ISO Auto: the ISO is "
            "at its lowest and cannot go lower); state.av = the aperture " + Q8 + " (0x0400 = f/4)"),
        "iso_frame": (
            [{"name": "frame", "format": "hex", "fields": [
                {"name": "digital", "shift": 0, "bits": 16, "format": "dec"},
                {"name": "iso", "shift": 16, "bits": 16, "format": "hex"}]},
             {"name": "sensor", "format": "hex", "fields": [
                 {"name": "iso", "shift": 0, "bits": 16, "format": "hex"},
                 {"name": "next", "shift": 16, "bits": 16, "format": "hex"}]}],
            "Still recording 0x7E7107C9 has the ISO of a frame: a captured frame, or a RAW that RAW Data Edit "
            "develops (iso_frame_tone says which). frame.iso = the frame's ISO; sensor.iso = the ISO value the "
            "sensor gain was set for (" + SV + "); frame.digital = the digital gain, 256 = 1.0 (322 at LOW: the "
            "sensor has ISO 200's gain, 85/256 EV under LOW's own); sensor.next = the context's next field, "
            "which the record takes along and nothing reads. For a RAW Data Edit frame the values are the ones the RAW carries from its capture (seen "
            "in the emulator). iso_frame_tone follows"),
        "iso_frame_tone": (
            [{"name": "tone", "format": "hex", "fields": [
                {"name": "flag", "shift": 0, "bits": 16, "format": "dec"},
                {"name": "offset", "shift": 16, "bits": 16, "format": "sdec"}]},
             {"name": "record", "format": "hex", "fields": [
                 {"name": "gain_control", "shift": 0, "bits": 8, "format": "dec"},
                 {"name": "from_raw", "shift": 8, "bits": 8, "format": "dec"},
                 {"name": "type", "shift": 16, "bits": 16, "format": "dec"}]}],
            "The second record of iso_frame. tone.flag = the tone flag (1 for ISO 200 or more; the RAW's own "
            "when the frame is from a RAW); tone.offset = the headroom offset taken off before the digital gain "
            "was made, 1/256 EV (f at ISO 200 and above, 0 at LOW). record.gain_control = the frame's class, "
            "which the photo's EXIF GainControl shows: 0 = None (LOW and ISO 200), 1 = Low gain up (up to ISO "
            "400), 2 = High gain up; record.from_raw = 1 when the values come from a RAW; record.type = the "
            "record type (RAW Data Edit: 4099 for the preview and 4111 for the saved JPEG, seen in the emulator)"),
        "iso_set": (ev["args"], ev["doc"].replace(
            "the return address of the function that asked for it: the caller of Set_CameraInfo, or the caller "
            "of its body", "the return address of the body's caller")),
    }[ev["name"]]
    ev.pop("names", None)
    if ev["name"] == "iso_exposure_gain":
        ev["names"] = {"state.program": "exposure_program"}
    if ev["name"] == "iso_set":
        ev["names"] = {"caller": "iso_setter"}
M.SETTERS = {
    0x7E67F896: "one setting written (Set_CameraInfo): live control, Super Control Panel, a menu list",
    0x7E68010D: "a set of settings loaded (the body's caller 0x7E680108): Myset recall, Reset, a change to or from "
    "movie mode",
}

if __name__ == "__main__":
    sys.exit(M.main())
