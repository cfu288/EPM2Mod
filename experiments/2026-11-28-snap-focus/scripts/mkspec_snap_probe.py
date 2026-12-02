"""Write data/specs/snap-probe-3.json: the third camera probe of Snap Focus (experiments/2026-11-28-snap-focus/design.md).

    uv run python experiments/2026-11-28-snap-focus/scripts/mkspec_snap_probe.py WORKDIR [LISTING.txt]
    WORKDIR  scratch folder for the assembler files (outside the repository)

A delta on data/builds/light-box-dial.json: every `expect` is a byte string of that build. Three parts:
  1. The Fn function MF: its handler word in the Fn dispatcher's hash table (slot 6 of 0x7EED5254, code 88) points at
     T_SNAP. T_SNAP does what the stock stub 0x7ECD7B18 does (the MF toggle 0x7ECD8F7D) and then, when the lens
     answers lens_info_get(0), sends a LENS_FOCUS_MODE_DST_ABS request of 1000 mm with the async lens call 0x7E531C9F,
     on a 104-byte request from the lens message pool, as the lens shell's `lens focus 3 1000` does (0x7E525A26).
     Its callback CB logs the reply and frees the request.
  2. A text label on the live-view panel (the method of experiments/2026-11-17-osd-info, osd-battery): the raw
     obj_dst, the focal length and three candidates for the set aperture as "D%d L%d A%d B%d F%d", set at each
     refresh of the panel (NOTES.md, "Probe 3").
  3. Events snap_fn, snap_done, snap_obj, snap_av and snap_id (data/logdict/events.json) through log-menu-3's log_put
     and log_chg; the build id of the dictionary goes into log-menu-3's flush task.
Code and data in the free run 0x7EBB2D18-0x7EBB2FEC (segment 2); hooks in segment 3; calls into segment 1 and the
kernel range.
"""

import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen", "log-menu"))
sys.path.insert(0, os.path.join(ROOT, "cli", "src"))
import mkspec_log as L  # noqa: E402
from epm2mod.container import parse  # noqa: E402
from epm2mod.spec import BytesOp, load_spec  # noqa: E402

SPEC = "snap-probe-3"
EVENT_SPEC = "snap-probe"  # the events keep the spec name of probe 1
BUILD = "light-box-dial"  # the pinned build this spec is a delta on
BASE = L.BASE
AREA = (
    0x7EBB2D18,
    0x7EBB2FEC,
)  # segment 2, free after raw-edit-art-bkt-3 and light-box-dial (tools/freespace.py area 0x7EBB2D18)
FLUSH = (
    0x7EBF2BE4,
    0x7EBF2DF8,
)  # log-menu-3's flush task: the two words of the build id
OLD_ID = "afe27672d672fc95"  # data/specs/log-menu-3.json
EVENTS = [
    "snap_av",
    "snap_done",
    "snap_fn",
    "snap_id",
    "snap_lens",
    "snap_obj",
]  # snap_lens: probe 2 only
SNAP_MM = 1000  # the probe's distance

FN_SLOT = 0x7EED5288  # handler word of slot 6 {code 88 - 21, handler} of the Fn dispatcher's table 0x7EED5254
FN_STUB = 0x7ECD7B18  # stock handler: mov a3,a1; mov a2,a0; call 0x7ECD8F7D,[a2],8; ret [d2,d3,a2,a3],24
LABEL_RECT = (8, 8, 420, 32)  # x, y, w, h on the 720 x 480 screen

