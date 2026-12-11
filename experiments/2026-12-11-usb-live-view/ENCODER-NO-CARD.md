# Running the movie encoder without the card writer (desk research, 2026-12-11)

Question: the H.264 source for USB live view (HD-SOURCE.md) requires an active recording. Because of that, a session stops at the recording limit, requires a card, fills it (804 MB in 340 s), and may have caused two freezes in which the clip was never closed. How can the encoder run without writing to the card? Nothing in this note has been tested on a camera or in the emulator. The frame queue and write pointer are another agent's work and are not covered here.

Labels: **V** verified directly in the v1.6 bytes (`tools/disasm.py`, `build/map/`), **V doc** verified in a named earlier note, **I** inferred, and **U** unknown. Load regions (from `emulator/bootmem.py`): kernel 0x7E430000-0x7E4C9800, segment 1 0x7E4FE000-0x7E881000, segment 2 0x7E8F5800-0x7ECB1000, segment 3 0x7ECCB800-0x7F034000, and overlay B 0x7F080000-0x7F0EB800.

Sources: `experiments/2026-11-08-feature-map/sections/04-movie.md` and `10c-movie.md`; `experiments/2026-11-12-hardware/02-sd-and-encoder.md` and `06-bitrate-and-limit.md`; and Mark One by Charlie Gleason (superhighfives/mark-one, MIT), specifically the `NOTES.md` sections "1080p frames while recording a movie", "Recording time limit", and "Recording without a card", plus `asm/nocard.s` and `asm/refusal.s` (used for ideas only; no code was copied). A GitHub code search found no other Olympus or Magic Lantern project that runs an H.264 encoder without card writes.

## 1. The recording path

