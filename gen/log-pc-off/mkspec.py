"""Keep the Debug Log off the card after a USB session: the spec log-pc-off and the build myset-panel-10.

    uv run python gen/log-pc-off/mkspec.py

With Debug Log On, log-menu-4's T_GUI starts the flush task (USRTEST_B, which appends to EPM2LOG.BIN) when the GUI
enters a menu, playback or power-off state. After a USB Storage session (GUI states 0x6xxx) the camera's view of the
card is the one it read before the computer changed the card, so the flush at power-off wrote into the computer's
new files: it damaged the exFAT volume twice on 2026-12-09/10. Stock firmware never writes at that moment.

This spec makes the switch byte LOGON (0 not read, 1 On, 2 Off) take a fourth value, 3: set when the GUI enters a
0x6xxx state with the log On. With 3, T_GUI neither reads the row again nor writes gui_state records nor starts a
flush, for the rest of the session; log_put still fills the RAM ring (it returns only for 2). Two hooks in T_GUI,
each 8 bytes in place: the state test before the flush (at the `cmp 2 / beq / cmp 3 / bne` after `lsr 4`) and the
menu test before the row is read again. The two routines sit in the free run 0x7E79952C-0x7E799A10 of the string
pool that console-restore already uses for code (late code: only T_GUI, in segment 2, enters them).
The build myset-panel-10 is myset-panel-9 with this spec last.
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "lss-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
from mkspec import Ops, image, spec  # noqa: E402  (gen/lss-menu)

NAME, BASE_BUILD, BUILD, LABEL = "log-pc-off", "myset-panel-9", "myset-panel-10", "2027.01.19"
TC = os.path.join(ROOT, "build", "toolchain", "bin", "mn10300-elf-")
LOGON = 0xBE4FD042
SITE_FLUSH, OLD_FLUSH = 0x7EBF270E, bytes.fromhex("a002c806a003c939")   # cmp 2,d0 / beq / cmp 3,d0 / bne 9f
SITE_MENU, OLD_MENU = 0x7EBF266A, bytes.fromhex("8cf8c408a057c938")     # mov d3,d0 / lsr 8,d0 / cmp 0x57,d0 / bne 3f
FLUSH_GO, NO_FLUSH = 0x7EBF2716, 0x7EBF274D                             # T_GUI: the busy tests, label 9
READ_ROW, SKIP_ROW = 0x7EBF2672, 0x7EBF26A8                             # T_GUI: label 1, label 3
CODE = 0x7E799530

SRC = """
    .text
