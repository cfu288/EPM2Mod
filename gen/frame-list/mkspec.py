"""A list of the frames the movie encoder finished, so the webcam reader cuts every frame at its exact size: the spec
frame-list and the build usb-lcd-frames (experiments/2026-12-19-wrap-count/NOTES.md section 3, on branch
exp/wrap-count).

    uv run python gen/frame-list/mkspec.py WORKDIR
    WORKDIR  scratch folder for the assembler files (outside the repository)

The Video Encode handler (0x7EEA89BA, segment 3) stores each finished frame's offset and byte count in the frame's
sample with `call 0x7EE9FCDE,[],0` at 0x7EEA8CAD. The camera clears that count before the reader can cut a frame at
a ring wrap (wrap-count notes section 1). The call goes to F_LIST instead: it does the leaf's three stores, then adds
{address, bytes, 90 kHz timestamp, frame number} to a 32-entry list written through the uncached mirror, so a USB
read sees it at once. The frame number goes last, then the count. F_LIST uses d0, d1, a0, a1 and a2, which the handler
reloads after the call, and returns 0 in d0 as the leaf does. The handler runs only while a movie records, so the
list costs about 30 instructions a frame in every recording and nothing otherwise. The code is in segment 3 (never
loaded on the update path), the list in the RAM gap after the card runner's RAM; nothing goes into segment 1. No Debug
Log event: 30 a second would flood the rings, and the count word is the state to read. The build usb-lcd-frames is
usb-lcd with this spec last.
"""

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gen"))
import common as C  # noqa: E402

NAME, BASE_BUILD, BUILD, LABEL = "frame-list", "usb-lcd", "usb-lcd-frames", "2027.02.22"
NOTES = "experiments/2026-12-19-wrap-count/NOTES.md"
SITE = 0x7EEA8CAD                         # the Video Encode handler: `call 0x7EE9FCDE,[],0` (dd 31 70 ff ff 00 00)
LEAF = 0x7EE9FCDE                         # mov d0,(96,a0); mov d1,(100,a0); mov 1,d0; mov d0,(104,a0); clr d0; retf
# reclaim-space row 6 in segment 3 (tools/freespace.py area 0x7EE3CBF2), after usb-lcd's L_GUI (0x7EE3CC98-0x7EE3CD62),
# which may grow to 0x7EE3CE00. Segment 3 is never loaded on the update path: a mistake is recovered by a card update.
CODE, CODE_END = 0x7EE3CE00, 0x7EE3CEA4
# the list: the RAM gap 0x7E4C9800-0x7E4FE000 (docs/dev/load-order.md, RAM), after the card runner's 0x7E4F6800-
# 0x7E4F7198 and before the log's rings at 0x7E4F9000; nothing else in the build uses it
LIST, ENTRIES, MAGIC = 0x7E4F7200, 32, 0x54534C46   # "FLST" in memory
LIST_END = LIST + 8 + 16 * ENTRIES

SRC = """
    .equ LIST_U, %(list)#x
    .equ MAGIC, %(magic)#x
    .text
# F_LIST: from the Video Encode handler, in place of its leaf: a0 = the frame's sample, d0 = the frame's offset in the
# sample's buffer (+88), d1 = its byte count. Uses d0, d1, a0, a1 and a2; returns d0 = 0, as the leaf.
F_LIST:
    mov d0,(96,a0)               # the leaf's stores: offset, count, final
    mov d1,(100,a0)
    mov 1,d0
    mov d0,(104,a0)
    mov LIST_U,a1
    mov (a1),d0
    cmp MAGIC,d0
    beq 1f
    clr d0                       # no list yet: RAM is not cleared at start (camera 047: the 0x5A5A5A5A fill), so
    mov d0,(4,a1)                # the count starts at 0, then the magic word, the host's sign that the build has it
    mov MAGIC,d0
    mov d0,(a1)
1:  mov (4,a1),d1                # count: frames added so far
    mov d1,d0
    and %(mask)d,d0
    asl 4,d0
    add d0,a1                    # a1 + 8: entry count %% 32
    mov (88,a0),d0               # address: the buffer + the offset
    mov (96,a0),a2
    add a2,d0
    mov d0,(8,a1)
    mov (100,a0),d0              # bytes
    mov d0,(12,a1)
    mov (24,a0),d0               # timestamp, 90 kHz
    mov d0,(16,a1)
    mov (80,a0),d0               # frame number, last: the entry is complete
    mov d0,(20,a1)
    inc d1
    mov LIST_U,a1
    mov d1,(4,a1)                # then the count
    clr d0
    retf [],0
""" % dict(list=LIST + 0x40000000, magic=MAGIC, mask=ENTRIES - 1)