| Step | Where (region) | Finding | Label |
|---|---|---|---|
| Movie button → start check | `isTakeEnable` 0x7EA928E6 (seg 2) | Reads the media state with `mov 4,d0; call 0x7E974B15` (0x7EA92982). On the branch for take kinds other than 0 and 2, it refuses unless the state is 0xF000 (`cmp 61440,a2` at 0x7EA929FE; refusal 0x20007, line 14522), then calls `isMediaFreeMovie` 0x7EA924A7 (strings `MEDIA_FREE`/`MEDIA_FULL(isMediaFreeMovie)`; refusal 0x2000A, line 14564). Every refusal goes to the logger 0x7EA87BFC (`TRGD:%s, %d`) at 0x7EA92C62 | V code; I that this branch is the movie one |
| Media state | 0x7E974B15 (seg 2) | Returns the override word at 0x602B1FA4 when it is not 0xFFFF; otherwise returns the state of the requested medium kind (for kind 4, word 0x602B1FA0, written by 0x7E974C02) | V |
| Stock override | `sdk mediastatus` 0x7E99C0B8 (seg 2, `sdk` table 0x7EBF0FA0) | Given three arguments, it parses argument 3 as hex and writes it to 0x602B1FA4 via 0x7E974B5E (0, 0x1000, 0x1001, 0x2000, 0x2001, 0x3000, 0x3001, and 0xF000 are kept; any other value becomes 0xFFFF, turning the override off) | V code; V lab: the form is `sdk mediastatus HEX` (section 5) |
| App → movie task | `CapMov_MovieRecorderSLR` 0x7EA436B7, `api_movie_Start_Record_Movie` 0x7E681C99 → MOV_TASK cmd 16 RECORD_START 0x7E6C3F85 | | V strings and table (04 §2); I the links between them |
| Recorder | MOVREC_TASK 0x7E6ED0E6, `record_start` 0x7E6ED5FC → `state_aud_wait` 0x7E6EE106 (seg 1) | The frame limit, field (40) of context 0x605B1D1C (word 0x605B1D44), is calculated once from the card's free space (0x7E5B38BC), the 1740 s cap, and the 4 GiB term (0x7E6EDE08). If it is 0, `state_aud_wait` stops with BUFFER_LIMIT or ERROR | V doc (04 §1.2) |
| Encoder set-up | `MovmidApi_cmd_rec_init` 0x7E6D80B3 (seg 1) → AVSCA Init 0x7EEC1BEA (seg 3) | Plug-in graph: Video Source 0x7EEA98F2 → Video Encode 0x7EEA85B2 → MP4 Mux → AFile Sink (all seg 3). The muxer's own maximum, ulMaxRecTime 1,800,000, is set at 0x7E6D82EF | V doc (02 B1, 04 §1.2) |
| Frames in | 0x7E6EE9BC per frame: limit check 0x7E6EE006, YC descriptor, cmd 0x1105 to the encoder | | V doc (04 §1.2) |
| File reservation | 0x7E6D7442 (seg 1): IMDF 50 at 0x7E6D7491 (file name `xxxOLYMP`); 0x7E6D74A6: IMDF 51 at 0x7E6D74D2 (record end); 0x7E6D74E7: IMDF 56 at 0x7E6D750B (cancel). Called from MOVREC_FILE (0x7E6F2793, 0x7E6F282C, 0x7E6F285E) | The same three calls Mark One skips on the E-M5 (its S9, S10, and S11) | V code; I the roles, by Mark One's names |
| Muxer → card | AFile Sink 0x7EEA2C5A-0x7EEA2FD6 (seg 3) is the only caller of the MOOV layer (seg 1): StreamOpen 0x7E6D58B3, StreamSeek 0x7E6D5901, StreamWrite 0x7E6D580C (at 0x7EEA2E9A, when (92,sink) ≠ 0), DFS_Write 0x7E6D5A31 (at 0x7EEA2EC8, otherwise), GetPos, Close, Open, Seek | | V (`calls.tsv`, disassembly) |
| MOOV → QT_FILE | StreamWrite queues a 20-byte entry and posts it to MOOV; MOOV sends cmd 0x1126 to MOVREC_FILE; `[QT_FILE]` dispatcher 0x7E6D6B40 → `stream_write` 0x7E6D6F07, which returns the packet (0x110A) when done | | V doc (02 A4) |
| The card write | 0x7E6D70A0 (seg 1), called twice from `stream_write` (0x7E6D6F28 write_file, 0x7E6D7064 dfs_write). FILE* at 0x605B1304 (0 → "File Open Error", returns). Then `mov 1,d0; mov d2,d1; mov a2,a0; call fileif_fwrite 0x7E5C5339,[],24` at **0x7E6D70C6** (7 bytes), and `cmp d2,d3`: a short write posts RECMOVIE_ERROR 0x04070028 code 0xFF02 | | V |
| Second writer | MOV_FILE 0x7E6F26D1 (seg 1, "AV middle Buffuer"): FILE* 0x605B2204, `call fileif_fwrite,[],24` at **0x7E6F274C** with the size in d3, and the same error post. Whether MOV (H.264) clips use it is U; Mark One skips its E-M5 twin (S4) | | V code |

No stock mode runs the H.264 encoder without the recorder: AFile Sink is the encoder's only output plug-in, the HDMI buffers hold uncompressed 4:2:2 (HD-SOURCE §3), the manual forbids movie recording while HDMI is connected, `mov_buff` BUFFERING_START/END (MOV_CMD 64/65) buffers YUV frames, and the multi-window "PSP" path produces JPEG (I: searched by plug-in names and the MOV_CMD table, not exhaustive).

## 2. Where card conditions stop a recording