ASM = r"""
.equ OBJDST, 0x604f6588      # lens state +12: obj_dst, u32 (mm, -1 = infinity)
.equ AVEFF,  0x604f658c      # lens state +16: av_effect, u16
.equ FOCAL,  0x60503968      # focal_length_official.current, u32 (dump 0x7E538B0C)
.equ G_OBJ,  PST+104         # gate of snap_obj {u32 last arg0, u8 budget}; PST+104..119 free in this build
.equ G_AV,   PST+112         # gate of snap_av
.equ G_ID,   PST+120         # gate of snap_id (PST+120..127, the end of the 128-byte block)
.equ LENSID, 0x604f67b0      # lens state + 564: the 6-byte lens ID, byte 0 = maker (pana-ring-survey NOTES 3.5)
.equ LENSCAP, 0x604f67ac     # lens capability word (pana-ring-survey findings/epm2map.md)
.equ GFNUM,  0x602b6098      # the GUI's shooting condition: Fnumber, u16 (copied by 0x7ED100EA, printed as Fnumber)
.equ GFOC,   0x602b61bc      # the GUI's shooting condition: focalLength, u16
.equ LENSW,  0x604f67dc      # LENS_INFO_CHARACTER (lens state + 560) + 48: focal_length_w, u16 (dump 0x7E526A4E)
.section .sn,"ax"

# The MF entry of the Fn dispatcher 0x7ECD7A61 jumps here (jmp (a0)) in that function's frame, as to the stock stub.
T_SNAP:
    mov a3,a1
    mov a2,a0
    call 0x7ecd8f7d,[a2],8       # the stock MF toggle (isMFsetting / startMFsetting / endMFsetting)
    call SNAP,[d2,d3,a2,a3],32
    ret [d2,d3,a2,a3],24         # as the stock stub

SNAP:                            # frame: (0,sp) the return slot of the calls made here
    clr d0
    call 0x7e51fd09,[d2],8       # lens_info_get(0): the lens state, or 0 when no lens answers
    mov a0,d3
    mov 0xc021,d0                # the focus mode in use
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12   # prm_get
    extbu d0
    mov d0,d2
    mov 0x5021,d0                # AF Mode > Still Picture
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12
    extbu d0
    asl 8,d0
    or d0,d2
    cmp 0,d3
    beq 8f                       # no lens: nothing to drive
    or 0x10000,d2
    mov 104,d0
    call 0x7e533ab3,[d2,d3,a2],16    # a request from the lens message pool, as the lens shell's
    cmp 0,a0
    beq 8f
    mov a0,a2
    mov CB,d0
    mov d0,(a2)                  # +0 the callback (non-zero: the async completion 0x7E531CFD calls it)
    clr d0
    mov d0,(4,a2)
    mov d0,(52,a2)               # +52 the reply's distance (written by the completion)
    mov 3,d0
    movhu d0,(8,a2)              # +8 LENS_FOCUS_MODE_DST_ABS
    mov %(snap_mm)d,d0
    mov d0,(12,a2)               # +12 the distance in mm (0x7E531C9F divides it by 5)
    mov a2,a0
    call 0x7e531c9f,[a2,a3],12   # build the lens message and post it to the lens task
    or 0x20000,d2
8:  mov (OBJDST),d1
    mov d2,a0
    mov %(snap_fn)d,d0
    call log_put,[],0            # keeps every register
    ret [d2,d3,a2,a3],32

# The request's callback, called (calls) by the async completion 0x7E531CFD on the lens task: a0 = the request,
# d0 = the status. Frame as the lens shell's callback 0x7E525ABA, which also frees the request.
CB:
    movm [d2,a2,a3],(sp)
    add -4,sp
    mov a0,a3
    exthu d0
    mov d0,a0                    # arg1: status
    mov (52,a3),d1               # arg0: the distance of the reply
    mov %(snap_done)d,d0
    call log_put,[],0
    call OBJARGS,[],4
    mov %(snap_obj)d,d0
    call log_put,[],0
    mov a3,a0
    call 0x7e533b84,[d2,a2],12   # free the request
    ret [d2,a2,a3],16

OBJARGS:                         # d1 = obj_dst, a0 = av_effect | focal << 16
    mov (FOCAL),d0
    asl 16,d0
    movhu (AVEFF),d1
    or d1,d0
    mov d0,a0
    mov (OBJDST),d1
    ret [],4

# The label: the end of the live-view panel's two refresh functions, in place of their last call (osd-info NOTES 4).
T_INIT:                          # end of the first refresh 0x7ED60A95: the panel is in d2
    mov d2,a2
T_UPD:                           # end of the data-update refresh 0x7ED60F27: the panel is in a2
    add -112,sp                  # (4) format, (8..24) five values, (28..107) text, (108) the replaced call's result
    call 0x7ecede74,[],8         # the replaced call
    mov d0,(108,sp)
    mov (792,a2),a3              # child slot 0: the label
    cmp 0,a3
    beq 9f
    mov (1076,a2),a0             # child 71, the shutter speed: the label is visible when it is
    mov (a0),a1
    mov (80,a1),a1
    calls (a1)                   # isVisible
    mov d0,d3
    exth d3
    cmp 0,d3
    beq 8f
    call OBJARGS,[],4
    mov G_OBJ,a1
    mov %(snap_obj)d,d0
    call log_chg,[],0            # a record when obj_dst changed since the last one
    mov d1,(8,sp)                # D: obj_dst
    movhu (GFOC),d0              # L: the GUI's focalLength (17 on the 17 mm, probe 2)
    mov d0,(12,sp)
    mov 3001,d0                  # A: setting 3001, the now_value of OlyHfwLowApiWrap::getFnumberLimit 0x7E975296
    call 0x7e67f822,[],4
    exthu d0
    mov d0,(16,sp)
    mov 3000,d0                  # B: setting 3000, its neighbour
    call 0x7e67f822,[],4
    exthu d0
    mov d0,(20,sp)
    movhu (GFNUM),d0             # F: the GUI's Fnumber (follows the half-press, probe 2)
    mov d0,(24,sp)
    mov (12,sp),d1
    asl 16,d1
    mov (16,sp),d0
    or d0,d1                     # arg0: A | L << 16
    mov (24,sp),d0
    asl 16,d0
    mov (20,sp),d2
    or d2,d0
    mov d0,a0                    # arg1: B | F << 16
    mov G_AV,a1
    mov %(snap_av)d,d0
    call log_chg,[],0            # a record when A or L changed: the first refresh, each aperture and each lens
    mov (LENSID),d1              # arg0: lens ID bytes 0-3
    movhu (LENSID+4),d0
    movhu (LENSCAP),d2
    asl 16,d2
    or d2,d0
    mov d0,a0                    # arg1: lens ID bytes 4-5 | capability << 16
    mov G_ID,a1
    mov %(snap_id)d,d0
    call log_chg,[],0            # a record at the first refresh after a start and at each lens change
    mov FMT,d0
    mov d0,(4,sp)
    mov sp,a0
    add 28,a0
    call 0x7ed37429,[d2,d3,a2,a3],116    # wide-character sprintf(a0 = text, (4,sp) = format, ...)
    mov sp,a1
    add 28,a1
    mov a3,a0
    call 0x7ed2d510,[d2,d3,a2,a3],24     # setText(label, text)
8:  mov a3,a0
    mov d3,d0
    call 0x7edc1851,[d2,d3,a2],16        # setVisible(label, d0)
9:  mov (108,sp),d0
    ret [],120

    .balign 4
RES:                             # resource record of the label, 92 bytes: the stock label record 0x7EF674D0 (id 201
    .short 0x8010, 211           # of this panel) with a new id, rectangle pointer and alignment, as osd-battery's
    .long RECT
    .short 9, 0
    .long ZERO8
    .long 2                      # layer 2, as the other information items
    .long 0, 0x16, 0x0f, 0x0f    # no text id, text style 22, 15, 15
    .long 0x100                  # alignment: left
    .long 0, 0, 1, 0xffff, 7, 1, 0, 0, 0, 100, 1, 0, 0
RECT:                            # two rectangles, as every stock record has
    .short %(x)d, %(y)d, %(w)d, %(h)d
    .short %(x)d, %(y)d, %(w)d, %(h)d
ZERO8:
    .long 0, 0
FMT:                             # L"D%%d L%%d A%%d B%%d F%%d"
    .short 'D', '%%', 'd', 32, 'L', '%%', 'd', 32, 'A', '%%', 'd', 32, 'B', '%%', 'd', 32, 'F', '%%', 'd', 0
"""

