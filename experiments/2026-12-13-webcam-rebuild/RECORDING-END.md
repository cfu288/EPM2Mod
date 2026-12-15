# Why a card-writes-off recording stops on its own, and how to eliminate restarts (desk research, 2026-12-13)

Question: with usb-tools-6's card writes turned off, the camera once stopped a direct-start recording on its own at around 780 s. Because of this, `camwebcam` restarts the recording every 600 s, creating a gap of over 2 s. Which condition triggered that stop, and what can a build change so restarts are no longer needed? Nothing described here was run on the camera or in the emulator, and no build was created.

Labels: **V** verified from firmware bytes (`tools/disasm.py`, `build/map/`, v1.6 stock) or a named camera run, **I** inferred, **U** unknown. Memory regions match ENCODER-NO-CARD.md (feat/usb-live-view): segment 1 0x7E4FE000-0x7E881000, segment 2 0x7E8F5800-0x7ECB1000, segment 3 0x7ECCB800-0x7F034000, and overlay B 0x7F080000-0x7F0EB800. MOVREC's context is at 0x605B1D1C (returned by 0x7E6ED536); "ctx+N" denotes an offset within it.

## 1. The camera runs

| Run (all usb-tools-5, writes off, 1080p30, MTP, 2026-12-12) | Start | Result | Label |
|---|---|---|---|
| run1000 (Mac `~/usb-live/run1000.log`) | `mov exec 1` (direct, MOV_TASK) at 04:16:10 | "the recording stopped by itself (GUI state 0x5300)" at 04:29:15, 785 s after start; 23,408 frames encoded (781 s at 29.97 fps). The stop words were not read. Restarting failed: MOV_TASK remained in state 6 | V camera (session transcript) |
| plain 1000 s session (07:01 UTC) | movie key through the GUI ("its movie writes nothing to the card") | 1000 s, 29,982 frames encoded, no stop | V camera |
| run1100 (camera log usb-tools-5) | `mov exec 1`, restart at 600 s | 1119 s, 2,331 writes skipped, no stop | V camera |

Because each skipped write has its own size (d2), the skip count alone does not tell us the total bytes: the 2-minute stage1check skipped 451 writes, which at 1 MiB each would exceed the encoder's 24 Mb/s cap (0x7EEA33CB) (V arithmetic). The recorder's byte total does track the exact bytes (section 2, row C).

## 2. Every condition that stops a recording on its own

| # | Condition | Where | What it counts, and whether skipped writes count | Fits 785 s? | Label |
|---|---|---|---|---|---|
| A | Frame limit (RECMOVIE_TIME_LIMIT 0x04070026, cause byte 0x602ADFF4 = 5) | Check 0x7E6EE006 (seg 1), called every frame: triggers when flag 0x605B1FA2 = 1, count ctx+96 (0x605B1D7C) >= 30, and limit ctx+40 (0x605B1D44) <= count - 15. The count increments by 1 at 0x7E6EEA90, right after each frame is posted to the encoder (cmd 0x1105) | Video frames; no byte count. The limit is fixed at start (0x7E6EDE08): min(1740 s cap, 4 GiB term (8388608 - 832) / (4883 + 375) = 1595 s, free-space time) x 30 = 47,850 (read on the camera) | No: fires at frame 47,865 (1597 s) | V |
| B | Free space | 0x7E5B38BC, called once at start to calculate row A's limit; `isMediaFreeMovie` 0x7EA924A7 (seg 2) blocks a start | Card clusters at start only. With writes off, free space never changes (camera: free bytes stayed unchanged in every run) | No | V |
| C | Recorder byte and write totals | `stream_write` 0x7E6D6F07 (seg 1): after the writer returns, ctx+440 (0x605B1ED4) += the requested size and ctx+128 (0x605B1D9C) += 1 (0x7E6D6F41-0x7E6D6F56 and 0x7E6D707D-0x7E6D708A) | Bytes and writes, including skipped ones: these instructions sit outside the usb-tools rewrite at 0x7E6D70C2-0x7E6D7104. They are read only at the end: 0x7E6EE37D (close or cancel), 0x7E6F10B0 and 0x7E6F110A (record-end size for IMDF 51), and 0x7E6F12B3 (AVI header). Nothing compares them against a limit during recording | No (not a limit) | V |
| D | Write error (RECMOVIE_ERROR 0x04070028, code 0xFF02) | The writer's short-write check (usb-tools preserves the post) | With writes off, the writer returns d2, so this check cannot trigger | No | V |
| E | AVSCA error or overflow (RECMOVIE_BUFFER_LIMIT 0x04070027) | QT callback 0x7E6D8900 (seg 1): errors 0x80000001-0x8000000C post 0x1001-0x100C and set stop word 0x60730810 = 1; INF_OVERFLOW 0x11D posts 0x2001 and sets it too. In MOVREC's table 0x7E80F054, 0x1001-0x100C go to 0x7E6EED69 (cause 3, then 500 ms), 0x1004 (ERR_SEVERE) goes to 0x7E6EED41 (cause 3 and a CPU lock), and 0x2001 goes to 0x7E6EED7D (cause 4); all post 0x04070027 | Library state in seg 3. Overflow comes from framework events 0x0B210004/5 (table 0x7F031C60) | Possible | V path; U whether it fired |
| F | Library stops itself (RSLT_STOP 0x104: stop word = 1, posts 4) | Raised inside the AV library (seg 3) | U what triggers the stop | Possible | V callback; U trigger |
| G | Muxer's own limits, set at init (0x7E6D822C-0x7E6D82FD, seg 1) | Block 0x60730694: ulUpper 0 (0x607306A0), ulLower 0xFFFFFFFF (0x607306A4), ulEndCutTime 500, ulWriteSize 1 MiB (0x607306B0), a second 0xFFFFFFFF (0x607306B4, name U), and ulMaxRecTime 1,800,000 (0x607306D4, set at 0x7E6D82EF) | The muxer counts the bytes it passes to the sink, so skipped writes count (I). No reader of ulLower or ulMaxRecTime was found (see also 06-bitrate-and-limit.md) | 4 GiB: no, even at top rate that takes 1561 s. 1,800,000 ms = 1800 s: no | V values; U sites |
| H | 2^31 bytes (a signed 32-bit offset or size somewhere in the muxer, sink, or QT layer) | No such check was found. The sink (AFile Sink 0x7EEA2C5A-0x7EEA2FD6) passes offsets and sizes through unchecked. QT_FILE's get-position 0x7E6D7325 queries the real FILE* (call 0x7E5C5530), so with writes off it returns the real position, which stays near 0 while the muxer's own count grows | 2^31 bytes at the encoder's top rate (HRD 20.48 Mb/s + 1.536 Mb/s audio = 22.0 Mb/s) is 780 s; run1000 encoded 781 s | Yes, if the encoder ran at its top rate throughout | V numbers and the sink code; I the rate; U the site |
| I | Sensor temperature | CCD temperature task 0x7E45DBB5 (kernel, runs every 10 s, thresholds lock/warn/attn1); app states CAMERA_TEMP_SAFE/WARNING/LOCK (0x7E9A2670, seg 2); app event 0x040C0001 becomes 0x01000102 when the temperature state is 4 (0x7E96DB39) | Heat, not bytes | Possible | V strings and code; U whether LOCK ends a movie |
| J | Muxer messages that only print | REC_FILESIZE 0x11A (from event 0x0B230001, raised once at 0x7EEAC14D in the MP4 muxer 0x7EEABC59), DIV_FILESIZE 0x11B, CODESIZE_OVER, BITRATE_OVER, and EOS; event 0x0B230008 becomes 0x122, which the callback ignores | Print, then return | Not by themselves | V |

