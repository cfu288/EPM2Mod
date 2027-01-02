# Olympus generations and mod capabilities

This reference compares Olympus camera generations by their hardware and features. Olympus bodies (camera models) share one main processor family and a common firmware design across TruePic generations, where TruePic is Olympus's name for its image processor. Because of that shared base, you can often port a feature from a newer body or another mod project to an older camera.

Suppose you see a feature on a newer Olympus camera and want to know if the E-PM2 can run it, or you mod another body and want to see what is already known. Check the feature matrix below to see whether that feature ships in stock firmware, comes from a mod, is possible but unbuilt, or hits a hardware limit. Then use the generation table to find donor bodies that share the closest hardware and code layout.

For proven E-PM2 hardware limits, read [feasibility.md](../dev/feasibility.md). For links to external mod projects, see [landscape.md](landscape.md). For what EPM2Mod already implements, check the feature list in [README.md](../../README.md).

## Evidence and sources

Updated 2027-01-01. Much of this data comes from other mod projects and camera manuals rather than our own hardware tests, so each claim carries an evidence label.

- **V** read in firmware, measured, or in a maker manual
- **X** stated by another project or source
- **I** inferred
- **?** unknown

Sources:

- `emulator/om-emu/docs/model-survey.md` (32 firmware files from OM's update server, E100 to E148)
- `emulator/om-emu/docs/a53-spec.md` (second processors)
- `experiments/2026-11-15-feature-survey/mods-and-web.md` (external mods)
- `experiments/2026-11-11-caduceus-review/05-imaging-pipeline-and-limits.md` (E-PM2 pipeline limits)
- [OM SYSTEM TG-7 specifications](https://explore.omsystem.com/gb/en/tg-7) (image processor: TruePic VIII)

Hardware rows (video, shutter, and Wi-Fi) come from manuals and reviews rather than firmware disassembly.

## 1. The generations

This table groups Olympus cameras by TruePic processor generation and summarizes their firmware layout, processors, imaging hardware, and existing mods. All 32 surveyed firmware files (2012 to 2025) share one container format and one main CPU family, Panasonic MN103/AM33 (**V**).

| Generation (years) | Bodies (firmware code) | Firmware size and layout | Processors | Imaging pipeline | Video and sensor | Mods that exist |
|---|---|---|---|---|---|---|
| **TruePic VI** (2011–13) | E-PL5 (E100), **E-PM2 (E101)**, E-PL6 (E112), E-P5 (E108), STYLUS 1 (E111), TG-2 (E106). E-P3, E-PL3, E-PM1, and E-M5 are not in the survey | 13.5–15 MiB main block. Load address differs per body (E-PM2 0x7E421020). Not compressed. No OSD (on-screen display) graphics engine (V) | Two MN103 cores (V on E-PM2: the log has CPU 0 and CPU 1). Clock 162 MHz (I, [clock notes](../../experiments/2026-12-29-olympus-cpu-clocks/NOTES.md), which cover every generation). No network processor | Tone curves, saturation, 6-axis color. A 12-region color stage that only stills use, not live view (V). No 3D LUT (lookup table) (V). Effects only through the art-filter chain. E-P5 has Color Creator in its menus (X) | 1080 30p, H.264 at 20 Mb/s, no file splitting (V). Mechanical shutter only. No Wi-Fi, except the E-P5 (X) | This project (E-PM2). fenykl: card loader, peaking, on-screen data (E-PL3). An AF patch on the E-P5 |
| **TruePic VII** (2013–16) | E-M1 (E109), E-M10 (E113), E-PL7 (E115), E-PL8 (E126), TG-4 (E121), A01 (E117). **E-M5 II (E118), E-M10 II (E120), PEN-F (E122)** | 17–20.4 MiB. The three in bold share the OM-1's load address, 0x60021020: the first bodies whose code resembles today's (V). OSD engine present | Three MN103 cores (V), 192 MHz (I). The PEN-F runs everything on the MN, networking included (X) | PEN-F: Color and Mono Profiles with a 12-color editor (X) | 1080 60p (the E-M5 II adds 77 Mb/s intra-frame) (X). Electronic shutter on the later bodies (X). Wi-Fi (X) | PEN-F 12-color HSL (fishcu). E-M10 plugin loader (em10-fw). E-M10 looks with HSL (om10mi-mods). Movie-limit patches (ABel) |
| **TruePic VIII** (2016–23) | E-M1 II (E125), E-M1X (E134), E-M10 III (E130), E-M10 IV (E140), E-PL9 (E133), E-M5 III (E137), E-P7 (E142), TG-5 (E129), TG-7 (E145) | 19.5–26 MiB. Load address 0x60021020, 0x60020020, or 0x60400020 (V) | Three MN103 cores (V), 288 MHz (I), plus a Cortex-A9 for networking (ITRON on the E-M1 II and E-M10 III, Linux on the rest) (X) | E-P7: color profile engine, with a hidden log curve that a mod exposed (X). Pro Capture and focus stacking on the E-M1 II and E-M1X (X) | 4K 30p (X). Fast electronic readout (X) | Caduceus E-P7, the most complete look mod. Live ND port and focus stacking on the E-M5 III. db firmware. Movie limit |
| **TruePic IX** (2020–25) | E-M1 III (E139), OM-5 (E144), OM-5 II (E148) | 23.7–26 MiB. The E-M1 III and OM-5 store compressed code sections (V), which makes patching harder (I) | Three MN103 cores (V), 288 MHz (I), plus a Cortex-A9 running Linux (X) | Live ND, handheld high-res, OM-Log (X) | 4K, OM-Log (X) | OMKit and caduceus-om5 (OM-5 II). E-M1 III Mod Builder. open-em1m3 (E-M1 III). db firmware |
| **TruePic X** (2022–25) | OM-1 (E143), OM-1 II (E146), OM-3 (E147) | 32 MiB. Resources compressed. New hardware register map (V) | Four MN103 cores (V), 576 MHz (I), plus a Cortex-A53 running Linux 4.14: Wi-Fi and the handheld high-res math, with NEON (X) | Color and Mono Profiles with Color Creator. Hardware grain that a mod can reuse (X) | Stacked sensor, 4K 60p 10-bit, OM-Log400 (X) | Caduceus OM-3 (loads a code block from the card). USB tethering. Games. db firmware |

## 2. Features by generation

This matrix tracks which features exist in stock firmware, which ones mods have added, and which ones hit hardware limits across generations. Stock values come from a manual and review survey (2026-11-27, 2026-12-05, and 2027-01-01), where each page number links to the body's manual and the E-M5 is grouped under TruePic VI (**I**).

Key:

- **Stock.** Present in stock firmware (`on:` lists specific bodies when not universal).
- **Mod.** Added by the named project.
- **Not done.** Required hardware or firmware parts exist and no mod implements it yet.
- **Not possible.** Required hardware or pipeline stage is missing (with evidence).
- **Unknown.** No source settles it (lists the smallest test).

Each cell ends with its evidence label (`V`, `X`, or `I`).

| Feature | Needs | VI | VII | VIII | IX | X |
|---|---|---|---|---|---|---|
| Film simulations | Data edits to tone, saturation and colour tables; a menu entry that holds them | **Mod:** EPM2Mod (E-PM2), in the ART entries (V) | **Mod:** [om10mi-mods][om10mi], [em10-fw][em10fw] (E-M10) (X) | **Mod:** [Caduceus][cad-ep7] (E-P7) (X). [epl9-lab][epl9]: not camera-tested (X) | **Mod:** [Caduceus OM-5 II][cad-om5], [OMKit][omkit] (OM-5 II) (X) | **Mod:** [Caduceus OM-3][cad-om3], [Nostalgia-OM][nostalgia] (OM-3); [db firmware][db] Quasi LUT (OM-1, OM-1 II, OM-3) (X) |
| 12-colour editing in photos | A 12-region hue, saturation and lightness stage; data for it or an editor | **Mod:** EPM2Mod (E-PM2), hue, saturation and luminance of eight colors, in RAW Data Edit only ([guide](../guide/raw-edits.md#change-one-color), [camera log][log-rawedit]) (V) | **Stock on:** PEN-F, saturation only (V). **Mod:** [PEN-F HSL][penf] (PEN-F), [om10mi-mods][om10mi] (E-M10) (X) | **Stock on:** E-P7, saturation only (V). **Mod:** [Caduceus][cad-ep7] adds hue and lightness (E-P7) (X) | **Mod:** [Caduceus OM-5 II][cad-om5]; [OMKit][omkit] saturation (OM-5 II). No stock Color Profile on the OM-5 II ([Caduceus OM-5 II][cad-om5]) (X) | **Stock on:** OM-3 (X, [BODIES][bodies]). **Mod:** [Caduceus OM-3][cad-om3]; [db firmware][db] Quasi LUT (OM-1, OM-1 II, OM-3) (X) |
| 12-colour editing in live view and movie | The 12-region stage in the live-view and movie pipe | **Not possible:** missing the stage in live view and movie; it runs in the stills pipe only (stage 0x7E76C3C8, pipe A) ([feasibility](../dev/feasibility.md)) (V) | **Stock on:** PEN-F (V). **Mod:** [om10mi-mods][om10mi], live view and JPEG (E-M10) (X) | **Stock on:** E-P7 (V). **Mod:** [Caduceus][cad-ep7] hue and lightness in live view, its own movie profile (E-P7) (X) | **Mod:** [OMKit][omkit], stills, live view and video from the still modes (OM-5 II) (X) | **Stock on:** OM-3 (X). **Mod:** [Caduceus OM-3][cad-om3], live view (OM-3) (X) |
| Looks or code loaded from the card | File routines, a hook at a safe moment, free code space | **Mod:** EPM2Mod look pack (E-PM2) (V); [fovea][fovea] plugin loader (E-PL3) (X) | **Mod:** [fenykl][fenykl] code loader (E-M10 II); [em10-fw][em10fw] plugins (E-M10) (X) | **Mod:** [Caduceus][cad-ep7] looks (E-P7); [emudojo][em1ii] looks, no release (E-M1 II) (X) | **Mod:** [OMKit][omkit] code modules and presets; [Caduceus OM-5 II][cad-om5] looks (OM-5 II) (X) | **Mod:** [Caduceus OM-3][cad-om3] looks and a code block (OM-3); [db firmware][db] 8 LUT slots (OM-1, OM-1 II, OM-3) (X) |
| Focus peaking | CPU access to the live-view buffer, an overlay, CPU time per frame | **Stock on:** E-P5 ([feasibility](../dev/feasibility.md)) (X). **Mod:** EPM2Mod (E-PM2) (V); [fovea][fovea] (E-PL3) (X) | **Stock** (V) | **Stock** (V) | **Stock** (V) | **Stock** (V) |
| Live ND | A continuous series of electronically read frames, an averaging buffer, RAM | **Unknown:** whether the sensor ends an exposure by read-out. Test: two RAW pictures of a plain wall, Live Time 0.5 s against a normal 0.5 s ([anti-shock notes][antishock]) (I) | **Mod:** [PEN-F Live ND][pnd], 4 or 8 frames from one press (PEN-F) (X). Electronic shutter is also stock on the E-M5 II and E-M10 II (I) | **Stock on:** E-M1X (V). **Mod:** [Caduceus][cad-ep7] ND3, ND4 by Multiple Exposure, one press per frame (E-P7); [olympus-firmware-notes][em5iii] ND2–ND16, end of capture hangs (E-M5 III); [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) (E-M10 IV); [Olymging Recipe](https://github.com/gguram/Olymging_Recipe), ND8 checked on a camera (E-M1 II) (X) | **Stock** (V). **Mod:** [Caduceus OM-5 II][cad-om5] ND32, ND64 (OM-5 II) (X) | **Stock** (V) |
| Silent (electronic) shutter | The sensor starts and ends the exposure by read-out | **Unknown:** the same wall test as Live ND. The read-out takes 24.3 ms, so a strong rolling effect (V, [modern features][modern]) | **Stock on:** E-M5 II, E-M10 II, PEN-F (V). E-M10: **Not done** (I) | **Stock** (V). **Mod:** [db firmware][db] Hybrid shutter, mechanical to 1/8000 s then electronic (E-M1X, E-P7) (X) | **Stock** (V). **Mod:** [db firmware][db] Hybrid shutter (E-M1 III, OM-5, OM-5 II) (X) | **Stock** (V). **Mod:** [db firmware][db] Hybrid shutter, shutter sounds (OM-1, OM-1 II, OM-3) (X) |
| Pro Capture | An electronic-shutter burst, a ring buffer in RAM, a half-press hook | **Unknown:** the same wall test as Live ND (I) | **Mod:** [fenykl][fenykl] pre-capture, 6 frames (E-M10 II) (X). Others: **Not done:** needs a ring buffer of electronic frames (I) | **Stock on:** E-M1 II, E-M1X, E-M5 III (V). **Mod:** [Caduceus][cad-ep7] (E-P7); [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) (E-M10 IV) (X) | **Stock** (V) | **Stock** (V). **Mod:** [db firmware][db] extra SH2 rates (OM-1) (X) |
| High Res Shot | A sensor-shift unit that holds sub-pixel offsets, electronic shutter, merge code | **Unknown:** the IS is 2-axis (V, manual). Test: command a static IS offset through the H8 stabiliser controller and measure the shift on a tripod target ([modern features][modern]) (I) | **Stock on:** E-M5 II, PEN-F (V) | **Stock on:** E-M1 II, E-M1X (handheld too), E-M5 III (I). **Mod:** [Caduceus][cad-ep7] (E-P7); [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) (E-M10 IV) (X) | **Stock** (V). **Mod:** [E-M1 III Mod Builder][em1iii] handheld with manual and fill flash (E-M1 III) (X) | **Stock** (V) |
| Longer movie limit | Timer constants; file splitting past 4 GiB | **Not done:** the bit-rate patch (32 Mb/s for 1080 Fine) was flashed in a debug build on 2026-11-19: every clip played, with a small gain (a Fine clip came out at 18.7 Mb/s); it is in no pinned build ([camera log][log-bitrate]) (V). The 7200 s time-limit patch is written, and no flash of it is recorded ([hardware][hw]) (V). One file only, at most 4 GiB (FAT32) ([hardware][hw]) (V) | **Mod:** [om10mi-mods][om10mi] 59:50 (E-M10); patches of the mu-43 thread (PEN-F, E-M5 II) ([analysis][hacks]) (X) | **Mod:** [Caduceus][cad-ep7] 9 h (E-P7); [em1x-mod][em1x] (E-M1X); mu-43 patch (E-M1 II) ([analysis][hacks]) (X) | **Mod:** [E-M1 III Mod Builder][em1iii] (E-M1 III) (X) | **Stock:** 3 h per file on SDXC, then more files ([OM-1 II manual][om1ii-movie]) (V) |
| Log or flat movie profile | A tone curve that the movie pipe applies | **Not done:** no hidden log curve (V); film simulations apply in movie (V, `stock-films`), so a flat curve in an ART entry is a data edit, in 8-bit H.264 (I) | **Mod:** [em10-fw][em10fw] FLAT (E-M10) (X) | **Stock on:** E-M1 II (fw 3.0), E-M1X (V). **Mod:** [Caduceus][cad-ep7] hidden 8-bit log curve (E-P7) (X) | **Stock** OM-Log400 (V) | **Stock** OM-Log400 (V) |
| 10-bit movie | 10-bit read-out path, a 10-bit encoder (H.265 or H.264 High 10), card speed | **Unknown:** the stream is 8-bit H.264 High at Level 4.1; the encoder's ceiling is not known ([hardware][hw]) (V). Test: search the encoder set-up for a bit-depth or High 10 field (I) | **Unknown:** no body records 10-bit (V). Same firmware search (I) | **Unknown:** as VII | **Unknown:** as VII | **Stock:** 10-bit H.265 (V) |
| Per-pixel effects (grain, halation, glow) | CPU time per photo, or a hardware stage; a hook after development | **Stock:** grain in the Grainy Film art filter only (V). **Mod:** EPM2Mod (E-PM2), Grain and Mist, a mist-filter glow, in RAW Data Edit only ([guide](../guide/raw-edits.md), [camera log][log-rawedit]) (V) | **Stock on:** PEN-F, grain in Monochrome Profiles ([modern features][modern]) (V). **Mod:** [em10-fw][em10fw] film looks with grain, 3–16 s per photo (E-M10) (X) | **Mod:** [Caduceus][cad-ep7] grain, a few seconds per photo; halation, 1–2 s (E-P7) (X) | **Mod:** [OMKit][omkit] grain, bloom, halation on stills (OM-5 II) (X) | **Stock on:** OM-3, hardware grain in mono, no delay (X). **Mod:** [Caduceus OM-3][cad-om3]; [db firmware][db] colour grain (OM-1, OM-1 II, OM-3) (X) |
| Wi-Fi features | A radio; a network processor on VIII and later | **Stock on:** E-P5 (X). Others: **Not possible:** missing a radio (V, E-PM2 manual); FlashAir card transfer works (V) | **Stock** (V) | **Stock** (V). **Mod:** [db firmware][db] 5 GHz (E-M1X) (X) | **Stock** (V). **Mod:** [db firmware][db] 5 GHz (E-M1 III, OM-5) (X) | **Stock** (V). **Mod:** [db firmware][db] 5 GHz (OM-1, OM-1 II), phone LUT editing (X) |
| Tethered shooting | USB with PTP capture handlers | **Mod:** EPM2Mod (E-PM2), to a Mac ([guide](../guide/tethered-shooting.md)) (V). Others: **Not done:** USB 2.0 device present; PTP has no capture handler ([mods and web][survey]) (V) | **Stock on:** E-M1 (fw 2.0), E-M5 II ([OM Capture][omcapture]) (X) | **Stock on:** E-M1 II, E-M1X ([OM Capture][omcapture]) (X) | **Stock on:** E-M1 III ([OM Capture][omcapture]) (X) | **Stock on:** OM-1, OM-1 II ([OM Capture][omcapture]) (X). **Mod:** V22 patch, USB live view (OM-3) ([analysis][tether]) (X) |
| Playback during tethering (the playback button shows photos with the USB cable in) | The playback button opens photos in place of the print screen | **Mod:** EPM2Mod (E-PM2) ([guide](../guide/tethered-shooting.md#check-your-photos-on-the-camera), [camera log][log-nr3]) (V). Others: no tethering | **Unknown:** the E-M5 II manual does not say ([p. 177][m-em5m2]). Test: press the playback button during tethering | **Unknown:** the E-M1X manual does not say ([p. 622][m-em1x]). Same test | **Unknown:** the E-M1 III manual does not say ([p. 275][m-em1m3]). Same test | **Unknown:** the manuals of the OM-1 ([p. 284][m-om1]) and OM-1 II ([p. 462][m-om1m2]) do not say. Same test |
| Webcam over USB | Live video over USB, and a camera driver on the computer | **Mod:** EPM2Mod (E-PM2), on a Mac ([guide](../guide/webcam.md), [camera log][log-webcam]) (V) | **Stock on:** E-M1, E-M5 II, with Olympus's computer program ([9to5Mac][omdwebcam]) (X) | **Stock on:** E-M1 II, E-M1X, with the same program ([9to5Mac][omdwebcam]) (X) | **Stock:** E-M1 III, with the same program ([9to5Mac][omdwebcam]) (X); OM-5 ([p. 374][m-om5]), OM-5 II ([p. 424][m-om5m2]) (V) | **Stock on:** OM-1 II ([p. 466][m-om1m2]), OM-3 ([p. 443][m-om3]) (V). Not in the OM-1 manual (V) |
| Star tracking | An IBIS that can be steered, roll included; a gyro; the sky's position (plate solving) | **Unknown:** the 2-axis IS has no roll axis (V, manual). Test: the static IS offset of High Res Shot (I) | **Not done:** needs a port of the tracking code; 5-axis IS on the E-M5 II, E-M10 II, PEN-F (I) | **Not done:** as VII; the A9 network processor runs Linux except on the E-M1 II and E-M10 III (I) | **Not done:** as VIII (I) | **Mod:** [OM Startrack][startrack] (OM-1, OM-1 II), uses the A53 Linux, Bluetooth and a phone plate solver (X) |
| Aperture ring of Panasonic lenses ([issue #3][i3]) | Parse the lens's ring report; feed it to exposure in A and M | **Not done:** [db firmware][db] has patches for the E-PL5, E-PL6 and E-P5, but its one field report from this generation (E-P5) failed, and their reset hook jumps into the middle of a loop ([notes][pana]) (V). E-PM2: the probe of 2026-11-22 did not show the ring ([notes][pana]) (V). Test: the same probe with an aperture-ring lens on this body. **Mod:** [CadOS](https://github.com/jbierling/CadOS-EM5I), tested with one DJI lens (E-M5) (X) | **Mod:** [db firmware][db] (E-M1, E-M10, E-M10 II, E-M5 II, PEN-F, E-PL7, E-PL8) (X) | **Mod:** [db firmware][db] (all VIII bodies) (X) | **Mod:** [db firmware][db] (E-M1 III, OM-5, OM-5 II) (X) | **Mod:** [db firmware][db] (OM-1, OM-1 II, OM-3) (X) |
| Image stabiliser switched off at start ([issue #7][i7]) | The start-up value that tells the firmware a stabiliser is fitted | **Mod:** a 3-byte patch, tested by the issue's reporter (E-PM2) (X); EPM2Mod's Disable IBIS, camera-tested on a body with a broken stabilizer and released in v2026.11.29-rc.1 (V) | **Not done:** needs the same start-up value found in each body (I) | **Not done:** as VII (I) | **Not done:** as VII (I) | **Not done:** as VII (I) |
| Extra aspect ratios (XPan 65:24, 21:9) | Crop tables for sensor, live view and playback | **Mod:** EPM2Mod (E-PM2), 21:9 and 65:24 in RAW Data Edit only ([guide](../guide/raw-edits.md#crop-to-a-wide-format), [camera log][log-rawedit]) (V) | **Mod:** [Caduceus-EM10II](https://github.com/jbierling/Caduceus-EM10II) (E-M10 II) (X) | **Mod:** [Caduceus][cad-ep7] (E-P7); [emudojo][em1ii], no release (E-M1 II) (X) | **Mod:** [E-M1 III Mod Builder][em1iii] XPan (E-M1 III) (X) | **Mod:** [Caduceus OM-3][cad-om3] XPan, 21:9, 5:4 (OM-3) (X) |
| In-camera focus stacking with any lens | The stock stacker and its lens list, or focus bracketing plus a merge | **Not done:** needs focus bracketing and a merge; neither is in the stock firmware ([feasibility](../dev/feasibility.md)) (V) | **Stock on:** E-M1 (fw 4.0) (X, [mods and web][survey]); Olympus lenses only. **Mod:** mu-43 patch (E-M5 II) ([analysis][hacks]) (X) | **Stock on:** E-M1 II, E-M1X (I). **Mod:** mu-43 patch and [emudojo][em1ii] (E-M1 II); [em1x-mod][em1x], untested (E-M1X); [olympus-firmware-notes][em5iii] (E-M5 III) (X) | **Mod:** [E-M1 III Mod Builder][em1iii] (E-M1 III) (X) | **Mod:** [db firmware][db] (OM-1, OM-1 II, OM-3) (X) |
| Infrared red/blue swap | The hardware 3×3 colour matrix | **Mod:** [db firmware][db] (E-PL5, E-PL6, E-P5, E-M5) (X). E-PL3: **Not done:** [fenykl][fenykl]'s E-PL3 support ended, and [fovea][fovea]'s feature list has no swap (X) | **Mod:** [db firmware][db] (all VII bodies it lists); [fenykl][fenykl] (E-M10 II) (X) | **Mod:** [db firmware][db] (all VIII bodies) (X) | **Mod:** [db firmware][db] (E-M1 III, OM-5, OM-5 II) (X) | **Not done:** [db firmware][db] leaves out TruePic X; needs the colour matrix found (I) |
| Lowest shutter speed for Auto ISO | Exposure code and a menu row | **Mod:** EPM2Mod (E-PM2) (V); [db firmware][db] (E-M5) (X) | **Stock on:** PEN-F (fw 2.0) ([feasibility](../dev/feasibility.md)) (V). **Mod:** [db firmware][db] (E-M10, E-M10 II, E-M5 II) (X) | **Mod:** [db firmware][db] (E-M10 III, E-M10 IV, E-P7); [Caduceus][cad-ep7] (E-P7) (X) | **Stock:** Lowest S/S Setting in ISO-Auto Set (E-M1 III, OM-5 II manuals) (X) | **Stock:** ISO-A Lowest S/S (OM-1 II, OM-3 manuals) (X) |
| Subject detection (neural network) | CPU time per live-view frame on a spare core or processor; an AF hook | **Unknown:** no project states one: [fenykl][fenykl]'s E-PL3 support ended, and [fovea][fovea]'s feature list has no detector (X); CPU time per frame not measured | **Unknown:** no project; CPU time per frame not measured | **Stock on:** E-M1X ([PetaPixel][em1x-bird]) (X) | **Unknown:** no stock body (X, [PetaPixel][em1x-bird] for the E-M1 III); time per frame on the A9 not measured | **Stock** (V) |
| Interval shooting | A timer that releases the shutter and keeps the camera awake; a menu entry | **Stock on:** E-P5 ([p. 69][m-ep5]), E-PL6 ([p. 65][m-epl6]) (V). **Mod:** EPM2Mod (E-PM2), Time Lapse Settings as on the E-PL6 ([guide](../guide/interval-shooting.md), [camera log][log-interval]) (V). E-PL3: **Not done:** not in its Shooting Menu ([p. 107][m-epl3]) (V), not in [fovea][fovea]'s feature list (X) | **Stock:** E-M10 ([p. 83][m-em10]), E-M5 II ([p. 89][m-em5m2]), E-M10 II ([p. 87][m-em10m2]), PEN-F ([p. 91][m-penf]) (V) | **Stock:** E-M1 II ([p. 90][m-em1m2]), E-M10 III ([p. 100][m-em10m3]), E-PL9 ([p. 112][m-epl9]), E-M1X ([p. 172][m-em1x]), E-M5 III ([p. 131][m-em5m3]), E-P7 ([p. 133][m-ep7]) (V) | **Stock:** E-M1 III ([p. 144][m-em1m3]), OM-5 ([p. 209][m-om5]), OM-5 II ([p. 262][m-om5m2]) (V) | **Stock:** OM-1 ([p. 167][m-om1]), OM-1 II ([p. 260][m-om1m2]), OM-3 ([p. 264][m-om3]) (V) |
| Level gauge | An accelerometer with a roll and pitch reading; a live-view display for it | **Stock on:** E-M5 ([p. 39][m-em5]), E-P5 ([p. 24][m-ep5]), E-PL6 ([p. 23][m-epl6]) (V). **Mod:** EPM2Mod (E-PM2), three data edits: the display was in the firmware and the menu row was missing ([guide](../guide/level-gauge.md), [camera log][log-level]) (V). E-PL3: **Not done:** not in its LV-Info list ([p. 109][m-epl3]) (V), not in [fovea][fovea]'s feature list (X) | **Stock:** E-M10 ([p. 38][m-em10]), E-M5 II ([p. 22][m-em5m2]), E-M10 II ([p. 21][m-em10m2]), PEN-F ([p. 23][m-penf]) (V) | **Stock:** E-M1 II ([p. 23][m-em1m2]), E-M10 III ([p. 23][m-em10m3]), E-PL9 ([p. 26][m-epl9]), E-M1X ([p. 84][m-em1x]), E-M5 III ([p. 33][m-em5m3]), E-P7 ([p. 28][m-ep7]) (V) | **Stock:** E-M1 III ([p. 40][m-em1m3]), OM-5 ([p. 42][m-om5]), OM-5 II ([p. 48][m-om5m2]) (V) | **Stock:** OM-1 ([p. 38][m-om1]), OM-1 II ([p. 50][m-om1m2]), OM-3 ([p. 48][m-om3]) (V) |
| ART BKT in RAW Data Edit (one RAW developed in several filters or film simulations) | RAW Data Edit run once for each entry of the ART BKT selection | **Stock on:** E-P5 ([p. 71][m-ep5]) (V). **Mod:** EPM2Mod (E-PM2), one JPEG for each film simulation set to On ([guide](../guide/art-bkt.md), [camera log][log-artbkt]) (V). E-PL3 ([p. 67][m-epl3]), E-PL6 ([p. 67][m-epl6]): **Not done:** not in their RAW Data Edit (V) | **Stock**, one JPEG for each art filter: E-M10 ([p. 85][m-em10]), E-M5 II ([p. 96][m-em5m2]), E-M10 II ([p. 95][m-em10m2]), PEN-F ([p. 100][m-penf]) (V) | **Stock:** E-M1 II ([p. 105][m-em1m2]), E-M10 III ([p. 103][m-em10m3]), E-PL9 ([p. 115][m-epl9]), E-M1X ([p. 284][m-em1x]), E-M5 III ([p. 153][m-em5m3]), E-P7 ([p. 137][m-ep7]) (V) | **Stock:** E-M1 III ([p. 170][m-em1m3]), OM-5 ([p. 250][m-om5]), OM-5 II ([p. 316][m-om5m2]) (V) | **Stock:** OM-1 ([p. 200][m-om1]), OM-1 II ([p. 320][m-om1m2]), OM-3 ([p. 325][m-om3]) (V) |
| ISO LOW (about ISO 100) | An ISO list entry below ISO 200 and the exposure code's floor lowered. LOW meters one stop more than ISO 200 with 0.33 stop more sensor gain ([pull request #43][pr43]) (V, camera 2026-12-07) | **Stock on:** E-P5 ([p. 45][m-ep5]), E-PL6 ([p. 56][m-epl6]) (V); E-M5 from firmware 2.0 ([firmware history][fw-em5]) (X). E-PM2: **Not in a release:** the build `iso-low-4` adds LOW as the E-P5 and E-PL6 have it; camera-tested on 2026-12-07 ([pull request #43][pr43]) (V). The pinned build takes it out (`data/specs/iso-low-off.json`) (V). E-PL3: **Not done:** ISO 200 to 12800 ([p. 111][m-epl3]) (V) | **Stock** LOW: E-M10 ([p. 73][m-em10]), E-M5 II ([p. 54][m-em5m2]), E-M10 II ([p. 53][m-em10m2]), PEN-F ([p. 45][m-penf]) (V) | **Stock** LOW; L64 and L100 on the E-M1 II (firmware update, [p. 197][m-em1m2]) and the E-M1X: E-M1 II ([p. 42][m-em1m2]), E-M10 III ([p. 63][m-em10m3]), E-PL9 ([p. 77][m-epl9]), E-M1X ([p. 181][m-em1x]), E-M5 III ([p. 70][m-em5m3]), E-P7 ([p. 83][m-ep7]) (V) | **Stock** L64 and L100: E-M1 III ([p. 75][m-em1m3]), OM-5 ([p. 98][m-om5]), OM-5 II ([p. 175][m-om5m2]) (V) | **Stock** L80 and L100: OM-1 ([p. 113][m-om1]), OM-1 II ([p. 166][m-om1m2]), OM-3 ([p. 164][m-om3]) (V) |
| Spot metering at the AF point | A spot window that can move on the metering grid; the AF target's position | **Mod:** EPM2Mod (E-PM2), at the selected AF target or the touched point ([guide](../guide/spot-metering.md), [camera log][log-spot]) (V). E-PL3: **Not done:** not in its Custom Menu E ([p. 84][m-epl3]) (V), not in [fovea][fovea]'s feature list (X) | **Stock on:** E-M5 II from firmware 3.0 ([p. 172, 179][m-em5m2]), PEN-F ([p. 109][m-penf]) (V). E-M10 ([p. 93][m-em10]), E-M10 II ([p. 103][m-em10m2]): **Not done:** not in their Custom Menu E (V) | **Stock on:** E-M1 II ([p. 118][m-em1m2]), E-M1X ([p. 537][m-em1x]), E-M5 III ([p. 170][m-em5m3]) (V). E-M10 III ([p. 111][m-em10m3]), E-PL9 ([p. 123][m-epl9]), E-P7 ([p. 147][m-ep7]): **Not done:** not in their Custom Menu (V) | **Stock:** E-M1 III ([p. 193][m-em1m3]), OM-5 ([p. 286][m-om5]), OM-5 II ([p. 174][m-om5m2]) (V) | **Stock:** OM-1 ([p. 112][m-om1]), OM-1 II ([p. 165][m-om1m2]), OM-3 ([p. 163][m-om3]) (V) |
| 1/8000 s mechanical shutter | A shutter whose two curtains keep an even slit at that speed | **Stock on:** E-P5 ([p. 132][m-ep5]) (V). E-PM2: **Not possible:** with the limit raised, two bodies gave about 1/13500 s at the 1/8000 s setting and 0.8 to 1.4 stop less light at one edge of the frame than at the other ([notes §11][ss8000], [feasibility](../dev/feasibility.md#real-limits)) (V). E-PL3: **Unknown:** 1/4000 s stock ([p. 111][m-epl3]) (V); its shutter is not measured. Test: the E-PM2's evenness test | **Stock on:** E-M5 II ([p. 159][m-em5m2]), PEN-F ([p. 166][m-penf]) (V). E-M10 ([p. 144][m-em10]), E-M10 II ([p. 153][m-em10m2]): **Unknown:** 1/4000 s stock (V); their shutters are not measured. Test: as VI | **Stock on:** E-M1 II ([p. 177][m-em1m2]), E-M1X ([p. 656][m-em1x]), E-M5 III ([p. 243][m-em5m3]) (V). E-M10 III ([p. 152][m-em10m3]), E-PL9 ([p. 169][m-epl9]), E-P7 ([p. 188][m-ep7]): **Unknown:** 1/4000 s stock (V); as VII | **Stock:** E-M1 III ([p. 318][m-em1m3]), OM-5 ([p. 453][m-om5]), OM-5 II ([p. 464][m-om5m2]) (V) | **Stock:** OM-1 ([p. 330][m-om1]), OM-1 II ([p. 505][m-om1m2]), OM-3 ([p. 482][m-om3]) (V) |
| Snap focus (Preset MF: a preset focus distance on a button) | A lens command that drives the focus to a distance; a button function | **Mod:** EPM2Mod (E-PM2), experimental: tested on three Olympus lenses, and only as accurate as the distance the lens reports; users report that it fails with four Panasonic lenses (X); released in v2026.12.11 ([guide](../guide/snap-focus.md), [camera log][log-snap]) (V). E-PL3: **Not done:** not in its AF modes ([p. 36][m-epl3]) (V), not in [fovea][fovea]'s feature list (X) | **Mod:** [Olympus-EM5ii-Firmware](https://github.com/yogihybo/Olympus-EM5ii-Firmware) (E-M5 II) (X). Stock: not in the AF modes of the E-M10 ([p. 72][m-em10]), E-M5 II ([p. 51][m-em5m2]), E-M10 II ([p. 51][m-em10m2]), PEN-F ([p. 52][m-penf]) (V) | **Stock on:** E-M1 II ([p. 44][m-em1m2]), E-M1X ([p. 129][m-em1x]), E-M5 III ([p. 81][m-em5m3]) (V). E-M10 III ([p. 72][m-em10m3]), E-PL9 ([p. 79][m-epl9]), E-P7 ([p. 92][m-ep7]): not in their AF modes (V). **Mod:** [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) (E-M10 IV) (X) | **Stock:** E-M1 III ([p. 67][m-em1m3]), OM-5 ([p. 122][m-om5]), OM-5 II ([p. 113][m-om5m2]) (V) | **Stock:** OM-1 ([p. 75][m-om1]), OM-1 II ([p. 103][m-om1m2]), OM-3 ([p. 101][m-om3]) (V) |
| Light Box (two photos side by side in playback) | A playback display that draws two pictures; an entry in the playback information list | **Stock on:** E-PL3 ([p. 33][m-epl3]), E-M5 ([p. 40][m-em5]), E-P5 ([p. 90][m-ep5]), E-PL6 ([p. 86][m-epl6]) (V). **Mod:** EPM2Mod (E-PM2): the display was in the firmware and the menu row was missing ([guide](../guide/light-box.md), [camera log][log-lightbox]) (V) | **Stock:** E-M10 ([p. 105][m-em10]), E-M5 II ([p. 114][m-em5m2]), E-M10 II ([p. 113][m-em10m2]), PEN-F ([p. 124][m-penf]) (V) | **Stock on:** E-M1 II ([p. 127][m-em1m2]), E-M10 III ([p. 116][m-em10m3]), E-M1X ([p. 518][m-em1x]), E-M5 III ([p. 188][m-em5m3]) (V). E-PL9 ([p. 128][m-epl9]), E-P7 ([p. 152][m-ep7]): **Not done:** not in their ▶ Info list (V) | **Stock on:** E-M1 III ([p. 226][m-em1m3]) (V). OM-5 ([p. 332][m-om5]), OM-5 II ([p. 327][m-om5m2]): **Not done:** not in their playback information lists (V) | **Not done:** not in the ▶ Info Settings of the OM-1 ([p. 206][m-om1]), OM-1 II ([p. 331][m-om1m2]), OM-3 ([p. 336][m-om3]) (V) |
| Myset Cycle (one button steps through all saved Mysets) | A button function that loads the next saved Myset | **Mod:** EPM2Mod (E-PM2) ([guide](../guide/mysets.md#step-through-your-mysets-with-fn), [camera log][log-cycle]) (V). A button switches to one Myset while you hold it: E-PL3 ([p. 89][m-epl3]), E-M5 ([p. 94][m-em5]), E-P5 ([p. 85][m-ep5]), E-PL6 ([p. 81][m-epl6]): **Not done** (V) | **Not done:** a button switches to one Myset and back: E-M10 ([p. 99][m-em10]), E-M5 II ([p. 67][m-em5m2]), E-M10 II ([p. 65][m-em10m2]). Not in the button functions of the PEN-F ([p. 74][m-penf]) (V) | **Not done:** a button switches to one custom mode and back: E-M1X ([p. 465][m-em1x]). Not in the button functions of the E-M1 II ([p. 68][m-em1m2]), E-M10 III ([p. 86][m-em10m3]), E-PL9 ([p. 96][m-epl9]), E-M5 III ([p. 108][m-em5m3]), E-P7 ([p. 112][m-ep7]) (V) | **Not done:** a button switches to one custom mode and back: E-M1 III ([p. 119][m-em1m3]), OM-5 ([p. 171][m-om5]), OM-5 II ([p. 332][m-om5m2]) (V) | **Not done:** a button switches to one custom mode and back: OM-1 ([p. 210][m-om1]), OM-1 II ([p. 337][m-om1m2]), OM-3 ([p. 341][m-om3]) (V) |
| Mysets linked to a lens (the camera loads a Myset when you attach its lens) | The model of the attached lens; a place to store the links | **Mod:** EPM2Mod (E-PM2) ([guide](../guide/mysets-by-lens.md), [camera log][log-rawedit]) (V). **Not done:** not in the Myset pages of the E-PL3 ([p. 35][m-epl3]), E-M5 ([p. 42][m-em5]), E-P5 ([p. 63][m-ep5]), E-PL6 ([p. 60][m-epl6]) (V) | **Not done:** not in the Myset or custom mode pages of the E-M10 ([p. 76][m-em10]), E-M5 II ([p. 86][m-em5m2]), E-M10 II ([p. 84][m-em10m2]), PEN-F ([p. 88][m-penf]) (V) | **Not done:** not in the custom mode pages of the E-M1 II ([p. 87][m-em1m2]), E-M1X ([p. 458][m-em1x]), E-M5 III ([p. 128][m-em5m3]). The manuals of the E-M10 III, E-PL9 and E-P7 have no Mysets or custom modes (V) | **Not done:** not in the custom mode pages of the E-M1 III ([p. 56][m-em1m3]), OM-5 ([p. 77][m-om5]), OM-5 II ([p. 85][m-om5m2]) (V) | **Not done:** not in the custom mode pages of the OM-1 ([p. 56][m-om1]), OM-1 II ([p. 74][m-om1m2]), OM-3 ([p. 79][m-om3]) (V) |
| Date stamp in the JPEG | Drawing on the picture before the JPEG is saved | **Mod:** EPM2Mod (E-PM2), in RAW Data Edit only ([guide](../guide/raw-edits.md#add-the-date), [camera log][log-rawedit]) (V). E-PL3 ([p. 79][m-epl3]), E-M5 ([p. 84][m-em5]), E-P5 ([p. 99][m-ep5]), E-PL6 ([p. 95][m-epl6]): **Not done:** they add the date only when they print over USB (V) | **Not done:** the E-M10 ([p. 116][m-em10]), E-M5 II ([p. 129][m-em5m2]), E-M10 II ([p. 127][m-em10m2]) and PEN-F ([p. 141][m-penf]) add the date only when they print over USB (V) | **Not done:** the E-M1 II ([p. 144][m-em1m2]), E-M10 III ([p. 129][m-em10m3]) and E-PL9 ([p. 143][m-epl9]) add the date only when they print over USB. Not in the manuals of the E-M1X, E-M5 III and E-P7 (V) | **Not done:** not in the manuals of the E-M1 III, OM-5, OM-5 II (V) | **Not done:** not in the manuals of the OM-1, OM-1 II, OM-3 (V) |

[antishock]: ../../experiments/2026-11-17-anti-shock/NOTES.md

[modern]: ../../experiments/2026-11-19-modern-features/NOTES.md

[survey]: ../../experiments/2026-11-15-feature-survey/mods-and-web.md

[hw]: ../../experiments/2026-11-14-feasibility/hardware.md

[pana]: ../../experiments/2026-11-22-pana-aperture-ring/NOTES.md

[i3]: https://github.com/cfu288/EPM2Mod/issues/3

[i7]: https://github.com/cfu288/EPM2Mod/issues/7

[db]: https://github.com/azqeurio/om-c-firmware

[fenykl]: https://github.com/atx/fenykl

[fovea]: https://github.com/leanderkuehnel0/fovea

[em10fw]: https://github.com/em10brew

[om10mi]: https://github.com/Meghnus/om10mi-mods

[penf]: https://github.com/fishcu/oly_fw_analysis

[pnd]: https://github.com/kittycatphoto/oly_fw_pen-f/blob/main/patches/live-nd-af-limiter/pen-f/README.md

[hacks]: https://github.com/fishcu/oly_fw_analysis/blob/main/docs/features/HISTORICAL_HACKS.md

[tether]: https://github.com/fishcu/oly_fw_analysis/blob/main/docs/protocols/om-3/TETHERING.md

[cad-ep7]: https://github.com/cakelesscoder/caduceus-ep7

[bodies]: https://github.com/cakelesscoder/caduceus-ep7/blob/main/docs/BODIES.md

[em1ii]: https://github.com/emudojo/caduceus/tree/omdem12-implement-colors-more

[epl9]: https://github.com/RemeraLl1/epl9-lab

[em1x]: https://github.com/bk2gf59w5d-ui/em1x-mod

[em5iii]: https://github.com/nsud-dev/olympus-firmware-notes

[em1iii]: https://github.com/dfeldt91-blip/E-M1-Miii

[cad-om5]: https://github.com/xulfr/caduceus-om5

[omkit]: https://github.com/necrostaz/omkit

[cad-om3]: https://github.com/androidfanman/caduceus-om3

[nostalgia]: https://github.com/SengokuCola/Nostalgia-OM

[startrack]: https://github.com/kingoflolz/om-startrack

[omcapture]: https://software.omsystem.com/omcapture/

[om1ii-movie]: https://learning.omsystem.com/OM-1MarkII/zz_html_manual/en/memory_card_capacity_movies_332.html

[em1x-bird]: https://petapixel.com/2020/11/17/olympus-adds-bird-detection-af-and-raw-video-support-to-e-m1x

[pr43]: https://github.com/cfu288/EPM2Mod/pull/43

[ss8000]: ../../experiments/2026-12-04-ss-8000/NOTES.md

[fw-em5]: https://dl01.om-digitalsolutions.net/ww/ud2/ENU/0001/0970/index23a.html

[log-interval]: ../camera-log/2026-11-13-interval-timelapse-v2.md

[log-level]: ../camera-log/2026-11-14-level-gauge-lvinfo-row.md

[log-bitrate]: ../camera-log/2026-11-19-debug-log-movie-bitrate.md

[log-spot]: ../camera-log/2026-11-24-spot-af-2.md

[log-artbkt]: ../camera-log/2026-11-26-artbkt.md

[log-lightbox]: ../camera-log/2026-11-26-light-box-2.md

[log-rawedit]: ../camera-log/2026-12-31-raw-edit-colors.md

[log-cycle]: ../camera-log/2026-12-30-myset-21.md

[log-nr3]: ../camera-log/2026-12-30-next-release-3.md

[log-webcam]: ../camera-log/2026-12-29-webcam-19.md

[omdwebcam]: https://9to5mac.com/2020/08/26/you-can-now-use-olympus-cameras-as-mac-webcams/

[log-snap]: ../camera-log/2026-12-02-snap-focus.md

[m-epl3]: https://download.omsystem.com/pages/inst/epl3/manual_epl3_ENU.pdf

[m-ep5]: https://download.omsystem.com/pages/inst/ep5/manual_ep5_ENU.pdf

[m-epl6]: https://download.omsystem.com/pages/inst/epl6/manual_epl6_ENU.pdf

[m-em5]: https://download.omsystem.com/pages/inst/em5/manual_em5_ENU.pdf

[m-em10]: https://download.omsystem.com/pages/inst/em10/manual_em10_ENU.pdf

[m-em5m2]: https://download.omsystem.com/pages/inst/em5m2/manual_em5m2_ENU.pdf

[m-em10m2]: https://download.omsystem.com/pages/inst/em10m2/manual_em10m2_ENU.pdf

[m-penf]: https://download.omsystem.com/pages/inst/penf/manual_penf_ENU.pdf

[m-em1m2]: https://download.omsystem.com/pages/inst/em1m2/manual_em1m2_ENU.pdf

[m-em10m3]: https://download.omsystem.com/pages/inst/em10m3/manual_em10m3_ENU.pdf

[m-epl9]: https://download.omsystem.com/pages/inst/epl9/manual_epl9_ENU.pdf

[m-em1x]: https://download.omsystem.com/pages/inst/em1x/manual_em1x_ENU.pdf

[m-em5m3]: https://download.omsystem.com/pages/inst/em5m3/manual_em5m3_ENU.pdf

[m-ep7]: https://download.omsystem.com/pages/inst/ep7/manual_ep7_ENU.pdf

[m-em1m3]: https://download.omsystem.com/pages/inst/em1m3/manual_em1m3_ENU.pdf

[m-om5]: https://download.omsystem.com/pages/inst/om5/manual_om5_ENU.pdf

[m-om5m2]: https://download.omsystem.com/pages/inst/om5m2/manual_om5m2_ENU.pdf

[m-om1]: https://learning.omsystem.com/OM-1/zz_pdf/OM-1_ENU_02_FW170.pdf

[m-om1m2]: https://learning.omsystem.com/OM-1MarkII/zz_pdf/OM-1Mk2_ENU_03_FW120.pdf

[m-om3]: https://download.omsystem.com/pages/inst/om3/manual_om3_ENU.pdf

## 3. What this means for the E-PM2

If your goal is to bring a feature to the E-PM2, the findings above split into proven capabilities, unbuilt possibilities, and hard hardware limits.

- **Proven on TruePic VI.** Look packs from data, a card loader, custom menu rows, and new code in segment 2.
- **Possible but unbuilt.**
  - Stills-only 12-color data per film simulation.
  - Extra aspect ratios while shooting (RAW Data Edit has them).
  - Flat or log-like movie tone curve.
  - Grain and mist on new photos (RAW Data Edit has them).
- **Settled by one camera probe.** Whether the sensor can end an exposure via electronic readout (decides silent shutter, Live ND, and Pro Capture).
- **Hard limits.** Live view has no 12-region color stage, movies have no per-pixel effects, and the body has no Wi-Fi radio.
- **Best donor bodies.** E-PL6 and E-P5 share the sensor and TruePic VI. Interval shooting, the level gauge (shipped on E-PL6), and focus peaking (shipped on E-P5) are already rebuilt here.

## 4. Gaps

Several hardware and memory details remain unverified because they have not been measured directly on every camera.

- **Free code space and settings memory.** Measured only for the E-PM2 ([code-space-map.md §4](code-space-map.md#4-totals-bytes) and [feasibility.md](../dev/feasibility.md)).
- **RAM per body.** Unknown (512 MiB on E-PM2 is the emulator setting rather than a hardware measurement).
- **CPU clock.** Inferred rather than measured.
- **Hardware rows.** Taken from manuals and reviews rather than firmware disassembly.