# (address, stock bytes, the replacement, note)
CALLS = [
    (
        0x7ED60F1D,
        "dd57cff8ff0008",
        "call T_INIT,[],8",
        "live-view panel (class 0x600A), end of the first refresh 0x7ED60A95: `call 0x7ecede74,[],8` -> "
        "`call T_INIT,[],8`",
    ),
    (
        0x7ED61377,
        "ddfdcaf8ff0008",
        "call T_UPD,[],8",
        "live-view panel, end of the data-update refresh 0x7ED60F27: `call 0x7ecede74,[],8` -> `call T_UPD,[],8`",
    ),
]
DATA = [  # (address, stock bytes, new bytes or a symbol, note)
    (
        0x7ED60A45,
        "8f01",
        "8f00",
        "panel builder 0x7ED60A3E: `mov 1,d3` -> `mov 0,d3`: the child loop starts at index 0",
    ),
    (
        0x7ED60A4F,
        "8a04",
        "8a00",
        "panel builder: `mov 4,d2` -> `mov 0,d2`: table offset of index 0",
    ),
    (
        0x7E8E8ED4,
        "00000000",
        "RES",
        "initial value of the RAM word 0x602B8A14, index 0 of the live-view panel's table of widget resources (a zero "
        "word the stock loop never reads) -> the label's record RES",
    ),
    (
        FN_SLOT,
        struct.pack("<I", FN_STUB).hex(),
        "T_SNAP",
        "Fn dispatcher 0x7ECD7A61, hash table 0x7EED5254 slot 6 {67 = code 88 (MF) - 21, handler}: the handler "
        "0x7ECD7B18 -> T_SNAP",
    ),
]