**Most likely: H, the muxer reaching 2^31 bytes counted from the faked writes (I, weak).** It is the only condition whose timing matches: 2^31 bytes at the top rate takes 780 s, and the stop happened after 781 s of frames. Rows A, B, C, D, and G (4 GiB and 1800 s) are ruled out by byte counts or timing. Counting against H: the movie-key session on the same build ran for 1000 s with writes off without stopping, and a stock recording crosses 2 GiB on its way to the 4 GiB limit (I, from the 4 GiB term in row A). For H to hold, it would need a check that only triggers when the file stays empty—such as the stale position in row H—or that 1000 s session's scene must have encoded at a lower bitrate (U). E, F, and I remain open. A single camera run that reads the words listed in section 4 will settle it.

Eliminating restarts requires handling every later limit as well: A at 1597 s, and G if the muxer enforces it (4 GiB of faked bytes at 1561 s at the top rate, or 1800 s).

## 3. What a usb-tools build can change, ranked by what a mistake costs

Overlay B is late-loaded and never sits on the update path. usb-tools-6 nearly fills its tail: 888 of 892 B (0x7F0EB484-0x7F0EB800, the only overlay-B area in the ledger, NEEDS-DECISION). Its segment 2 space is also full: 657 of 658 B at 0x7EBF2280 and 13 of 19 B at 0x7ECB0FED (V, spec ops). The ledger has about 494 B free, scattered in small pieces, in the shared segment 2 area 0x7EBF1090-0x7EBF3BAD, plus 12 B in 0x7ECB0888-0x7ECB1000 (`tools/freespace.py area`). Segment 3 contains only USABLE-DATA areas, such as 0x7EE541B3-0x7EE548B1 (1790 B) (V, `docs/reference/code-space-map.tsv`).

| Rank | Change | Region and bytes | Fixes | If it is wrong | Space | Label |
|---|---|---|---|---|---|---|
| 1 | **Probe, no build:** one direct-start run with the planned restart disabled, reading the words in section 4 | Host only (`camwebcam` SEGMENT set above 1600 s for the run) | Identifies the 785 s cause | Nothing on the camera | None | design |
| 2 | **Hold the frame limit in RAM from the host:** after each start, once frames arrive, write 0xFFFFFFFF to 0xA05B1D44 (ctx+40). The check at 0x7E6EE05B will then never trigger (`cmp d0,d1; bhi`, unsigned). Alternatively, write 0 to the byte at 0x605B1FA2, which is read only by 0x7E6EDFAA (elapsed counters) and 0x7E6EE045 | No flash. The tool that writes it is stock `file memload` (an allow.json target `movrec-limit`, 0x605B1D44, 4 bytes), but `data/cam/script-deny.json` on rebuild/camera-foundation denies memload ("copies a card file to any RAM address"), so this requires the owner's decision | A (1597 s) | Power off and on | None | V test and words; I that a write after the start is not undone (ctx+40 is written only at the start) |
| 3 | **The same hold from overlay B:** a new `live` parameter (for example 0x400) that writes 0xFFFFFFFF to 0xA05B1D44 while `writes_off` is non-zero, and returns 0x201D otherwise; the host sends it after each start | Overlay B, inside `live` (usb.s around line 169). About 16 B (I) | A | Card update | 4 B free in the tail: free about 16 B by moving code to segment 2's free pieces (U which) | design |
| 4 | **The 785 s cause, if it is H, E, or F:** the patch site is in the AV library (seg 3) and has not been found yet | Segment 3; a hook there may jump to segment 2 if hookcheck permits that load order (U) | The 785 s stop | Card update | U until the site is known | U |
| 5 | **The muxer's ulMaxRecTime**, only if the probe shows a stop near 1800 s: change 0x7E6D82EF `fc cc 40 77 1b 00` (1,800,000) to `fc cc 00 dd 6d 00` (7,200,000, the stock VGA value) | Segment 1 immediate; adds no jump, so hookcheck sees no new transfer | G (1800 s) | Card update. Affects every movie: the value likely sizes the moov reserve (06-bitrate-and-limit.md risk 7) | 0 B | V bytes; I effect |
| 6 | **The muxer's 4 GiB file size (ulUpper/ulLower)** | Segment 1 (0x7E6D8243 `clr d0`); a normal recording must keep the 4 GiB limit (a FAT32 file cannot exceed it), so the change must be gated on `writes_off`. That requires code, and segment 1 has no space (EMPTY-MOV.md), so it would go in the kernel range as a last resort | G (4 GiB of faked bytes) | Can break the update start | Kernel, last resort | design |

