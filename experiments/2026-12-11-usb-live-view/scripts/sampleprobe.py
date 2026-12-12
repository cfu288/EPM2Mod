"""sampleprobe.py OUT: find the movie encoder's own record of each frame (its media samples) while the camera records.

Peek only, plus the two guarded movie-button presses of `camh264.recording` (pressed only once live view runs; the
stop press, the encoder check and the file close always run). Build usb-tools-1 or later. FRAMES-SOURCE.md has the
evidence this tests: every media sample of the AV framework is an object of 0xF4 bytes whose first word is its
class 0x7F02FDA8 and whose word +0x70 is 0x7F02FD84. By the E-M5's layout (Mark One), +0x50 is the frame number,
+0x58 the buffer address, +0x60 the frame's offset in the buffer, +0x64 its byte count (plus 1) and +0x68 is 1 once
the frame is final.

1. Reads the framework heap's descriptor (FUN_7eec5f4a, FUN_7eec6065): a word at 0xA02C02A0, then one 7-word entry
   per block size until a 0 word; the pools lie one after another from 0x6078E6E0. Also the pool table entries of
   ids 89 and 82.
2. Scans the whole heap those entries give (at most 64 MiB; else 16 MiB from 0xA078E6E0), 2 MiB a read with a 20 ms
   pause, for objects of the sample class, and lists for the first few which of their words hold an address in the
   movie work area (uncached or cached view). With none in the heap it scans 0xA0000000-0xA1000000 too.
3. Reads those samples 20 times, 50 ms apart, and the 64 bytes at each sample's data address: a frame starts with an
   access unit delimiter (00 00 00 01 09). Prints each sample's address, data address, length, times, and whether
   its data starts with a delimiter, and how the newest sample moves.
Writes OUT/samples.json with every read.
"""

import json
import struct
import sys
import time
from pathlib import Path

from epm2mod import camh264, camlive, camshell

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
SAMPLE, SECOND = 0x7F02FDA8, 0x7F02FD84
HEAP_WORDS = 0xA02C02A0
AUD = b"\x00\x00\x00\x01\x09"
STEP = camlive.PEEK_MAX


def word(live: camlive.LiveSession, address: int) -> int:
    value: int = struct.unpack("<I", live.peek(address, 4))[0]
    return value


def uncached(address: int) -> int:
    return address + 0x40000000 if 0x40000000 <= address < 0x80000000 else address


def say(text: str) -> None:
    print(text, flush=True)


record: dict = {"reads": []}
shell, close = camshell.open_camera(eject=True)
try:
    live = camlive.LiveSession(shell.wrap)
    say(camlive.start_shooting(live))
    with camh264.recording(shell, live, say=say) as base:
        time.sleep(2)  # frames flow
        # the framework heap (FUN_7eec5f4a): a word "set up" at 0x602C02A0, then one 7-word entry per block size
        # {largest request, blocks, smallest request, largest request, pool, first byte, last byte} until a 0 word;
        # FUN_7eec6065 lays the pools out one after another from 0x6078E6E0
        setup = word(live, HEAP_WORDS)
        entries = []
        for k in range(64):
            entry = [word(live, HEAP_WORDS + 4 + 28 * k + 4 * i) for i in range(7)]
            if entry[0] == 0:
                break
            entries.append(entry)
        pool = {i: (word(live, 0xA05B22DC + 8 * i), word(live, 0xA05B22E0 + 8 * i)) for i in (89, 82)}
        say(f"heap set up {setup}; {len(entries)} block sizes:")
        for e in entries:
            say("  " + " ".join(f"{w:08X}" for w in e))
        say(f"pool 89 {pool[89][0]:08X} {pool[89][1]:08X}; pool 82 {pool[82][0]:08X} {pool[82][1]:08X}")
        record.update(setup=setup, entries=entries, pool=pool, base=base)
        firsts = [uncached(e[5]) for e in entries if 0x40000000 <= e[5] < 0xC0000000]
        lasts = [uncached(e[6]) for e in entries if 0x40000000 <= e[6] < 0xC0000000]
        if firsts and lasts and 0 < max(lasts) - min(firsts) <= 64 << 20:
            lo, hi = min(firsts) & ~3, (max(lasts) + 4) & ~3
        else:
            lo, hi = 0xA078E6E0, 0xA078E6E0 + (16 << 20)  # the heap's start (FUN_7eec6065), 16 MiB
        say(f"scanning 0x{lo:08X}-0x{hi:08X} for objects of class 0x{SAMPLE:08X}")
        found = []
        area = (base, base + 0x1400000)
        objects = 0
        spans = [(lo, hi), (0xA0000000, 0xA1000000)]  # then, if the heap holds none, the first 16 MiB of RAM
        ranges = [at for at in range(lo, hi, STEP)]
        for at in ranges:
            data = live.peek(at, min(STEP, hi - at))
            i = data.find(struct.pack("<I", SAMPLE))
            while 0 <= i <= len(data) - 0xF4:
                if i % 4 == 0 and data[i + 0x70 : i + 0x74] == struct.pack("<I", SECOND):
                    objects += 1
                    words = struct.unpack_from("<61I", data, i)
                    into = [4 * k for k, w in enumerate(words) if area[0] <= uncached(w) < area[1]]
                    if into:
                        found.append(at + i)
                        if len(found) <= 3:
                            say(f"  object {at + i:08X}: words into the work area at +" + ", +".join(f"0x{k:02X}" for k in into))
                i = data.find(struct.pack("<I", SAMPLE), i + 1)
            time.sleep(0.02)
            if at == ranges[-1] and not objects and hi != spans[1][1]:
                lo, hi = spans[1]
                say(f"none in the heap: scanning 0x{lo:08X}-0x{hi:08X}")
                ranges.extend(range(lo, hi, STEP))
        say(f"{objects} objects of the class; {len(found)} hold an address in the work area: "
            + " ".join(f"{a:08X}" for a in found[:80]))
        record["samples"] = found
        for n in range(20):
            now = time.monotonic()
            rows = []
            for a in found:
                f = live.peek(a, 0x70)
                number = struct.unpack_from("<I", f, 0x50)[0]
                buffer, size = uncached(struct.unpack_from("<I", f, 0x58)[0]), struct.unpack_from("<I", f, 0x5C)[0]
                offset, length, final = struct.unpack_from("<iiI", f, 0x60)
                ptr = buffer + offset
                head = live.peek(ptr & ~1, 64) if 0xA0000000 <= ptr < 0xC0000000 - 64 else b""
                rows.append({"sample": a, "number": number, "buffer": buffer, "size": size, "offset": offset,
                             "len": length, "final": final, "ptr": ptr, "aud": head[ptr & 1 :].startswith(AUD)})
            newest = max(rows, key=lambda r: r["number"], default=None)
            if newest:
                say(f"read {n}: newest sample {newest['sample']:08X} number {newest['number']} ptr {newest['ptr']:08X} "
                    f"len {newest['len']} final {newest['final']} aud {newest['aud']}; "
                    f"{sum(r['aud'] for r in rows)} of {len(rows)} start with a delimiter")
            record["reads"].append({"t": now, "rows": rows})
            time.sleep(0.05)
finally:
    close()
    (out / "samples.json").write_text(json.dumps(record, indent=1))
    say(f"wrote {out / 'samples.json'}")