P_FLUSH:                         # d0 = new GUI state >> 12
    cmp 2,d0                     # 0x2xxx power off, sleep: flush (unless a USB session set LOGON 3 before)
    beq 1f
    cmp 3,d0                     # 0x3xxx playback: flush
    beq 1f
    cmp 6,d0                     # 0x6xxx USB: no card writes for the rest of the session
    bne 2f
    mov 3,d0
    movbu d0,(%(logon)#x)
2:  jmp NO_FLUSH
1:  jmp FLUSH_GO
P_MENU:                          # LOGON is 1 or 2 or 3; d3 = new GUI state
    movbu (%(logon)#x),d0
    cmp 3,d0                     # after a USB session the row is not read again: the log stays off the card
    beq 2f
    mov d3,d0
    lsr 8,d0
    cmp 0x57,d0
    bne 2f
    jmp READ_ROW
2:  jmp SKIP_ROW
""" % dict(logon=LOGON)
# Every jump target is a linker symbol: a numeric target would be assembled unrelocated (gen/artbkt-names/bktname.s).
TARGETS = dict(NO_FLUSH=NO_FLUSH, FLUSH_GO=FLUSH_GO, READ_ROW=READ_ROW, SKIP_ROW=SKIP_ROW)


def assemble(src, addr, ext=TARGETS):
    """Return (bytes, symbols) of `src` linked at `addr`."""
    with tempfile.TemporaryDirectory() as tmp:
        s, o, e, b = (os.path.join(tmp, n) for n in ("a.s", "a.o", "a.elf", "a.bin"))
        open(s, "w").write(src)
        subprocess.run([TC + "as", "-o", o, s], check=True)
        subprocess.run([TC + "ld", "-Ttext=%#x" % addr, "-e", "0", *("--defsym=%s=%#x" % kv for kv in ext.items()), "-o", e, o], check=True)
        subprocess.run([TC + "objcopy", "-O", "binary", "-j", ".text", e, b], check=True)
        syms = {}
        for line in subprocess.run([TC + "nm", e], check=True, capture_output=True, text=True).stdout.split("\n"):
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)
        return open(b, "rb").read(), syms


def jump(site, target):
    """An 8-byte site: a 32-bit jmp to `target`, then nops."""
    code, _ = assemble("    .text\n    jmp TARGET\n", site, {"TARGET": target})
    assert code[0] == 0xDC and len(code) == 5, code.hex()
    return code + b"\xcb" * 3


def main():
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    ops = Ops(*image(desc["specs"]))
    assert ops.get(SITE_FLUSH, 8) == OLD_FLUSH and ops.get(SITE_MENU, 8) == OLD_MENU, "T_GUI is not log-menu-4's"
    code, syms = assemble(SRC, CODE)
    ops.add(CODE, code, "code: P_FLUSH and P_MENU (%d B), late code entered only from T_GUI (segment 2): a 0x6xxx GUI "
            "state sets LOGON 3; with 3 no flush and no new read of the row for the rest of the session" % len(code))
    ops.add(SITE_FLUSH, jump(SITE_FLUSH, syms["P_FLUSH"]), "T_GUI, the state test before the flush: jmp P_FLUSH")
    ops.add(SITE_MENU, jump(SITE_MENU, syms["P_MENU"]), "T_GUI, the menu test before the row is read again: jmp P_MENU")
    spec(NAME, "Debug Log: after the GUI has been in a USB state (0x6xxx) in this session, no flush to the card and no "
         "new read of the row until the next start; records stay in the RAM ring. Two 8-byte jumps in log-menu-4's "
         "T_GUI and %d B of code in console-restore's string pool. Needs the specs of data/builds/%s.json before it. "
         "See gen/log-pc-off/mkspec.py." % (len(code), BASE_BUILD), ops.ops)
    desc = dict(desc)
    desc["what"] = desc["what"].replace(BASE_BUILD, BUILD).replace(desc["label"], LABEL)
    desc["what"] += "; with Debug Log On the log is not written to the card after a USB session until the next start (data/specs/%s.json)" % NAME
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    for key in ("sha256", "camera_tested", "menu_differs"):
        desc.pop(key, None)
    # log-pc-off changes no menu; the menus differ from myset-panel-6 (main's pin) by panel-8's and panel-9's changes
    chain = [json.load(open(os.path.join(ROOT, "data", "builds", b + ".json")))["menu_differs"]
             for b in ("myset-panel-8", "myset-panel-9")]
    desc["menu_differs"] = {"base": chain[0]["base"], "screens": chain[0]["screens"] + chain[1]["screens"]}
    out = os.path.join(ROOT, "data", "builds", BUILD + ".json")
    # the test record is written by `epm2mod build pin`; keep it (a changed build no longer matches its sha256)
    if os.path.exists(out):
        with open(out) as fh:
            old = json.load(fh)
        record = {key: old[key] for key in ("sha256", "camera_tested") if key in old}
        at = list(desc).index("specs") + 1
        desc = dict(list(desc.items())[:at] + list(record.items()) + list(desc.items())[at:])
    with open(out, "w") as fh:
        json.dump(desc, fh, indent=1)
        fh.write("\n")
    print("wrote data/builds/%s.json, code %d B at %#x" % (BUILD, len(code), CODE))


if __name__ == "__main__":
    main()