| Condition | Where | Effect | Label |
|---|---|---|---|
| No card | Start check 0x7EA929FE (state ≠ 0xF000; Mark One saw 0x1001 with no card on the E-M5) | REC is silently refused | V code; I the value |
| Card full | `isMediaFreeMovie` 0x7EA924A7 at start; then (40) = 0 in `state_aud_wait`; during a recording, the frame limit check 0x7E6EE006 → TIME_LIMIT 0x04070026 | Refused, or stopped once the free-space time limit is reached | V |
| Session length | (40) = min(1740 s, 4 GiB term, free space) × 30, fixed at start; ulMaxRecTime 30 min in the muxer | 22 to 29 min (06 §5) | V doc |
| Write error | 0x7E6D70CE / 0x7E6F2755 short write | RECMOVIE_ERROR, stop | V |
| Slow card | The synchronous 1 MiB write stalls; AVSCA_INF_OVERFLOW → 0x60730810 = 1 → BUFFER_LIMIT 0x04070027 | Stop | V chain (02 B4); I that a slow card triggers it |
| AVSCA_ERR_SEVERE 0x1004 | 0x7E6EED41 | 3 s wait, then the CPU locks in a loop: **a freeze** | V doc (02 B4); U whether it caused the two freezes |
| Muxer stops itself | E-M5: the recorder then waits forever for RECORD_END, and REC is ignored until power-off | Hang | V on the E-M5 (Mark One); I here |

## 3. Options, ranked by what a mistake costs

RAM-only changes come first: pulling the battery or powering off reloads every code region from flash (V lab for overlay B, NOTES §2; V load map for segment 1), so a bad RAM byte in segment 1 costs only a restart and never puts the update path at risk. Flash changes follow, with segments 2 and 3 ahead of segment 1.

| # | Option | Changes | Cost of a mistake | What it gives | Label |
|---|---|---|---|---|---|
| 1 | **Host restarts the recording** before the limit (stop + `ui key skey 4617` every 20 min), card in | None | None on the firmware; Mark One measured REC being ignored for 1-1.5 s after a stop (E-M5) | No time cap; the card still fills; a gap of about 1.5 s | I |
| 2 | **Card writes off, in RAM**: 0x7E6D70C6 `dd73e2eeff0018` → `88 cb cb cb cb cb cb` (`mov d2,d0` + 6 nop), and 0x7E6F274C `dd ed 2b ed ff 00 18` → `8c cb cb cb cb cb cb` (`mov d3,d0`). Every write then reports its full size, so the muxer, MOOV packet returns, and file close run as normal | Two 7-byte RAM edits in segment 1, applied after power-on and before the first recording (Mark One: patching code that had already run crashed the E-M5 due to stale I-cache) | Restart | Card does not fill; no slow-card stop; clip closes normally as an empty file (one 0-byte MOV per session on the E-M5); limit stays 22-29 min, computed from free space at start | V bytes; V on the E-M5 (Mark One "card writes"); I here |
| 3 | Option 2 + **limit lifted in RAM**: write 0x7FFFFFFF to (40) at 0x605B1D44 after recording starts (data only), and restart before 30 min, because the muxer's own stop hung the E-M5 | One data word per recording | Restart | Sessions as long as the restarts allow; no code changes beyond option 2 | V address (04); I effect |
| 4 | **No card**: the E-PM2 twins of Mark One's 13 hooks: start check 0x7EA929FE (or the stock `sdk mediastatus` override 0xF000), limit (40) in `state_aud_wait` 0x7E6EE106, TIME_LIMIT check 0x7E6EE006, ulMaxRecTime 0x7E6D82EF, both writers (option 2), IMDF 50/51/56 at 0x7E6D7491/0x7E6D74D2/0x7E6D750B (the reservation must also populate the fields the muxer reads), QT_FILE open/seek/tell/read in 0x7E6D6B40's handlers (seek 0x7E6D7166, read 0x7E6D723D, get pos 0x7E6D7325), and QT remove (U) | About 12 code hooks in segment 1 and 1 in segment 2; test in RAM first | Restart in RAM; as a flash build, touches segment 1, the costliest region | No card needed | V sites listed; U the stand-in values for IMDF 50 |
| 5 | Flash build of option 2 behind a switch (active only while a USB live session is on): a flag set by the `live` op (overlay B), with both writer sites jumping to a stub | Segment 1 hooks + stub; the hooked code runs only while recording, well after Usr1 (I), though `hookcheck` will flag a segment-1 hook targeting a later region | Card update | Normal movies are unaffected | design |
| 6 | Fake the writes higher up, in AFile Sink 0x7EEA2DFC (segment 3) | Segment 3 hooks at 0x7EEA2E9A/0x7EEA2EC8 | Card update | Avoids segment 1, but StreamWrite is asynchronous: the packet return (0x110A) that frees the encoder's buffer would also need to be faked, or the buffer overflows (BUFFER_LIMIT) | V sites; U packet return |
| 7 | Start the encoder without MOVREC (drive AVSCA from our own task) | New code, seg 3 | Card update | Rewrites the recorder; no evidence it is smaller than option 4 | U |