def main():
    """Write the spec and the build description."""
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    desc = json.load(open(os.path.join(ROOT, "data", "builds", BASE_BUILD + ".json")))
    blk, _ = C.image(desc["specs"])
    o = C.Ops(blk)
    stock = C.image([])[0]
    site = o.get(SITE, 7)
    assert site == bytes.fromhex("dd3170ffff0000"), "the handler's call is not the stock one: %s" % site.hex()
    assert (SITE + struct.unpack("<i", site[1:5])[0]) & 0xFFFFFFFF == LEAF
    assert o.get(LEAF, 15) == bytes.fromhex("f81060f8146480 01f81068 00de0000".replace(" ", ""))
    assert o.get(CODE, CODE_END - CODE) == stock[CODE - C.BASE:CODE_END - C.BASE], "the code area is in use"
    syms, section = C.link_asm(work, "flist", SRC, [(".text", CODE)], CODE)
    code = section(".text")
    assert CODE + len(code) <= CODE_END, "F_LIST does not fit: %d B" % len(code)
    o.add(CODE, code, "F_LIST (%d B in segment 3, reclaim-space row 6, entered only from the Video Encode handler in "
          "segment 3): the leaf 0x%08X's three stores, then the frame's {address, bytes, timestamp, number} at entry "
          "count %% %d of the list 0x%08X (uncached), then count + 1; returns 0" % (len(code), LEAF, ENTRIES, LIST))
    _, site_section = C.link_asm(work, "site", "    .text\n    call F_LIST,[],0\n", [(".text", SITE)], SITE,
                                 [("F_LIST", syms["F_LIST"])])
    call = site_section(".text")
    assert len(call) == 7 and call[0] == 0xDD and call[5:] == site[5:], call.hex()
    o.add(SITE + 1, call[1:5], "the Video Encode handler's `call 0x%08X,[],0` -> `call F_LIST 0x%08X,[],0` (the "
          "displacement)" % (LEAF, syms["F_LIST"]))
    C.spec(NAME, "A list of the frames the movie encoder finished: the Video Encode handler's call of its leaf 0x%08X "
           "at 0x%08X goes to F_LIST (%d B in segment 3 at 0x%08X), which does the leaf's stores and adds {address, "
           "bytes, 90 kHz timestamp, frame number} to a %d-entry list at 0x%08X-0x%08X (uncached alias 0x%08X: magic "
           "0x%08X, count, then the entries; the count starts at 0 where the magic word is missing; entry = count %% %d, "
           "number written last, then the count), so a USB "
           "reader cuts each frame at its exact size (%s). Runs once a frame while a movie records; nothing in "
           "segment 1." % (LEAF, SITE, len(code), CODE, ENTRIES, LIST, LIST_END, LIST + 0x40000000, MAGIC, ENTRIES,
                           NOTES), o.ops,
           _ram="0x%08X-0x%08X (uncached 0x%08X): the frame list, 8 B of header and %d entries of 16 B; not cleared "
           "at start" % (LIST, LIST_END, LIST + 0x40000000, ENTRIES))
    desc = dict(desc)
    desc["what"] = desc["what"].replace(desc["label"], LABEL)
    desc["what"] += ("; while a movie records, the camera keeps a list of the last %d finished frames (address, size, "
                     "time, number) in RAM, so the webcam cuts every frame at its exact size (data/specs/%s.json)"
                     % (ENTRIES, NAME))
    desc["specs"] = desc["specs"] + ["data/specs/%s.json" % NAME]
    desc["label"] = LABEL
    desc["no_stabilizer"] = {k: v for k, v in desc["no_stabilizer"].items() if k != "sha256"}
    C.write_build(BUILD, desc)  # menu_differs stays: the list changes no menu screen
    print("code %d B at %#x, list %#x-%#x" % (len(code), CODE, LIST, LIST_END))


if __name__ == "__main__":
    main()
