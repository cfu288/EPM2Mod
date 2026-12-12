# A 720p source for USB live view (desk research, 2026-12-11)

The owner's goal is up to 720p at 24 fps or higher, with the computer doing the processing and the camera sending as little data as possible. The current source—a 720 x 480 packed YUYV video page—cannot reach that target: raw 720p YUYV takes 1,843,200 B per frame, so the measured `peek` rate of 22.6 MB/s (usb-tools-1) tops out at 12.3 fps. This note investigates compressed or larger sources on the E-PM2 (firmware 1.6). None of these findings have been tested on a camera. Labels: **V** verified in the v1.6 firmware bytes (`build/map/`), **V doc** verified from an earlier note in this repo, **I** inferred, **U** unknown.

Prior art: Mark One (superhighfives/mark-one, MIT; ideas credited, no code taken) streams the E-M5's 1080p H.264 movie stream from RAM while the camera is recording, as documented in the "1080p frames while recording a movie", "Recording without a card", and "Exact frame boundaries" sections of its NOTES.md. Because the E-M5 runs the same movie code family (the same AVSCA middleware, `[MOV_DEBUG]` dump, and allocator layout), its findings serve as the basis for the inferences below.

## 1. Answer

**Recommended source: the movie encoder's H.264 stream in MOV HD Fine (1280 x 720, 29.97 fps, 13 Mb/s), read from RAM with the existing `peek` while the camera records.** It requires 1.6 MB/s, or 7 % of the measured link. 1080p (MOV Full HD Fine, 20 Mb/s) requires 2.5 MB/s and fits as well. Every other source above 480 lines is uncompressed and tops out at 5 to 16 fps over this link.

## 2. The H.264 encoder output (question 1)