The stock `sdk mediastatus` override is not enough on its own: without a card, the recorder still calculates a limit of 0 from free space and stops in `state_aud_wait` (V doc), and the IMDF 50 reservation also needs a card (I).

## 4. Unknowns and the probe for each

| Unknown | Smallest probe |
|---|---|
| Which take kind is the movie branch of `isTakeEnable`, and which refusal line a card-less REC hits | Emulator: set a breakpoint on 0x7EA87BFC, press the movie key with and without the lab card, and read d1 (line) |
| Argument count of `sdk mediastatus`, and whether it sets 0x602B1FA4 | Emulator boot lab: send `sdk mediastatus x f000`, read 0x602B1FA4, then send `sdk mediastatus x ffff` |
| Whether the recorder reaches `state_aud_wait` and IMDF 50 in the lab | Emulator: set breakpoints on 0x7E6EE106 and 0x7E6D7491 after pressing the movie key with the lab card (the lab has no encoder, so stop there) |
| Whether memload can patch segment-1 code on a camera (cache) | Folded into the camera probe below: `peek` the bytes back via 0xA0000000+ before pressing REC |
| Whether MOV_FILE's writer is used for MOV clips | Camera probe below: `peek` 0xA05B2204 (its FILE*) during a recording; 0 means unused |
| Whether a card-writes-off recording runs, stops cleanly, and leaves the card's free space unchanged | Camera probe below |
| Whether ERR_SEVERE caused the freezes | We cannot `peek` the trace/state words after the next freeze because the CPU is locked; instead, log `USR_ScaCallback` 0x7E6D8900 codes with a Debug Log hook in a later build |

**First probe (RAM only, card in):** add two new memload targets in `data/cam/allow.json`, each 512 bytes sliced from the flashed image (not stock, in case a spec modified them): QT_FILE at 0x7E6D70A0 and MOV_FILE at 0x7E6F26C0, each with the 7-byte patch above. Run the lab check first (like `scripts/ramlab.mjs`: verify the bytes match and that calling into 0x7E6D70A0 returns its size without writing). On the camera after power-on, load both targets, `peek` them back, note free space, run `live` with the H.264 source for 60 s, and stop. Then verify that the stream ran, the recording stopped without error, free space is unchanged, and the new MOV file is 0 bytes. Powering off undoes the change. If memload cannot be used for segment 1, the same test will need a developer `poke` op (PLAN.md 0x9485) in overlay B, which also enables options 3 and 4 in RAM.

## 5. Emulator and firmware results (2026-12-11, later the same day)

Lab: `scripts/noclab.mjs` on `data/builds/usb-tools-2.json` with a P-mode state; output in `results/noclab.txt`.
Two lab stand-ins, both for parts the lab lacks: `api_rec_Get_Lens_Trouble_Status` 0x7E68ACE4 answers 0 (no lens;
without it every press is refused at line 14680 after the media checks pass), and a divisor of 0 at 0x7E69053A
becomes 1.

