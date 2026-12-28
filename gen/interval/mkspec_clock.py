"""Write the spec interval-clock, its log dictionary and the build webcam-18: fix-reset-basic-1 with interval-clock
last and card-runner-end-7 in place of card-runner-end-6.

    uv run python gen/interval/mkspec_clock.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

A start with Time Lapse Settings stored On and the clock not set is a normal start, with the row Off (clock.s). The
hook is the first call of Olympus's wake handler 0x7ECDFC0F in segment 3. CLK is in a string pool of segment 1 that
nothing reads (tools/space-ledger/candidates.tsv). Only that call enters it, so it may call segment 3
(docs/dev/load-order.md, section 2). gen/card-runner/mkspec_end.py --any-mode writes card-runner-end-7 first.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "interval-clock", "fix-reset-basic-1", "webcam-18", "2027.03.09"
END_OLD, END_NEW = "data/specs/card-runner-end-6.json", "data/specs/card-runner-end-7.json"
SITE, SITE_OLD = 0x7ECDFC1F, "ddf234ffff0004"    # the wake handler's `call 0x7ECD3111,[],4`
LO, END = 0x7E799818, 0x7E799A10                 # free in the pool 0x7E79944E-0x7E79A16B (tools/freespace.py area)
FLUSH = (0x7EBF2BE4, 0x7EBF2DF8)
TARGETS = {"BOOTCHK": 0x7ECD3111,                # checkBootServiceSubAppMdlJudgeBootService
           "LAPSE_ON": 0x7ECD2D50, "CLOCK_OK": 0x7ECD5E61,   # isDateSetupInfoJugde
           "CANCEL": 0x7ECD2E04,                 # excuteCancelIntervalForBoot
           "GETSET": 0x7E67F822}
EVENT = {"id": 1029, "name": "iv_no_clock", "level": "info",
         "doc": "A start with Time Lapse Settings On and the clock not set: the setting went Off, and the camera starts "
         "normally in its shooting mode. mode = setting 43 (3 to 6: P, A, S, M)",
         "args": [{"name": "mode", "format": "dec"}, {"name": "zero", "format": "dec"}]}
SHOWN_DOC = ("After cmd_end and its flush: the runner pressed MENU until still-shooting or movie live view (presses), opened "
             "the mode screen, pressed RIGHT until SETUP and walked to Setup Menu, Firmware. No walk when presses is 8 (no "
             "live view) or 9 (the mode screen did not open or did not reach SETUP). Before card-runner-end-7 the walk was "
             "for P, A, S and M only, and 9 was another shooting mode. state = the GUI state at the end. A second flush "
             "follows")


def main():
    """Write the spec, its log dictionary and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")) as fh:
        desc = json.load(fh)
    assert desc["specs"].count(END_OLD) == 1
    desc["specs"] = [END_NEW if s == END_OLD else s for s in desc["specs"]]
    blk = C.image(desc["specs"])[0]
    stock = C.image([])[0]
    o = C.Ops(blk)
    assert o.get(SITE, 7).hex() == SITE_OLD == stock[SITE - C.BASE:SITE - C.BASE + 7].hex(), o.get(SITE, 7).hex()
    old_id, bid = C.extend_dictionary(
        desc["specs"], [EVENT],
        lambda old, prev: "The dictionary of data/builds/%s.json: the events of data/logdict/events-%s.json (%s), "
        "iv_no_clock of data/specs/%s.json and cmd_shown's text for data/specs/card-runner-end-7.json. Written by "
        "gen/interval/mkspec_clock.py." % (BUILD, old, prev, NAME),
        NAME, "interval", {"cmd_shown": {"doc": SHOWN_DOC, "spec": "card-runner-end-7"}})
    with open(os.path.join(HERE, "clock.s")) as fh:
        asm = fh.read() % {"event": EVENT["id"]}
    _, section = C.link_asm(work, "clock", asm, [(".text", LO), (".site", SITE)], LO,
                            dict(TARGETS, log_put=C.find_log_put(o)).items())
    code, hook = section(".text"), section(".site")
    assert LO + len(code) <= END, "clock.s does not fit: %d B" % len(code)
    assert o.get(LO, len(code)) == stock[LO - C.BASE:LO - C.BASE + len(code)], "the pool is in use there"
    assert len(hook) == 7 and hook[5:] == bytes.fromhex(SITE_OLD)[5:], hook.hex()
    o.add(LO, code, "CLK, %d B in a string pool of segment 1 that nothing reads, entered only from the wake handler in "
          "segment 3: with setting 482 On and the clock not set, excuteCancelIntervalForBoot 0x%08X and iv_no_clock; "
          "then the call it replaces" % (len(code), TARGETS["CANCEL"]))
    o.add(SITE, hook, "the GUI's wake handler 0x7ECDFC0F, its first call: checkBootService 0x%08X -> CLK 0x%08X, which "
          "ends with that call" % (TARGETS["BOOTCHK"], LO))
    C.patch_build_id(o, blk, old_id, bid, FLUSH)
    C.spec(NAME, "A start with Time Lapse Settings (482) stored On and the clock not set is a normal start in the "
           "stored shooting mode, with the row Off. The GUI's wake handler 0x7ECDFC0F first calls CLK, which makes "
           "Olympus's own checks of 482 and of the clock (0x%08X, 0x%08X) and then Olympus's own cancel for a start "
           "(0x%08X); with a clock it changes nothing. %d B in segment 1 at 0x%08X; iv_no_clock (%d); the build id %s "
           "of data/logdict/events-%s.json in the log's block header (gen/interval/clock.s). Needs the specs of "
           "data/builds/%s.json before it."
           % (TARGETS["LAPSE_ON"], TARGETS["CLOCK_OK"], TARGETS["CANCEL"], len(code), LO, EVENT["id"], bid.hex(),
              bid.hex(), BUILD), o.ops, _build_id=bid.hex())
    desc["what"] = desc["what"].replace(desc["label"], LABEL).replace("(%s)" % END_OLD, "(%s)" % END_NEW) + (
        "; the Firmware screen opens at the end of a run of Run Custom Script in every shooting mode, and the camera "
        "stays in its mode (%s); a start with Time Lapse Settings stored On and the clock not set is a normal start in "
        "my shooting mode with the row Off, and with Debug Log On the log records it (data/specs/%s.json)" % (END_NEW, NAME))
    desc["specs"].append("data/specs/%s.json" % NAME)
    desc["label"] = LABEL
    C.write_build(BUILD, desc)  # menu_differs and boot_differs stay: no menu or boot change
    print("code %d B at %#x" % (len(code), LO))


if __name__ == "__main__":
    main()