| Point | Finding | Label |
|---|---|---|
| Movie modes | MOV H.264 Full HD Fine/Normal 1920 x 1080 at 20/17 Mb/s, HD Fine/Normal 1280 x 720 at 13/10 Mb/s, all 29.97p; AVI Motion JPEG HD 720p and SD 640 x 480. This body has no AVCHD and no 24p | V doc (`experiments/2026-11-12-hardware/01-public-sources.md`, official table; rates match 0x7E6EE4A2) |
| Stream format | High profile @ 4.1, CAVLC, I + P frames only, GOP 15 (an IDR every 0.5 s), 1 reference, 1 slice, progressive, with custom 4x4 scaling lists | V doc (`04-mov-clip-analysis.md`, parsed from a clip) |
| Peak cap | The encoder rejects peak bitrates above 24,000,000 b/s (`cmp 24000000` at 0x7EEA33CB) | V doc (`02-sd-and-encoder.md` B3) |
| Largest frame | 0x7EEA34E7 returns the per-frame buffer size based on width: 1920 → 783,424 B (0xBF440, the same placeholder Mark One saw in the E-M5's frame table), 1280 → 345,664 B, otherwise 115,264 B | V |
| Recording pool | 0x7E6C4C41 selects the pool from the movie kind byte: 1 → playback (0x7E6F287B), 3 → MOV (0x7E6F36BD), 2 → AVCHD (0x7E6F38B8). Both recording pools start the bump allocator 0x7E6F2B6E at **0xA52B2400** (316,790,208 B) and allocate **id 89 "AV middle Work", 20 MiB, first** | V |
| Where the stream is | Id 89 spans 0xA52B2400-0xA66B2400. Because the allocator aligns only ids 82, 1, and 2, id 89 begins right at the pool base. On the E-M5, Mark One found the H.264 ring header `{1, 0xA52B1C00, 0x1400000, 0xA66B1C00}`: a 20 MiB (0x1400000) region at that model's pool base, holding video at the start (about 2.8 MB, ~45 frames) followed by audio. The E-PM2 stream ring should therefore sit at the start of id 89 | V (allocation), I (that it is the ring) |
| Pool table | The allocator stores {address, size} per id at 0x605B22DC + 8·id: id 89 is at 0x605B25A4 and id 82 is at 0x605B256C (uncached 0xA05B25A4 / 0xA05B256C, within `peek`'s range) | V |
| Frame list | On the E-M5, the Video Encode plug-in maintains 60 sample objects of 244 B each (address, size, timestamp, number). Because these are written through the CPU cache, uncached reads lag by up to 430 ms and the reported size is one byte too long. Mark One's first streamer parsed the Annex B stream directly (access unit delimiter, then SPS/PPS on IDRs) and used the table only as a hint; its later firmware hook copies each completed frame into its own uncached list. On the E-PM2, the Video Encode plug-in is at 0x7EEA85B2 (engine 0x7EEA32CA) in segment 3. The E-PM2 equivalents of the sample table and the "frame done" leaf were not found in this pass | V (plug-in address, doc), U (table address, leaf) |
| Encoder without a card | On the E-M5, the camera refuses REC without a card (media state 0x1001 in the movie start check), and Mark One needed 13 hooks to record with no card and skip writing. No E-PM2 test exists | I (E-PM2 same), U |
| Limits | MOV recording stops at 29 min (22 min for Full HD Fine) or 4 GB. This repo already documents the 1740 s cap site (0x7E6EDF20, `experiments/2026-11-12-hardware/06-bitrate-and-limit.md`) | V doc |
| When the pool exists | The pool is initialized on the movie record start path (0x7E6C4C41, reached through a table rather than a direct call). Whether it remains allocated in movie standby is U; Mark One read the ring only while recording | I (recording only) |

What a patch would touch, ranked by the cost of a mistake ([rank by recoverability](../../docs/dev/feasibility.md)):

1. **None (first version).** With a card in the camera and recording started by the owner, the host follows the ring using `peek`. The clip is written to the card as usual.
2. **Segment 3:** a frame-list hook in the Video Encode plug-in (0x7EEA....), matching Mark One's `frames.s`, to record exact frame boundaries in an uncached list. A mistake here can be recovered with a card update.
3. **A new PTP op in the overlay B tail** (the same location as `peek`): trigger REC from the computer (Mark One posts the REC key code to the key queue). The E-PM2 key-post function is U.
4. **Segment 1 (last):** recording without a card and without card writes. The writers (`[QT_FILE] stream_write` 0x7E6D6F07 → `fileif_fwrite` 0x7E5C5339, V doc) and the 29-min cap live in segment 1 (0x7E4FE000-0x7E731584), which is loaded into memory when an update starts.

## 3. The HDMI output buffer (question 2)

| Point | Finding | Label |
|---|---|---|
| Buffers | Registered as `VideoHdmi` by 0x7E578115: 0xBBA01F00, 4,147,200 B, 1920 x 1080. The movie debug dump 0x7E6D1E50 lists three buffers: 0xBBA01F00, 0xBBDF6700, and 0xBC1EAF00, each 4,147,200 B (2 B per pixel, YCbCr 4:2:2) | V |
| Without a cable | The memory sits at a fixed address and is always reserved. Whether anything writes to it without a cable is U; on the E-M5, calling `changeOutLine(HDMI)` without a cable returned 0xF0000001 and left the buffers untouched. The E-PM2 manual states: "You cannot shoot pictures or movies when the HDMI cable is connected" | V (address), I (empty without cable), V doc (manual) |
| Use for this goal | None: transferring a raw 1080 4:2:2 frame at 22.6 MB/s yields 5.4 fps | V (arithmetic) |

## 4. Other live-view-fed buffers above 480 lines (question 3)

| Buffer | Size and format | Rate at 22.6 MB/s | Label |
|---|---|---|---|
| Video pages `M_VIDEOBASE` 0xBD73E000, `M_VIDEOBASE2` 0xBD8BE000, `M_VIDEOEXTBASE` 0xBD5BE000 | 1024 x 768 x 2 allocated; live view fills 720 x 480 on the rear screen. With an accessory EVF, the page may use the EVF size (on the E-M5, 800 x 600 on its EVF) | 14 fps at 1024 x 768 | V (addresses, 0x7E6D1E50), I (EVF size), U (E-PM2 with VF-2/VF-4) |
| Record YC ring, id 82 | 19 NV12 frames of 3,133,440 B (1920 x 1088); in 720p the encoder receives Y + 921,600 for UV, totaling 1,382,400 B per frame. Computed base in the MOV pool: 0xA69D6E00. Recording only | 16 fps (720p), 7 fps (1080) | V (sizes, allocation order), I (base at run time) |
| FNR reference id 98, movie Bayer slots 0xBC60A340 | 4:2:2 reference at output size; packed 1600 x 1148 sensor data | Under 10 fps, and Bayer data requires full processing | V doc (`2026-11-19-movie-sampling/NOTES.md`) |
| AVI Motion JPEG HD | 1280 x 720 JPEG per frame, about 1:12 compression (about 150 KB, about 4.6 MB/s at 30 fps); buffer location U; limited to 7 min / 2 GB per clip | ~30 fps | V doc (mode), I (size), U (buffer) |

## 5. What the H.264 route needs on top of usb-tools-1 (question 4)

| Point | Finding | Label |
|---|---|---|
| Bandwidth | 720p: 13 Mb/s = 1.63 MB/s (54 KB per frame); 10 Mb/s = 1.25 MB/s. 1080p: 20 Mb/s = 2.5 MB/s (83 KB per frame); the 24 Mb/s cap = 3.0 MB/s. Compare this with raw 720p YUYV at 24-30 fps, which requires 44-55 MB/s. The frame rate is fixed at 29.97 | V (arithmetic) |
| `peek` as is | Sufficient for a first version: both the ring (0xA52B2400) and the pool table (0xA05B25A4) fall within its 0x80000000-0xBFFFFFFF window, and each read can fetch up to 2 MiB. The host reads forward from the last position it saw, a few hundred KB at a time, and splits frames at access unit delimiters (00 00 00 01 09), just as Mark One's `stream.py` did. A frame is confirmed complete when the next delimiter arrives (one frame of delay). Per-read latency for small reads over our PTP-in-SCSI transport is U | V (range), I (method), U (latency) |
| `live` | Live view with the cable connected runs in PC shooting mode (status 50 → `startCameraControl`). Whether the camera's REC button can start recording there is U. Movie mode is not required if REC records from any shooting mode (the E-PM2 has a movie button; the manual was not checked here) | U, I |
| New op later | A `rec` op (press and release the REC key) for hands-free starts, plus the segment-3 frame-list hook for exact boundaries. Both can be tested in RAM first if a developer build includes `poke` and `run` (PLAN.md 0x9485/0x9486) | design |
| Host | Decode one frame at a time with libavcodec (PyAV): Mark One measured about 1.5 ms per 1080p frame and found that the ffmpeg/ffplay command line buffers about 20 frames. VideoToolbox requires exact frame boundaries (a trailing byte caused it to fail with -12909). Rewrite the SPS to add bitstream restriction (no reordering) so decoders use a one-frame buffer, and start decoding on an IDR (every 15 frames) | V doc (Mark One), I (same for this stream: same encoder family and SPS shape) |

Risks:

- **Latency**: Mark One measured about 200 ms from scene to screen on the E-M5 (due to the encoder and GOP, not the link). (V doc)
- **Recording limits**: The stream stops at 29 min (22 min for Full HD Fine) or 4 GB, and the card fills up. The host must restart recording, and Mark One found that the E-M5 ignores REC for 1-1.5 s while finishing a stop. (V doc, I for the E-PM2)
- **Wrong ring guess**: If id 89 is not the stream ring, the first probe will reveal this immediately (no start codes), and the search will expand to the entire MOV pool. (U until the probe)
- **Lag over a lap**: The video portion of the ring holds about 1.5 s on the E-M5; if the host falls behind, it will read overwritten data and must resync at the next IDR. (I)
- **No card**: Recording requires a card until a segment-1 patch is made, which is the costliest area to modify. (I)
- Settings that reduce the movie frame rate (art filters in movies) also lower the stream rate. (U for the E-PM2)

## 6. The first probe (usb-tools-1, no new build)

The emulator cannot help here because it has no sensor, image engine, or encoder, and the pool is only built on the recording path. Here is the smallest camera probe using the build already on the camera:

1. Set the movie record mode to MOV HD Fine (the path will be taken from the camera manual for the owner's sheet). Insert a card, connect the cable, and start `live`.
2. Press the camera's REC button and observe whether recording starts while the cable is connected (this answers the `live` question).
3. While recording, run from the host: `peek` 0xA05B25A4 and 0xA05B256C (8 B each, giving the address and size of id 89 and id 82), then read 4 MiB starting at 0xA52B2400 (two 2 MiB reads, the `peek` maximum) twice, 0.5 s apart.
4. Stop recording.

Expected result: id 89 = {0xA52B2400, 0x01400000}; the first megabytes contain access unit delimiters along with SPS (00 00 00 01 67 64 ...) and PPS every 15 frames; and the data advances by about 0.8 MB between the two reads. The host saves the captured bytes, and running `ffprobe` on the split frames should report 1280 x 720 H.264 High. Other outcomes: if no start codes appear, the ring is located elsewhere in the pool (the next probe will read 0xA52B2400-0xB80CF9C0 in 2 MiB steps and search it); if REC is refused with the cable connected, the next build will need the `rec` op or a different start route.