Not needed: modifying the writes-off writer. Row C's totals are not a limit, and a write returning less than d2 posts RECMOVIE_ERROR (V). Out of scope, for EMPTY-MOV.md: the end path at 0x7E6EE37D cancels the file (0x7E6F2272, 0x7E6F285E) when ctx+440 is 0 or ctx+128 < 2. Skipped writes keep both above those thresholds (I that this path serves MOV).

## 4. The smallest check for each

The lab cannot record (no live view; ENCODER-NO-CARD.md section 5), so it cannot exercise the muxer or reach 785 s.

| Check | What it proves | How |
|---|---|---|
| Camera probe P1 (no flash, usb-tools-6 Disable IBIS as flashed) | The 785 s cause | One `mov exec 1` run with writes off and the planned restart disabled, running until the recording stops or 1700 s. Every 5 s, peek 0xA05B1ED4 (bytes, row C), 0xA05B1D7C (frames), 0xA05B1D44 (limit), and `writes_off`. At the stop, read `STOP_WORDS` (cause byte 0xA02ADFF4: 3 error, 4 overflow, 5 time limit; stop word 0xA0730810; MOVREC function and state), MOV_TASK's two words, and the GUI state. Interpretation: bytes near 2,147,483,648 with cause 3/4 or stop word 1 indicates H; cause 4 with bytes well below 2^31 indicates an overflow (E); stop word 1 with neither cause indicates F (RSLT_STOP); no stop until 1597 s followed by cause 5 means the 785 s stop did not recur. If the factory `ccd_temp all-st` is in allow.json, its state at the stop settles I; otherwise, adding it is a host-only change |
| Lab E1 | Ranks 2 and 3: the hold prevents the time limit | Boot lab, called the same way writeslab calls the writer: set 0x605B1FA2 = 1, 0x605B1D7C = 47,865, and 0x605B1D44 = 47,850, call 0x7E6EE006, and expect cause byte 5 and the post 0x04070026. Then set 0x605B1D44 = 0xFFFFFFFF (or the flag to 0) and verify there is no post and the cause byte is unchanged |
| Lab E2 | Section 2 row E: which callback codes stop recording | Call 0x7E6D8900 with d0 = 0x104, 0x11A, 0x11B, 0x11D, 0x80000001, and 0x80000004. Read 0x60730810 and the code passed to 0x7E6D4E6C each time |
| Lab E3 | Rank 3 build | writeslab-style: run `live 0x400` with writes on and off, then peek 0xA05B1D44; then run `emulator/hookcheck.py`, `emulator/boot-test`, and `emulator/update-path-test` on the build, plus `tools/freespace.py check` on its spec |
| Camera P2, after the fix | Restarts are no longer needed | One run of at least 1800 s with no planned restart, meeting the W4 criterion (no gap over 2.0 s) with zero restarts |

Sources: ENCODER-NO-CARD.md, WRITES-OFF.md, and EMPTY-MOV.md (experiments/2026-12-11-usb-live-view/ on feat/usb-live-view); experiments/2026-11-08-feature-map/sections/04-movie.md; experiments/2026-11-12-hardware/06-bitrate-and-limit.md; gen/usb-tools/usb.s and mkspec.py, data/specs/usb-tools-6.json (rebuild/camera-foundation); camera log docs/camera-log/2026-12-12-usb-tools-5.md (feat/usb-live-view).

## 5. The frame limit, traced from the 1,608 s run (desk research, 2026-12-13)

Camera result (usb-tools-6, writes off, `mov exec 1`): the recording ended itself at 1,608 s, frames 47,880, limit ctx+40 47,850, byte total ctx+440 1.29 x 2^31, cause byte 0xA02ADFF4 = 0, stop word 0xA0730810 = 1. Byte total and timing rule out row H (2^31 bytes passed with no effect, V camera). Nothing below was run in the emulator or on the camera. Labels as above.

### 5.1 Where the limit is set

| Fact | Label |
|---|---|
| Only writer of ctx+40: 0x7E6EDE08 (seg 1), store `f8 10 28` at 0x7E6EDF73. The context is reached only through the getter 0x7E6ED536 (no absolute reference to 0x605B1D44 in block 0). A scan of all 42 callers of the getter finds no other store to offset 40 | V (scan of `(40,aN)`, `mov/add 40,aN` forms) |
| Formula: seconds = min(cap, (8,388,608 - reserve) / rate, free / rate); ctx+40 = seconds x 30; ctx+32 = ctx+36 = (free / rate) x 30 (`max_sample`; ctx+40 is `max_sample_spec`). Units: 512-byte sectors; 8,388,608 sectors = 4 GiB | V |
| Table by format (setting 0x6671: 3 = MOV, 2 = AVCHD) and resolution (d0), quality (setting 0x8151 = 1 or not). MOV res 6: video 4883 or 4151 sectors/s, audio 375, reserve 832, cap 1740 s; res 3: 3174 or 2442, cap 1740; res 4 (VGA): 977, reserve 2624, cap 7200. AVCHD: audio 47, reserve 400, cap 1740 | V |
| The run's value: (8,388,608 - 832) / (4883 + 375) = 1595 s, x 30 = 47,850. So the 4 GiB estimate at the table rate set it, not the 1740 s cap (1080, quality 1) | V arithmetic, matches the camera |
| When it runs: chain 0x7E5B38BC (mode 4) -> 0x7E6ED571 -> 0x7E6EDE08. Called at each start twice: `mov_rec_capture_start` 0x7E6F0009 (via 0x7E5B3795), and record start 0x7E6EE106 -> 0x7E6EEE0C -> 0x7E5B3795, after which 0x7E6EE17A turns a limit of 0 into DISKFULL (cause 3). Not per frame | V |
| Also reachable from GUI remaining-time paths (0x7E5C69E6, 0x7E681D42, 0x7E6875F5, 0x7E68ABEA, 0x7E68B5AA, 0x7E68B79A all call the 0x7E5B37xx/38xx wrappers). Whether any runs while a movie records | V calls; U during recording |

### 5.2 Where it is compared