| Question | Result | Label |
|---|---|---|
| `sdk mediastatus` | `sdk mediastatus HEX` sets the override 0x602B1FA4 (f000 → 0xF000, ffff → off); `sdk mediastatus x f000` changes nothing (the handler needs exactly three words); with no argument it prints the media summary | V lab |
| Movie press, no card | `isTakeEnable` is entered with kind 1; media state 0x1001; refused with code 0x20007, line 14522 | V lab |
| No card, override 0xF000 | The state check passes; `isMediaFreeMovie` then refuses with code 0x2000A, line 14564. A card-free start needs that check too | V lab |
| With the lab card | Both checks pass, `api_movie_Start_Record_Movie` runs, MOV_TASK gets MOV_CMD_RECORD_START 122 ms after the press; `record_start` never runs | V lab |
| Can the lab record? | No. After RECORD_START the movie task waits on the live-view start, which the lab does not model (spec section 8: no live view, no movies); no frame, encoder or writer code runs. The encoder producing frames while nothing reaches fileif_fwrite can only be shown on the camera | V lab (limit) |
| The write-off patch | `file memload P1.BIN 7e6d70a0 512` and `P2.BIN 7e6f26c0 512` answer `status = 0x0000`; RAM and its uncached view 0xBE6D70A0 equal the blobs; the call sites hold `88`/`8c` + six `cb`. Called directly as `stream_write` calls it (`call 0x7E6D70A0,[d2,d3,a2],16`, 1 MiB, a stand-in file handle), the patched writer returns 0, never enters fileif_fwrite and posts no event; the stock writer enters it once | V lab |
| What close does with the 0-byte file | Not reached in the lab (no recording). The close path (QT_FILE close 0x7E6D7109, IMDF 51 at 0x7E6D74D2) still runs on the camera, since only the write call is changed; Mark One saw an empty clip that plays as "picture error" | U here; V on the E-M5 |
| memload and the instruction cache | The memload handler 0x7E5C3701 opens the file and issues one file-system read (0x7E5B6233) whose destination is the address with `and 0x1FFFFFFF; or 0xA0000000` (0x7E5C383C-0x7E5C3848): the card's data goes to the uncached alias. It calls no cache routine. So RAM holds the new bytes, and an instruction-cache line that already holds the old code stays stale. The lab cannot show this: it invalidates decoded code on every write. The overlay B RAM test (`load_ram_and_peek`, camera 2026-12-11) ran code that had never executed, which is the same condition | V code (no cache routine); I that a cached old line stays stale; V camera for never-run code |
| Is the I-cache stale for 0x7E6D70A0-0x7E6D729F? | That range is QT_FILE's write, close, seek, read and get-position code, reached only from the QT_FILE dispatcher 0x7E6D6B40, that is while a movie records or plays. Loaded after power-on and before any movie, it has not run | V callers; I that nothing else reaches it |
| Is MOV_FILE's writer 0x7E6F274C used for MOV clips? | It serves MOVREC_FILE command 0x80 MEDIA_WRITE (dispatcher 0x7E6F227D). The one sender found is MOV_BRIDGE's AVCHD_MEDIA_WRITE handler 0x7E6CEE28 (`mov 128,d0` at 0x7E6CEE90), and AVCHD cannot be chosen on the E-PM2 (10c §1). H.264 MOV writes go through QT_FILE (0xA0/0xB0 → 0x7E6D6B40). So only P1.BIN is needed; the camera probe checks that MOV_FILE's handle 0x605B2204 stays 0 | V code; I (other senders of 0x80 not excluded) |
| Do the blobs depend on the build? | The 512 bytes at 0x7E6D70A0 and 0x7E6F26C0 equal stock in usb-tools-2; Disable IBIS (`no-ibis`, `no-ibis-menu`) touches neither range | V |

**The camera probe:** `scripts/writesoff.py OUT P1.BIN [CARD]` (research code), with target `movie-writes-off-1`
(0x7E6D70A0, 512 bytes, sha256 `0a0678816972a19514b208537802be123f86917f126295cebd8910c3d23ed46e`) added to
`data/cam/allow.json`. With the camera freshly switched on, usb-tools-2, a card holding `EPM2RAM.BIN` = P1.BIN, and
the card mounted on the computer, it notes the free bytes and MOV files, unmounts the card, sends `file cd /` and the
memload through `camshell.Guard`, reads the bytes back with `peek` (stops on a difference), starts live view,
records 60 s with `camh264.recording` (the guarded movie-button sequence), samples the frame count, limit, pool word,
both file handles and `sdk api F20 2` every 5 s, checks at 30 s that the stream changes, and after the session
compares free bytes and the new MOV file's size. Switching the camera off undoes the patch.