def base_image(work):
    """Block 0 of the pinned build, written to WORK/block0_0100.bin."""
    specs = json.load(open(os.path.join(ROOT, "data", "builds", BUILD + ".json")))[
        "specs"
    ]
    blk = bytearray(
        parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload
    )
    for s in specs:
        for o in load_spec(Path(ROOT, s)).ops:
            if isinstance(o, BytesOp) and o.block == 0:
                assert bytes(blk[o.offset : o.offset + len(o.expect)]) == o.expect, s
                blk[o.offset : o.offset + len(o.new)] = o.new
    path = os.path.join(work, "block0_0100.bin")
    open(path, "wb").write(blk)
    return bytes(blk)


def main():
    """Assemble the code, check every site, write the spec."""
    work = sys.argv[1]
    listing = sys.argv[2] if len(sys.argv) > 2 else None
    os.makedirs(work, exist_ok=True)
    blk = base_image(work)
    get = lambda a, n: blk[a - BASE : a - BASE + n]  # noqa: E731
    stock = parse(open(os.path.join(ROOT, L.STOCK), "rb").read()).blocks[0].payload
    d = json.load(open(os.path.join(ROOT, "data/logdict/events.json")))
    ids = {e["name"]: e["id"] for e in d["events"] if e["spec"] == EVENT_SPEC}
    assert sorted(ids) == EVENTS, ids
    bid = L.build_id(d["events"])
    # log_chg, log_cnt, log_put of log-menu-3: three entries `movm [d2,d3,a2,a3],(sp)` / `mov psw,d2` at the start of
    # its kernel run; log_put is followed by the switch `movbu (LOGON),d3` (as experiments/2026-11-22-pana-aperture-ring)
    lo = 0x7E4C9514
    head = bytes.fromhex("cff0f2e6")
    at = [lo + i for i in range(0x40) if get(lo + i, 4) == head]
    assert (
        len(at) == 3
        and at[0] == lo
        and get(at[2] + 4, 6) == bytes.fromhex("fcab42d04fbe")
    ), at

    x, y, w, h = LABEL_RECT
    asm = L.SYMS + ASM % dict(ids, snap_mm=SNAP_MM, x=x, y=y, w=w, h=h)
    args = ["--defsym=log_chg=%#x" % at[0], "--defsym=log_put=%#x" % at[2]]
    targets = sorted(set(re.findall(r"call\s+0x([0-9a-f]{8})", asm)))
    args += ["--defsym=s_%s=0x%s" % (t, t) for t in targets]
    asm = re.sub(r"(call\s+)0x([0-9a-f]{8})", r"\1s_\2", asm)
    for addr, _, text, _ in CALLS:
        asm += '\n.section .s%x,"ax"\n    %s\n' % (addr, text)
        args.append("--section-start=.s%x=%#x" % (addr, addr))
    args.append("--section-start=.sn=%#x" % AREA[0])
    s, o, e, sb = (os.path.join(work, "snap." + k) for k in ("s", "o", "elf", "bin"))
    open(s, "w").write(asm)
    L.run(L.BIN + "/mn10300-elf-as", "-o", o, s)
    L.run(L.BIN + "/mn10300-elf-ld", *args, "-e", "%#x" % AREA[0], "-o", e, o)

    def sect(name):
        L.run(L.BIN + "/mn10300-elf-objcopy", "-O", "binary", "-j", name, e, sb)
        return open(sb, "rb").read()

    syms = {}
    for line in L.run(L.BIN + "/mn10300-elf-nm", e).splitlines():
        a, _, n = line.split()
        syms[n] = int(a, 16)
    ops = []

    def op(addr, new, note, expect=None):
        old = get(addr, len(new))
        assert expect is None or old == expect, "0x%X: the base has %s, expected %s" % (
            addr,
            old.hex(),
            expect.hex(),
        )
        assert old != new, note
        ops.append(
            {
                "type": "bytes",
                "block": 0,
                "offset": "0x%X" % (addr - BASE),
                "expect": old.hex(),
                "new": new.hex(),
                "_addr": "0x%08X" % addr,
                "_note": note,
            }
        )

    code = sect(".sn")
    a, hi = AREA
    assert a + len(code) <= hi, "%d B, %d free" % (len(code), hi - a)
    assert get(a, hi - a) == stock[a - BASE : hi - BASE], "the area is in use"
    if code[-1] == get(a + len(code) - 1, 1)[0]:
        code += b"\xcb"  # the free-space ledger counts only changed bytes: end on a nop
    op(
        a,
        code,
        "new code and data, segment 2: T_SNAP, SNAP, CB, OBJARGS, T_INIT, T_UPD, RES, RECT, FMT (%d B)"
        % len(code),
    )
    for addr, old, _, note in CALLS:
        op(addr, sect(".s%x" % addr), note, bytes.fromhex(old))
    for addr, old, new, note in DATA:
        val = struct.pack("<I", syms[new]) if new in syms else bytes.fromhex(new)
        op(addr, val, note, bytes.fromhex(old))
    old = bytes.fromhex(OLD_ID)
    assert bid != old
    for half in (
        0,
        4,
    ):  # the two `mov imm32,d0` of the flush task that hold the build id
        word = b"\xfc\xcc" + old[half : half + 4]
        i = blk.find(word)
        assert (
            i >= 0 and blk.find(word, i + 1) < 0 and FLUSH[0] <= BASE + i < FLUSH[1]
        ), half
        op(
            BASE + i + 2,
            bid[half : half + 4],
            "flush task, block header: build id bytes %d-%d %s -> %s (data/logdict/events.json)"
            % (half, half + 3, old[half : half + 4].hex(), bid[half : half + 4].hex()),
        )
    print(
        "code and data: %d B at 0x%X-0x%X, %d B free after"
        % (len(code), a, a + len(code), hi - a - len(code))
    )
    out = os.path.join(ROOT, "data", "specs", SPEC + ".json")
    json.dump(
        {
            "name": SPEC,
            "description": "Third camera probe of Snap Focus. The Fn function MF (slot 6 of the Fn dispatcher's "
            "table 0x7EED5254) runs the stock MF toggle and then, when the lens answers, sends "
            "LENS_FOCUS_MODE_DST_ABS %d mm through the async lens call 0x7E531C9F; events snap_fn (before), "
            "snap_done and snap_obj (the reply, from the request's callback). A text label at the top left of the "
            "live-view panel shows D = obj_dst (0x604F6588), L = the GUI's focalLength (0x602B61BC) and three "
            "candidates for the set aperture: A = setting 3001 and B = setting 3000 of the setting getter 0x7E67F822, "
            "F = the GUI's Fnumber (0x602B6098); set at each refresh of the panel. Events: snap_obj when obj_dst "
            "changes, snap_av when A or L changes, snap_id (the lens ID 0x604F67B0 and capability word 0x604F67AC) "
            "when the lens changes; gates at 0x7E4FD0A8, 0x7E4FD0B0 and 0x7E4FD0B8. Needs the specs of "
            "data/builds/light-box-dial.json before it: every expect is a byte string of that build. It puts the "
            "build id %s of data/logdict/events.json into the block header. Probe builds only. See "
            "experiments/2026-11-28-snap-focus/NOTES.md." % (SNAP_MM, bid.hex()),
            "base": L.STOCK,
            "base_sha256": hashlib.sha256(
                open(os.path.join(ROOT, L.STOCK), "rb").read()
            ).hexdigest(),
            "status": "candidate: emulator-checked, not flashed",
            "_delta_on": "data/builds/light-box-dial.json",
            "_build_id": bid.hex(),
            "_ram": "24 bytes at 0x7E4FD0A8 (uncached 0xBE4FD0A8, PST+104..127): the gates of snap_obj, snap_av and snap_id in "
            "the log's state block, cleared at every start by log-menu-3's T_BOOT; a 104-byte request per Fn press from the lens "
            "message pool (0x7E533AB3), freed by its callback; child slot 0 of the live-view panel object holds the "
            "label",
            "_symbols": {
                k: "0x%08X" % v
                for k, v in sorted(syms.items())
                if k
                in (
                    "T_SNAP",
                    "SNAP",
                    "CB",
                    "OBJARGS",
                    "T_INIT",
                    "T_UPD",
                    "RES",
                    "RECT",
                    "FMT",
                )
            },
            "ops": ops,
        },
        open(out, "w"),
        indent=1,
    )
    open(out, "a").write("\n")
    print("wrote", os.path.relpath(out, ROOT), len(ops), "ops; build id", bid.hex())
    if listing:
        txt = L.run(L.BIN + "/mn10300-elf-objdump", "-d", "-j", ".sn", e)
        open(listing, "w").write(re.sub(r"/[^\s:]*snap\.elf", "snap.elf", txt))


if __name__ == "__main__":
    main()