0x7E6EE006 (seg 1), called once per frame from 0x7E6EE9BC: if flag 0x605B1FA2 = 1 and count ctx+96 (0x605B1D7C) >= 30 and ctx+40 <= count - 15 (`77 8a 0f f1 08 a1 c5 38` at 0x7E6EE056, unsigned), it stores cause 5, clears the flag and 0x605B1D19, and posts 0x04070026 (RECMOVIE_TIME_LIMIT). The counter is 0x605B1D7C (V). It fires at frame 47,865 = 1597 s at 29.97 fps (V arithmetic). The camera read cause 0 after the stop (U why; the end path may clear it, not traced).

Other readers of ctx+40: 0x7E6EE17A (start: 0 -> DISKFULL) and 0x7E681D87, which returns ctx+40 x 600 / ctx+30 for 0x7E985364 (I: the remaining-time display). No buffer or table is sized from ctx+40 or ctx+32/36 (V within the scan above).

### 5.3 Option (a): RAM write of a larger limit

- **Re-set:** per start (two setter calls), not per frame (V). A GUI remaining-time refresh during recording could also re-set it (U). Write it after each start, once ctx+96 >= 30 (both setter calls are done by then, I), and peek it back every few seconds; re-write if it changed.
- **Largest safe value: 7,158,278** (floor((2^32 - 1) / 600)). The compare is unsigned, so 0xFFFFFFFF never fires (V), but 0x7E681D87 multiplies by 600 in 32 bits and would wrap above 7,158,278 (V code; I it is only a display). 7,158,278 frames is 66 h, beyond every other cap below. Frame count ctx+96 and the elapsed words are 32-bit and reach no wrap within days (V sizes; ctx+552 units I).
- **Only with writes off.** With writes on, the same write lets a card file pass the 4 GiB FAT32 size (I: data loss on the card). The host must write it only after `writes_off` is set.

### 5.4 Option (b): firmware patch at the compare, gated on writes off

Site: 0x7E6EE00C-0x7E6EE044 in 0x7E6EE006, segment 1, block-0 offset 0x2CCFEC. These 57 bytes are three level-16 debug prints (ctx+32, ctx+40, ctx+552) and the a3 set-up. Same pattern as usb-tools' writer rewrite (.hookw): reads overlay-B data in place, jumps nowhere outside the function, runs only while a movie records. No free space is used and no spec touches these bytes (V grep of data/specs). hookcheck rule: no new transfer leaves segment 1.

Stock (V): `f806208010fcdc0ae9807eddc933feffa00c9f28f17b778010fcdc1de9807eddb533feffa00cfa0628028010fcdc30e9807edda233feffa00c`

