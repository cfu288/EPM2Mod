# The movie encoder's own record of each frame (2026-12-11)

The owner asked for the encoder's own record of where each frame lives, so the computer no longer has to guess the write position by comparing memory. Nothing was built, flashed, or sent to a camera for this note. Labels: **V** verified in the v1.6 firmware (from the decompilation `~/opt/ghidra-projects/epm2-v1.6-block0-full.c` of experiments/2026-12-01-ghidra, or the raw bytes), **V doc** from an earlier note, **I** inferred, **U** unknown.

## 1. Findings

| What | Evidence | Label |
|---|---|---|
| The AV framework keeps one 0xF4-byte (244-byte) media sample object per buffer. An allocator method, `FUN_7ee9ee69`, allocates `n` of them via `new[]` (`FUN_7ee8ff04(n * 0xF4 + 4)`, constructor `FUN_7ee9efa3`), stores the array at allocator +0x98 and the count at +0x9C, and adds a pointer for each sample to the list at *(allocator +0x18). | decompile; the method sits in the vtable at 0x7F02FD7C | V |
| A sample's class word (+0x00) is 0x7F02FDA8 and its second interface (+0x70) is 0x7F02FD84. The base class (vtable 0x7F02FE30, `FUN_7ee9fc18`) zeroes +0x54 through +0x6C. | constructor bytes at 0x7EE9EFA3-0x7EE9EFDB | V |
| Fields: `FUN_7ee9fc78` sets the buffer fields (+0x54, +0x58, +0x5C); `FUN_7ee9fcde` stores +0x60, +0x64, and writes 1 to +0x68; `FUN_7ee9fcb8` reads them back when +0x68 is set. | decompile | V |
| Field meanings, based on the E-M5: Mark One found the same 244-byte objects on the E-M5 (60 of them, `new[]` at 0x7e5269a5). Its leaf function stores the frame's offset at +96 (0x60), its byte count at +100 (0x64, equal to the count plus 1, rounded to the buffer alignment), and 1 at +104 (0x68); the buffer address is at +88 (0x58, uncached 0xA52B...) and the frame number is at +80 (0x50). On the E-PM2, `FUN_7ee9fcde` writes to those exact offsets (+0x60, +0x64, +0x68). | Mark One NOTES.md at 877e926f, "Exact frame boundaries"; decompile | V doc (E-M5); I (that the E-PM2 fields mean the same) |
| Where a frame is finalized on the E-PM2: `FUN_7eea89ba`, located in the video plug-in code next to 0x7EEA85B2, calls the leaf at 0x7EEA8CAD (`dd` call to 0x7EE9FCDE) after filling in a 76-byte record (+0xB8) and the frame's flags (+0x80). This corresponds to Mark One's call at 0x7e5307b9. | call scan of block 0; decompile | V (the call); I (that it is the video frame's) |
| Samples are written through the CPU cache: on the E-M5, uncached reads (which `peek` performs) saw an entry 300-430 ms late about once every 60 frames, and a size could change afterwards. | Mark One NOTES.md | V doc (E-M5); U (E-PM2) |
| Samples live on the framework's heap (`FUN_7eec5f4a`, descriptor words at 0x602C02A0-0x602C02C0); their run-time addresses are not fixed in the firmware. | decompile | V (heap); U (addresses) |
| The movie writer never sees individual frames: `[QT_FILE] stream_write` (`FUN_7e6d6f07`) receives a byte count in a command (+0xC) and writes chunks using `fileif_fwrite` at 0x7E5C5339. | decompile | V |
| The work area's address is passed to the middleware once, when recording starts, inside a parameter block: 0xA075357C (id 89 address), 0xA0753580 (its size), 0xA0753584 (id 90), and 0xA0753588 (id 99), sent with `FUN_7e6eeca6` as message 0x1101. | `FUN_7e6ee4a2`, decompile line 727893 | V |

No search was done for a hardware write-pointer register, because reading the encoder's MMIO with `peek` can cause side effects (U).

## 2. The camera probe (one short run, peek only)

Run `scripts/sampleprobe.py OUT` through the cable helper on usb-tools-1 or later, with a card in the camera:

1. Start live view, verify that the pages are changing, and press the movie button (`camh264.recording`: never presses before live view is running, and always runs the stop press, encoder check, and file close).
2. Read the heap descriptor at 0xA02C02A0-0xA02C02CC and the pool table entries for ids 89 and 82.
3. Scan the heap (up to 48 MiB, reading 2 MiB at a time with a 20 ms pause) for words matching 0x7F02FDA8 with 0x7F02FD84 at +0x70, keeping only objects whose +0x58 field points into the work area.
4. Read those objects 20 times, 50 ms apart, along with the 64 bytes at buffer + offset for each one.

The layout is confirmed if roughly 60 objects are found, each object's buffer + offset starts with `00 00 00 01 09`, frame numbers increment by one per frame, and byte counts match the distance to the next frame (plus 1). Cache lag is measured whenever the newest finalized sample trails the newest frame in the ring.

## 3. The reader that would use it

- Once: locate the sample array (via the scan above, or through the allocator pointer once known), totaling 60 × 0xF4 = 14,640 bytes.
- Each poll: perform a single peek of the array; select finalized samples (+0x68 = 1) with frame numbers higher than the last one taken, in numerical order; read exactly byte count − 1 bytes from buffer + offset for each. No memory comparison or resync is needed; a gap in frame numbers indicates dropped frames, and the decoder simply waits for the next IDR.
- Open question (U): cache lag. If the E-PM2 lags like the E-M5 (300-430 ms once every 60 frames), this reader will stall the video at those intervals, just as Mark One observed. Mark One solved this by adding a small firmware hook at the leaf call to copy each finalized frame's (address, count) into a separate uncached list. On the E-PM2, that hook would go at 0x7EEA8CAD in segment 3 (by recoverability rank, segment 3 comes before segment 1). Nothing has been built yet: the probe will first show whether the lag occurs here.

## 4. The camera run samp2 (2026-12-11, `sampleprobe.py` at 0d786299)

The heap held 87 objects of the sample class in its pools from 0xA07BA500 on; every one has an address in the work
area at +0x54 and +0x58. One read of all 87 took about 3.8 s (two peeks an object), so one read mixes frames of
about 120 frame times.

| What | Evidence | Label |
|---|---|---|
| 60 video samples in a row, 0xF4 apart, from 0xA07E3144: their +0x5C is 0xBF440 (the encoder's placeholder size, as on the E-M5); 25 audio samples from 0xA07E7144 have 0x1E00, at 0xA5611B80 on; two others 0x100000 | samples.json, every read | V camera |
| +0x50 is the frame number; frame n is in sample (n − 1) mod 60; in each read the 60 numbers are 60 numbers in a row | samples.json | V camera |
| +0x58 is where the frame starts (uncached view, in the ring from 0xA52B2400); +0x54 holds the same kind of address | in reads 1, 2, 13, 15, 16 all 60 starts begin with `00 00 00 01 09`; frames start where the one before ends | V camera |
| +0x60 to +0x68 are cleared when the movie writer gives a sample back; while a frame is in flight +0x64 holds its byte count + 1 and +0x68 is 1 (seen 0-4 times a read, values 29,428-241,628) | samples.json; `FUN_7ee9fc9c` clears them, `FUN_7ee9fcde` sets them | V camera, V code |
| The ring holds fewer frames than there are samples: the oldest samples point at overwritten bytes (the reads where 7-53 of 60 begin with a delimiter were slow reads) | samples.json | V camera; I (the cause) |
| The probe's "number rose by 120 a read" is the read's length (3.8 s × 30 fps), not a clock | timing of the reads | V |
| Cache lag: not measured (one read took 3.8 s) | | U |

The reader (`camh264.Samples`, used by `camera live --source h264` and livecheck): finds the 60 samples once in the
heap (`find_samples`, about 1 MB), then each poll reads them in one peek (14,640 bytes); frame n is complete once
frame n + 1 has a sample; it runs to the next frame's start, or at a ring wrap for its byte count − 1 (or, when the
sample was already given back, at most twice a recent frame size: the decoder ignores what follows the last slice).
Frames that lie one after another come in one more peek. A frame that no longer starts with a delimiter was
overwritten and is counted as missed. Tests: `cli/tests/test_camh264.py` `SampleTests`, with the heap and object
addresses of this run (`cli/tests/data/camera-samples.json`) and the camera's peek cost (20 ms + 1 ms per 11 KB):
30 fps, gaps under 100 ms, no frame missed.