New (26 B, assembled with the project's gas for the encodings; branch offsets by hand, V against stock `c9 47` at 0x7E6EE04D):

```
7E6EE00C 9f 28              mov 40,a3
7E6EE00E f1 7b              add a2,a3
7E6EE010 fc a4 fc b7 0e bf  mov (0xBF0EB7FC),d0   ; writes_off
7E6EE016 a0 00              cmp 0,d0
7E6EE018 c8 0c              beq 0x7E6EE024        ; writes on: stock check
7E6EE01A fc ac 4c 03 6e a0  movhu (0xA06E034C),d0 ; SESSION, the writer's second guard
7E6EE020 a0 01              cmp 1,d0
7E6EE022 c8 72              beq 0x7E6EE094        ; writes off and a session: return, no limit
7E6EE024 ca 21              bra 0x7E6EE045        ; stock flag/count/limit test
```

0x7E6EE026-0x7E6EE044 (31 B) become unreachable; fill with `cb` (nop) for a clean diff. The session test makes the cap return whenever the writer would write to the card. Rank by the repo's order: no segment 2, 3 or overlay B site exists for the compare (it is in segment 1); an overlay-B variant is option (a) done by `live`, with the re-set problem of 5.3.

### 5.5 What caps a writes-off recording after 1597 s

| Cap | When | Label |
|---|---|---|
| ulMaxRecTime 1,800,000 ms (0x607306D4) | 1800 s if enforced; no reader found | V value; U enforced |
| moov reserve: 832 sectors (425,984 B) at the file front; tables grow 149-173 B/s over a 93 KB fixed part (06-bitrate-and-limit.md) | full at about 1925-2235 s; with writes off nothing is written, RAM table capacity is unknown | I times; U effect |
| Muxer's 4 GiB of counted bytes (ulLower 0xFFFFFFFF); ctx+440 is 32-bit too | 2^32 bytes at the run's average 13.8 Mb/s (1.29 x 2^31 / 1608 s) = about 2490 s; ctx+440 is read only at the end (0 there cancels the file) | V rate; U muxer check; I ctx+440 harmless |
| 32-bit durations in timescale units | 2^32 / 90,000 = 13 h at worst | I (timescale not read) |
| Sensor temperature (row I) and the unexplained 785 s stop of run1000 (rows E, F) | unknown | U |

### 5.6 Ranked by what a mistake costs

| Rank | Option | A mistake costs | Smallest check |
|---|---|---|---|
| 1 | (a) RAM write after each start, 7,158,278 | power cycle; card untouched while writes are off | emulator: call 0x7E6EE006 with flag 1, ctx+96 = 47,865, ctx+40 = 47,850 -> cause 5 and post 0x04070026; again with 7,158,278 -> no post. Camera: one writes-off run with the write, peeking ctx+40, ctx+96, ctx+440 and the stop words every 5 s to the stop or 2600 s, to find the next cap and whether ctx+40 is re-set |
| 2 | (b) segment-1 patch 5.4 | card update; the code runs only while a movie records (I), not at boot or on the update path | the same emulator call on the built image for writes_off 0/1 x SESSION 0/1 (cap only for 1/1), then `emulator/hookcheck.py`, `emulator/boot-test`, `emulator/update-path-test` |

Either option only moves the end to the next cap in 5.5; the camera run under rank 1 names it before a build is made.

## 6. Choice of fix (webcam session, 2026-12-13)

Option (b) of 5.4 writes over three stock debug prints (level 16, 0x7E6EE00C-0x7E6EE044) and has no room for a Debug
Log event. Both break standing rules: stock debug output stays (the withdrawn usb-tools-8 empty-movie build, EMPTY-MOV.md
on feat/usb-live-view), and every firmware decision writes a Debug Log event. Segment 1 has no other free space except the
exp debug areas, which are kept for `exp still info`. So (b) is not built.

Proposed instead, a usb-tools build, overlay B only (late-loaded, never on the update path):

- Replace the unused gather operation 0x9488 (the host stopped using it at usb-tools-3; its code and registration
  are in overlay B's tail, `gather:` to `ganswer:` in gen/usb-tools/usb.s) with 0x948A `nolimit`. It takes no
  parameter. While `writes_off` is non-zero and the session word 0xA06E034C is 1, it stores 7,158,278 at 0x605B1D44
  (ctx+40, 5.3: the largest value that the remaining-time conversion does not wrap) and answers 0x2001. Otherwise it
  answers 0x2019 and stores nothing, so a normal movie keeps its stock limit. It writes the Debug Log event
  `usb_nolimit` with the old value, the new value and the answer.
- The host sends it after each start and resume, once the frame count is 30 or more (both setter calls are done, 5.1),
  and peeks ctx+40 every few seconds; a changed value is logged and the operation sent again.
- Proof in minutes, not 27: the lab calls the handler with writes off and on and checks the store and the refusal;
  the compare 0x7E6EE006 is called with count 47,865 and both limits (cause 5 only with the stock limit). On the
  camera, one short run reads ctx+40 back as 7,158,278 after a start. That it then records past 1,597 s, and which cap
  comes next (5.5: the moov reserve at about 1,925-2,235 s, I; the muxer's 4 GiB at about 2,490 s, I), needs one long
  run. The planned restart by frames stays until that run shows the next cap.

Option (a), the same store through the guarded RAM write from the host, needs no build but waits for the owner's
decision on RAM writes; it has no firmware log event and no firmware guard on writes off.

## 7. The caps after the frame limit, traced in the AV library (desk research, 2026-12-13)

Nothing below was run on the camera or in the emulator. Labels as above. "trk" is a muxer track object, allocated from
the heap at each start; offsets are from its start. Segment 3 is 0x7ECCB800-0x7F034000.

### 7.1 How ulMaxRecTime reaches the muxer (V)

0x7E6D822C (seg 1) fills 0x60730694; 0x7E6D81D9 copies it to the SAvScaEncAVParam at 0x607305C0 (ulUpper +0x0C,
ulLower +0x10, ulEndCutTime +0x14, ulWriteSize +0x1C, ulMaxRecTime +0x40; the "second 0xFFFFFFFF" of row G is
ulThreadPriority +0x20, names from the debug dump 0x7E6D8FB8). AvScaCreate 0x7EEC1BEA (seg 3) copies the 212 B and
posts command 257. 0x7EEC5897 builds a 64-B open record (ulUpper, ulLower, ulMaxRecTime, cluster, write size, IvopInterval
15 from 0x60730644) and sends it as property 0x03000A01. The muxer's setter 0x7EEAC71A stores it at mux+236 and gives a
copy to the writer object (0x7EEAD016, at mux+616), which opens a video track (trk at writer+300, class 0x7F030DBC)
and an audio track (writer+304, class 0x7F030F04). All of this runs inside the start call, so a host RAM write to
0x607306D4 is overwritten at the next start (V: the store at 0x7E6D82FD is in the same chain).

### 7.2 The caps

| # | Cap | Check (seg 3) | Counter, threshold | When it trips | Applies with writes off? | Label |
|---|---|---|---|---|---|---|
| T | **Sample table capacity**, sized from ulMaxRecTime | Video track init 0x7EEADF2F: capacity_samples = ceil(ulMaxRecTime/1000 x rate) -> trk+396; capacity_chunks = ceil(samples / IvopInterval 15) -> trk+400. Add-sample 0x7EEAE2C0 starts with: if trk+404 + 1 > trk+396 or trk+408 + 1 > trk+400, return 0xAB010003. The audio track has the same test at 0x7EEB117D-0x7EEB11AB (same offsets) | Samples and chunks written so far (trk+404, trk+408) against the capacity | Video: about 53,946 frames = 1800 s at 29.97 fps (formula V; rate units I). Audio capacity U | **Yes**: the tables are filled in RAM per sample by 0x7EEAD4CD, called from the muxer's main 0x7EEABC59 before any write; writes off changes only QT_FILE's writer (I, strong) | V code; I values |
| T' | Near-full warning | End of add-sample 0x7EEAE8F5: returns -2 when full, -1 when the space left is <= the margin trk+412 (about 2 s) | same | about 2 s before T | yes | V code; I margin |
| R | Moov header reserve | 0x7EEAE280: trk+384 = 3777 + audio part + 4 x capacity_samples + 8 x capacity_chunks + 40 B. It is computed from the capacity, so it is not a separate cap: the tables cannot outgrow it before T trips | - | never before T | - | V code; I that nothing else compares it |
| B | Muxer 4 GiB (ulUpper:ulLower = 0x00000000:FFFFFFFF, a 64-bit maximum size) | Stored at mux+240/244 and in the writer and track records; no compare found | U | U (about 2,490 s of counted bytes at 13.8 Mb/s, if counted) | U. The sink's position comes from the real FILE* (row H), which stays near 0 with writes off, so a position-based check would never trip (I) | V values; U check |
| D | 32-bit durations | Muxer timescale 90,000 (mux+612, set at 0x7EEAB990) | 2^32 / 90,000 = 47,721 s | 13.3 h | yes | V timescale; I that durations are 32-bit |
| P | RAM table space | Tables come from the top 2 MiB of the work buffer that the app passes in (0x7EEC501D: size >= 2 MiB, mux pool = 2 MiB). Video uses 4 B per frame + 8 B per chunk: about 245 KB at 1800 s | Fixed 2 MiB, not free space | at about 4 h for video alone if the capacity were raised (I); audio and other users U | yes | V pool; I sizes |
| F | REC_FILESIZE 0x0B230001 (0x7EEAC14D) | Posted once when mux+476 > 3 and a 64-bit word at mux+336 is 0 | U | U | U | V site; U meaning. The app only prints 0x11A (row J) |

**What happens when T trips** (V path, I outcome): 0xAB010003 goes back through 0x7EEAD4CD and the muxer main to
0x7EEAAB0C. Because the code is not 0 and not 0x0B000002, it goes to the error path with line tag 816 -> 0x7EEAB927.
Class 0xA leads to 0x7EE9DD62, which marks the element failed and posts the error to the pipeline (0x7EE94A22). Before
that, the near-full -1/-2 makes the muxer post 0x0B230008 once (flag mux+592), which becomes 0x122. The app ignores
0x122. Which 0x8000000x code the app receives is U. If it is one of 0x80000001-0x8000000C, the result is cause byte 3,
stop word 0xA0730810 = 1 and RECMOVIE_BUFFER_LIMIT (I, from row E).

**Next end after nolimit: T at about 1,800 s** (I, strong). The camera run of section 5 ended at 1,608 s, before T.

### 7.3 Smallest fix for T, gated on writes off and the session

A larger capacity cannot be written in RAM. It is fixed at the start, and the tables are allocated from it (7.1).

| Rank | Change | Site | A mistake costs | Label |
|---|---|---|---|---|
| 1 | **Extend 0x948A `nolimit` with a counter reset**: parameter 1 = 1 plus the two track addresses. Under the same guard (test the SESSION word first, then `writes_off`), check that each address holds the track class word (0x7F030DBC or 0x7F030F04) and that +404 <= +396 and +408 <= +400. Then store 0 in +404 and +408 and write a Debug Log event `usb_nolimit_wrap` with the old counts. The host sends it every 10 minutes. Nothing is written to the card, so the table contents that get reused do not matter. Overlay B only, about 60 B of the 160 B left | overlay B | power cycle. Card untouched (writes off) | design; I that a word store racing the muxer task loses at most one reset |
| 2 | Wrap inside the check: replace `mov (a0),d0; mov (20,sp),d1; inc d0; add 396,d1` (8 B at 0x7EEAE2D8) and the matching 8 B at 0x7EEB117D with `call` to one gate in a segment-2 free piece. The gate does the same test and reset, then redoes the displaced instructions (d1 = trk+396 from a0 - 8). The gate calls log_put (kernel 0x7E4C9514, log-menu). These bytes are not debug prints. hookcheck: seg 3 -> seg 2 is not an early source (pass by the rule) | seg 3 site, seg 2 gate | card update. The code runs only while a movie records | design |
| 3 | Gated larger capacity: same kind of call at 0x7EEAE004 (`mov (8,a2),d0`, the ulMaxRecTime read in the track init) that returns, for example, 4 x the value while writes are off. Bounded by the 2 MiB pool (P), so it is not "any length" | seg 3 + seg 2 | card update; a capacity too large fails the allocation, so the movie does not start | design |
| 4 | Ungated immediate 0x7E6D82EF -> 7,200,000 (section 3 rank 5) | seg 1 | changes every card movie (larger reserve) | rejected: not gated |

Unknowns for rank 1: the track addresses, which change at each start. The host finds them with `peek` (0x9484, 2 MiB
per read) by searching the heap for the class word followed, at +396..+408, by (capacity, capacity/15, count, count/15),
where count is near ctx+96 (I that the heap lies in a few 2 MiB reads; U where).

### 7.4 Probes that reach each cap in minutes

| Probe | Steps (writes off, `mov exec 1`, nolimit sent) | Expected without the fix | Expected with rank 1 |
|---|---|---|---|
| P-T1 (host only, no build) | After 30 frames, scan for both tracks (7.3). Peek trk+396, +400, +404 and +408 every 5 s | Video +396 about 53,946 and +400 about 3,597 (settles the I values); audio capacities read (settles U) | same |
| P-T2 (the rank-1 build, preset mode: parameter 2 sets +404 = +396 - 60 and +408 = +400 - 4 under the same checks) | Preset, then peek every 1 s: the counters, cause byte 0xA02ADFF4, stop word 0xA0730810, MOVREC state | About 2 s later the recording stops: cause 3 (I) or another value (settles which code), stop word 1 | after the preset, a reset (`usb_nolimit_wrap` in the Debug Log), the counters restart from 0 and the recording continues |
| Lab L-T | Boot lab: call 0x7EEAE2C0 with a forged track (+396 = +404 = 100) | returns 0xAB010003 before it touches a table (V: the test is first) | rank 2 build: returns >= 0 for writes_off 1 + SESSION 1 only, and logs an event; then hookcheck, boot-test, update-path-test |
| P-B, P-F | After P-T2 passes, one run with the counter resets to 2,700 s; peek ctx+440 and the stop words | Shows whether B or F ends the recording near 2,490 s (U today) | - |

### 7.5 Ranked by what a mistake costs

1. P-T1 (host scan, nothing changes).
2. Rank 1 `nolimit` reset, overlay B, with P-T2 preset mode in the same build: it fixes T and tests it in minutes.
3. Rank 2 seg-3 wrap, only if the host scan proves unreliable.
4. B, F, D: no fix is designed until P-B shows a stop. D is after 13 h.

## 8. Why a counter write does not last (desk research and boot lab, 2026-12-13)

Question: the webcam-2 camera run wrote trk+404/+408 through the uncached view 0xA07DBF80, and the muxer went on
counting from its old value (section 7.3 rank 1). Is there a second counter, or is it the data cache? Labels as above.

### 8.1 Every writer of trk+404 and trk+408 (V, bytes)

The class words are referenced only at 0x7EEADE32 / 0x7EEADEC1 (video) and 0x7EEB0E37 / 0x7EEB0EBB (audio), in
the constructor and destructor. In the two track classes, +404 and +408 have three writers each:

| Writer | Video | Audio | Value stored |
|---|---|---|---|
| Constructor | 0x7EEADE6E / 0x7EEADE72 | 0x7EEB0E73 / 0x7EEB0E77 | 0 |
| Init (slot 1) | 0x7EEADFB3 / 0x7EEADFB7 | 0x7EEB0F70 / 0x7EEB0F74 | 0 |
| Add-sample | 0x7EEAE52B-0x7EEAE52F (+404), 0x7EEAE553-0x7EEAE557 (+408, only when the sample starts a chunk, rec+4 != 0) | 0x7EEB11AE-0x7EEB11B6, 0x7EEB11D6-0x7EEB11DF | `mov (a0),d1; inc d1; mov d1,(a0)` on the same address that the capacity test read |

Add-sample increments the field in place. It copies nothing into +404 or +408. The values derived from the count
(trk+120, +208, +252 = count x trk+48, the sample duration) are written from +404, not back into it. So **there is
no second counter in the add path** (V). Other functions in segment 3 that store at offset 404/408
(0x7EEA7B6D, 0x7EEA7FB9, 0x7EEB39EE, 0x7EEB4A22, 0x7EEBA83C) belong to other objects: they are not in either class
table (V) and no path from them to a track was found (I). A block copy over the whole track is not excluded (U), but
it does not fit the readings: both camera readings equal the old count plus the frames since (555 = about 100 + 450;
872 = about 570 + 300), as if the write never happened.

### 8.2 The cache explanation (I, strong)

- **Two CPUs.** The PTP tasks that run the 0x948A handler are on CPU 0 (PC_PTP 0x0028, PTPCOM 0x006C; V,
  tasks.tsv). The AV library's element tasks 0x1011-0x101B (entry 0x7EE8FBB1, segment 3) are on CPU 1 (V). That the
  muxer's add-sample runs in one of them is I (strong): the muxer is an element of that library's pipeline.
- **The muxer works through the cached view.** Add-sample turns the sample buffer pointer into the uncached alias
  itself (0x7EEAE322: `and 0x1FFFFFFF; add 0xA0000000`) before it reads the buffer. Code that does this for shared
  buffers uses the cached view for its own objects, so the muxer reads and writes the track at 0x607DBF80 (I).
- **Write-back data cache, global operations only.** 0x8070 is the cache control register (bits 0/1 enable, 4/5
  invalidate; V code, I meaning). 0x7E45DA9D turns the data cache off, waits for bit 8, reads 2 x 512 words from
  0x28A00000 and 0x28A80000, then invalidates and turns it on again. A routine that empties the lines before it
  invalidates them is a write-back flush; a write-through cache needs only the invalidate (I). There is no
  address-range register (section 7's sources; review-1-memory 3). Earlier notes reached the same reading
  (iso-low NOTES 13.17, I there too).
- **What happens to our store.** CPU 1 writes +404 every frame, so the line holding +396..+411 stays dirty in CPU 1's
  cache. Our store through 0xA07DBF80 goes to DRAM. CPU 1 keeps reading its own line, increments its own value, and
  when the line is evicted it writes the whole line back over our word. Nothing in the hardware makes CPU 0's store
  visible to CPU 1's cache (I: the firmware uses uncached aliases for every word the two CPUs share, for example the
  MOOV DFS block at 0xA0751E74). The same mechanism explains why the host's peeks of +404 read the DRAM copy, which
  can lag the real count.

A store through the cached view 0x607DBF80 from CPU 0 does not help: it goes to CPU 0's cache, and a flush on CPU 0
only puts it in DRAM, where CPU 1's write-back overwrites it the same way (I).

### 8.3 How a reset can last

| Option | How | Label |
|---|---|---|
| A | **Do the reset on CPU 1, inside add-sample (section 7.3 rank 2).** The gate in a segment-2 free piece runs in the muxer's own call, with the muxer's own pointer a0 = trk, so its stores go to the same cache line the muxer uses. It needs no flush. It reads its switches (writes_off 0xBF0EB7FC, SESSION 0xA06E034C) and any host request word through uncached aliases, as it already does. The simplest form needs no host step: when `count + 1 > capacity` and both switches are on, store 0 in +404 and +408 and go on | I (design); V that the site's 8 B are plain instructions |
| B | Overlay-B `nolimit` mode 1 (CPU 0) as built in webcam-2 | refuted by the camera run (V) and by 8.2 (I). Drop it, or keep it only as the host's request flag for A |
| C | A flush from CPU 0. The firmware's own routine is 0x7E506058 (interrupts off 0x7E44B36F, whole-cache write-back and invalidate 0x7E45DA9D, interrupts back 0x7E44B390). It acts on the calling CPU's cache only, so it cannot remove CPU 1's dirty line (I) | not a fix |
| D | Ask CPU 1 to flush through an inter-CPU call | U: no such kernel call found |

There is no authoritative counter elsewhere to write (V, 8.1): the counter is +404/+408 itself, and the copy that
wins is the one in CPU 1's cache.

### 8.4 Boot lab: the add path keeps a written count (V, emulator)

`lab/addlab.mjs` (sha256 before the import paths were made relative:
`fc1fa1bf1c0517cee3fe589c58956c816865aabc52ea468f634df6028e320a34`) boots stock, then
calls the video track's slot 7, 0x7EEAE2BA (the `calls` entry of 0x7EEAE2C0), on a forged track: capacity 1000/100,
sample duration +48 = 3003, chunk/size/sync tables at +1004/+1048/+1068, and a sample record (+4 new chunk 1, +12 sync
1, +16 NAL list with one start-code entry, +20 size 1234). 0x7EEC6817, which sets bit 4 of the per-CPU register
0x98100010 / 0x98100410 (meaning U), stalls the lab, so it is stood in. Run with
`OM_EMU_DIR=/path/to/epm2-tools/emulator/om-emu emulator/emu-run firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN lab/addlab.mjs`.
Result, exit 0:

| Check | Result |
|---|---|
| 500/40, one add | 501/41, size table entry 1234 |
| reset to 0/0 through 0xA0F00000, one add | 1/1 |
| second add | 2/2 |
| 1000/100 of 1000/100 | returns 0xAB010003, counts unchanged |

What the lab proves: add-sample takes the count from +404/+408 at each call, so a written value lasts in the code's
logic (V). What it cannot prove: the emulator maps the 0x6 and 0xA aliases to one memory and models no data cache
(om-emu `emu/ARCHITECTURE.md`, "the `0x6` / `0xA` DRAM aliases correct by construction"), and it runs the call on
one CPU. So it cannot show or rule out the cache effect of 8.2.

### 8.5 Smallest camera probes that settle 8.2 (host only, no build)

1. Find the writer object (section 7.1, writer+300 and +304) and read the pointers it holds: 0x607DBF80 means the
   muxer uses the cached view (settles the I of 8.2, second point).
2. During a recording, peek trk+404 every 100 ms for 10 s. A count that holds and then jumps by many frames at once
   is a write-back cache on the muxer's side; a count that rises by one per frame is not (settles the cache I).

## 9. Why the sample table did not end the 2,402 s run (desk research, 2026-12-13)

Question: on webcam-2 (frame limit lifted, card writes off) a recording ran 2,402 s with no end, past the video
table's capacity of 53,947 samples (about 1,800 s). Why did the refusal 0xAB010003 of add-sample 0x7EEAE2C0 not end
it? Labels as above. Nothing was run on the camera or in the emulator for this section.

### 9.1 The refusal path, traced (V, bytes)

| Step | Code | What it does with 0xAB010003 |
|---|---|---|
| 1 | 0x7EEAE93E (video slot 5, the only caller of 0x7EEAE2C0, call at 0x7EEAE94E) | `cmp 0,d0; bge` else `ret`: returns it unchanged |
| 2 | 0x7EEAD4CD (writer add, call at 0x7EEAD52D) | `cmp 0,d0; bge` and `bra` go to the same `ret`: returns it unchanged |
| 3 | 0x7EEABC59 (muxer main, call at 0x7EEAC014) | `cmp 0,d0; bge 0x7EEAC020` else `ret`. It returns before the near-full post (0x0B230008), before 0x7EEAC678 and before any write |
| 4 | 0x7EEAAB0C (the muxer element's process slot, class table entry 0x7F030C24) | Not 0 and not 0x0B000002: `mov 816,d1; mov 1,a1; call 0x7EEAB927`. The input sample taken into (a3) is not released on this path (the release at 0x7EEAAC2D runs only for d0 = 0); mux+440 is cleared |
| 5 | 0x7EEAB927 | d0 & 0xF0000000 = 0xA0000000 and a1 = 1: `call 0x7EE9DD62` |
| 6 | 0x7EE9DD62 | If element state +24 is not 1 or 4, store 1 at element+92; then post the error to the element's listener (+36) through 0x7EE94A22 -> 0x7EE9225E |
| 7 | Next calls of 0x7EEAAB0C | At 0x7EEAAB5D: +88 or +92 not 0 -> `jmp 0x7EEAAE5D` (clear mux+440, return). The state is not 1 or 4 while the muxer works (0x7EEAAB7D skips work in those states), so step 6 sets +92, and from then on the muxer does no work: it takes no sample, adds nothing, writes nothing |

### 9.2 The candidates

| # | Candidate | Verdict | Label |
|---|---|---|---|
| a | The muxer handles a full table (flush, fragment, moov, count reset) and goes on | **No.** No step in 9.1 tests the code or acts on it; it reaches the generic element error path. Nothing depends on a write's result there: step 3 returns before any write | V |
| b | Counts reset at a chunk or segment boundary | **No in the add path** (8.1, V). The track init 0x7EEADF2F, the only other store of 0, is reached only from the writer's 0x7EEAD09C, called from the element slot 0x7EEAAED7 (class table entry 0x7F030BF4), a lifecycle slot that runs at the start | V callers; I that the slot runs only at the start |
| c | The error stops the muxer, nothing stops the recording, the stream goes on | **Fits best.** At about 1,800 s the muxer goes inert (9.1 step 7) and its error is posted. The recording does not end because the app does not act on what is posted: the stop words did not change (in section 7.2, the code that reaches the QT callback 0x7E6D8900 is U). The host reads the encoder's 60 media samples (`cammovie.read_samples`), not the muxer. With writes off, a dead muxer only means that no movie is written, and nothing is written anyway | V path; I outcome |
| d | The count never reached the capacity | No mechanism was found: the count is +404 itself (8.1) and grows by one per sample | U |

Open point for (c): the encoder has 60 samples, and the dead muxer keeps the one it took and takes no more. The
stream ran 600 s after the expected refusal, so something must free samples that go to a failed element (the
framework's push, or the encoder reusing samples nobody gave back). That code was not found (U). The 5,391 skipped
writes do not settle (c) against (d): the write rate varies between runs (2.08/s in run1100, 3.76/s in stage1check,
section 1), so 5,391 by 1,800 s (3.0/s) is possible.

### 9.3 Host-only peek that confirms it (no build)

One writes-off run to 2,100 s, peeked every 10 s from 1,700 s:

| Word | (c) predicts | Otherwise |
|---|---|---|
| Video trk+396/+400/+404/+408 (track found by the class 0x7F030DBC scan, `tracks.py`) | +404/+408 stop at 53,947 / 3,597 near 1,800 s and stay there (the DRAM copy lags but cannot pass the capacity; it settles once the muxer stops touching the line) | Counts keep rising or fall back near 0: (b) or (d) |
| `writes_off` 0xBF0EB7FC (1 + writes skipped) | Stops growing within a few seconds of the freeze | Keeps growing: the muxer lives, so (c) is wrong |
| Muxer element +24 and +92 (find it by its class table pointer, whose process slot is 0x7F030C24 = 0x7EEAAB0C, among the heap objects near the track; the exact table start is U) | +92 goes 0 -> 1 at the freeze; mux+592 (near-full post) is 1 about 2 s earlier | +92 stays 0 |
| Cause byte 0xA02ADFF4, stop word 0xA0730810, MOV_TASK state 0xA05B03D0 | Unchanged (6, recording), frames still served | A change here means the error is acted on late |

If (c) holds, the table cap only stops the card file, which is not written with writes off, so webcam-3's
add-sample gates stay unneeded (camera log webcam-3). A writes-on movie never reaches the table: the stock frame
limit ends it at 1,740 s at most (section 2, row A).
