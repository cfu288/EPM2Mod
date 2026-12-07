# ISO 100 (LOW) and 1/8000 s on other Olympus bodies, and what they mean for the E-PM2

Date: 2026-12-04. Desk work. Nothing was built, flashed or run in the emulator. Nothing in the repository was changed.
Scripts, downloads and outputs are in a scratch folder (`scripts/`, `manuals/`, `web/`, `raw/`, `fw/`,
`map-epl6/`, `out/`). `SCRATCH` is the session's scratch folder.

Labels: **V** verified, **I** inferred, **U** unknown. "V now" means I read the bytes, instructions or page in this
pass. "V note" means a repository note says it and I did not read it again. "3P" means third-party measured data.

Terms. **Sv** is the firmware's ISO value: 256 × log2(ISO / 3.125), so ISO 200 = 0x0600 and ISO 100 = 0x0500.
**Tv** is the shutter value: 256 × log2(1 / seconds), so 1/4000 s = 0x0C00 and 1/8000 s = 0x0D00. **Headroom** is the
distance between a metered white and the level where the RAW file clips. **Slit** is the gap between the two shutter
curtains at fast speeds. **Segment 1** is the firmware part that is in memory first (code 0x7E4FE000–0x7E731584 and
its data up to 0x7E8808BF); the project ranks changes there last.

## 1. Summary

**ISO 100: feasible, with a named probe.** LOW is not a lower sensor gain. On every body with measurements, LOW and
ISO 200 give the same RAW sensitivity (3P). The E-PL6 and the E-M5 2.3, which share the E-PM2's sensor programs, store
LOW as Sv 0x0500 in the ISO list. The E-PM2 has the texts, the screen label record and the exposure path for it. It
lacks one list entry and has a floor of ISO 200 in seven functions. All edits are in segment 1. First probe: emulator
screenshot of the ISO list with the E-PL6 list data.

**1/8000 s: not proven blocked, not proven possible.** The E-PM2's shutter-speed lists already hold 1/8000 s. Its
shutter driver takes the time in microseconds, with one offset and a hardware timer. The limit is the constant
0x0C00 in many places, and the unknown precision of the curtains. A camera probe decides it.

## 2. Part 1a: which bodies have ISO LOW, and what the manuals say

Manuals are the maker's PDFs from `download.omsystem.com/pages/inst/MODEL/manual_MODEL_ENU.pdf`. The printed page
number equals the PDF page in all of them. Exception: the OM-1 manual is a local copy from an earlier session
(`OM-1_ENU_02_FW170.pdf`); the maker's address pattern gave 404 today.

| Body | Low value | Source and page | Exact quote |
|---|---|---|---|
| E-M5 (manual, launch) | none | `manual_em5` p.116 | "ISO sensitivity 200 - 25600 (1/3, 1 EV step)" |
| E-M5 firmware 2.0 (2014-01-29) | LOW | Maker firmware page, E-M5 | "ISO LOW (100 equivalent) was expanded on the low sensitivity side." |
| E-PL5 | none | `manual_epl5` p.116; firmware page 1.1–1.6 | "ISO sensitivity 200 - 25600 (1/3, 1 EV step)"; no ISO line in any version |
| E-PM2 | none | `manual_epm2` p.116; firmware page 1.1–1.6 | the same; no ISO line in any version |
| E-PL6 | LOW | `manual_epl6` p.56, p.120 | "LOW, 200 – 25600 Sensitivity is set to the selected value."; "ISO sensitivity LOW, 200 - 25600 (1/3, 1 EV step)" |
| E-P5 | LOW | `manual_ep5` p.45, p.132; press release 2013-05-10 | "LOW, 200 – 25600 Sensitivity is set to the selected value."; "The newly added low sensitivity ISO LOW mode (equivalent to 100)" |
| E-M1 (manual for firmware 4) | LOW | `manual_em1_v4` p.59, p.152 | "LOW, 200 – 25600 Sensitivity is set to the selected value." |
| E-M10 | LOW | `manual_em10` p.73, p.144 | the same line; "ISO sensitivity LOW, 200 - 25600 (1/3, 1 EV step)" |
| E-M10 II, III, IV | LOW | `manual_em10m2` p.53, `em10m3` p.63, `em10m4` p.74 | IV: "LOW, 200–25600 Choose a value for ISO sensitivity. ISO 200 offers a good balance between noise and dynamic range." |
| E-PL7, E-PL8, E-PL9, E-PL10 | LOW | `epl7` p.70, `epl8` p.51, `epl9` p.77, `epl10` p.79 | "LOW, 200 – 25600 Sensitivity is set to the selected value." |
| E-M5 II | LOW | `manual_em5m2` p.54, p.159 | the same line |
| PEN-F | LOW | `manual_penf` p.45, p.166 | the same line |
| E-M5 III, E-P7 | LOW | `em5m3` p.70, `ep7` p.83 | as E-M10 IV |
| E-M1 II | LOW at launch; L64 and L100 by firmware update | `manual_em1m2` p.42, p.197 | "[L100] and [L64] have been added as LOW options."; "[L64] and [L100] reduce dynamic range." |
| E-M1 III, E-M1X, OM-5 | L64, L100 | `em1m3` p.75, p.318; `em1x` p.181; `om5` p.98 | "[L64] is equivalent to ISO 64, [L100] to ISO 100."; "[L64] and [L100] reduce dynamic range." |
| OM-1 | L80, L100 | OM-1 manual p.113, p.330 | "[L80] is equivalent to ISO 80, [L100] to ISO 100."; "[L80] and [L100] reduce dynamic range." |

Findings from these pages:

- No manual names a native ISO 100 or 64. Every low value is listed outside the 200–25600 range (**V now**).
- The manuals before the E-M1 II give LOW no warning. From the E-M1 II on they say it reduces dynamic range (**V now**).
- Movies do not offer LOW. E-PL6 p.49 and E-P5 p.55: "Sensitivity can be set manually to values between ISO 200 and
  3200". E-M1 III p.75: movie ISO "200–6400". OM-1 p.113: "200–12800 (movie recording)" (**V now**).
- The E-M1's electronic shutter keeps LOW: p.172 "ISO sensitivity can be set to values between ISO LOW and 3200."
- Olympus tied LOW to the E-P5's sensor in its press release: "New 16M Live MOS Image Sensor for expanding
  low-sensitivity options". The E-M5 then got LOW by firmware on its old sensor. So LOW does not need the newer
  sensor (**V now**, both documents).

## 3. Part 1b: how LOW is implemented

### 3.1 Measured data (third party)

DxOMark "Measured ISO" (the sensitivity at which the RAW file saturates), data files
`https://www.dxomark.com/dakdata/graph/sensor/ID/iso`, read whole:

| Body | Setting LOW | Setting 200 |
|---|---|---|
| E-P5 | 102 (labelled 100) | 102 |
| E-M10 | 108 (100) | 108 |
| E-M1 | 122 (100) | 122 |
| E-PL7 | 106 (100) | 104 |
| PEN-F | 91 (labelled 80) | 91 |
| E-M1 II | 83 (labelled 64) | 83 |
| E-PM2 | no such setting | 106 |
| E-M5, E-PL5 | not measured at LOW | 107, 107 |

Photons to Photos, "Input-referred Read Noise versus ISO Setting" (data in the page source; LOW points are marked as
extended): E-M1 LOW 2^1.83 e⁻ and ISO 200 2^1.76 e⁻; E-M5 II 2^2.69 and 2^2.68; E-PL7 2^2.61 and 2^2.60; E-M10
2^2.92 and 2^2.78. The page says: "The conversion is for analog gain only."

Reading (**I**, strong): at LOW the sensor works with the same analogue gain as at ISO 200. The camera exposes one stop
more. The RAW is one stop closer to clipping. The E-PM2's RAW at ISO 200 saturates at ISO 106: it has about
log2(200/106) = 0.9 stop more highlight room than the ISO number says. LOW would spend that room.

### 3.2 RAW files at LOW

Three samples from the open archive `raw.pixls.us/data/Olympus/` (sha256 in `out/`, tags read with exiftool):

| File | Body | ISO tag | BlackLevel2 | SensorCalibration | ValidBits |
|---|---|---|---|---|---|
| `E-M10 Mark IV/PA040002.ORF` | E-M10 IV | 100 | 254 254 254 254 | 4094 512 | 12 0 |
| `E-M10 Mark IV/_A180042.ORF` | E-M10 IV | 200 | 256 255 255 255 | 4094 290 | 12 0 |
| `E-M10 Mark III/PA080192.ORF` | E-M10 III | 100 | 254 254 254 254 | 4093 512 | 12 0 |

- A LOW file records ISO 100, `GainControl: None`, `RawDevExposureBiasValue: 0`. There is no exposure-bias or
  base-ISO tag that exiftool names (**V now**).
- The second number of SensorCalibration differs (512 at LOW, 290 at 200). Its meaning is **U**. On the E-PM2 it is
  256 in all 163 ORF files of the repository; the first number is 3992 at ISO 200 and rises to 4094 (**V now**).
- These bodies are a later processor generation. No LOW file of an E-P5, E-M10 or E-PL6 was obtained.

### 3.3 Firmware of the two closest bodies with LOW

Read now: E-PL6 1.4 (function map built with `tools/fwmap.py`, base 0x7E421020) and E-M5 2.3 (byte search). The
anti-shock note says both send the E-PM2's sensor programs (**V note**).

| What | E-PM2 1.6 | E-PL6 1.4 | Label |
|---|---|---|---|
| ISO list, 1/3 steps (u16 Sv) | 0x7E849412: `0000 0600 0655 06AA …` (23 values) | 0x7E84A26E: `0000 0500 0600 0655 …` (24 values) | **V now** |
| ISO list, 1 EV steps | 0x7E849440: `0000 0600 0700 …` | 0x7E84A29E: `0000 0500 0600 0700 …` | **V now** |
| Numbers shown for the list (u32) | 0x7E83FB68: `0, 200, 250, 320 …` | 0x7E8409BC: `0, 2, 200, 250 …` | **V now** |
| List records (values, numbers, byte size) | 0x7E84A710 (size 0x2E), 0x7E84A724 (0x12) | 0x7E84B56C (0x30), 0x7E84B580 (0x14) | **V now** |
| E-M5 2.3 | — | the same two patterns: `0000 0500 0600 0655` and `0, 2, 200, 250` (file offsets 0x55F8EE, 0x55907C) | **V now** |

So LOW is the list value Sv 0x0500 = ISO 100, shown through the marker 2. It is an ISO value like any other, one stop
below 200.

Code differences. `scripts/svdiff.py` pairs the functions of both bodies by their instruction sequence and lists
where the constants 1536 (0x0600) and 1280 (0x0500) differ (**V now**):

| E-PM2 function | Change in the E-PL6 | What the function does (read now) |
|---|---|---|
| 0x7E694474 | `mov 1536` → `mov 1280`, twice | ISO corner resolver of the exposure program: clamps the ISO to 0x0600…0x0D00 |
| 0x7E697278 | `cmp 1536` ×2, `mov 1536` → 1280 | Sv floor in an exposure helper (not named) |
| 0x7E6A30CA | `mov 1536` → 1280 | Sv term in a routine that stores a result at RAM 0x605A9984 (not named) |
| 0x7E7106B9 | `cmp 1536`, `mov 1536` → 1280 | Still recording: ISO of the frame and the digital gain (below) |
| 0x7E7107C9 | `mov 1536` → 1280 | Still recording: compares the frame's ISO with the base ISO, classes 0, 1, 2 |
| 0x7E695483 | first floor 1536 → 1280; the last floor is removed (84 → 75 instructions) | ISO bracketing range |
| 0x7E5D18FD | `mov 1536,d1` → `mov 1280,a2` | Flash exposure (`teiou_Sv`, `pre_Sv` strings) |

Not compared: two more function pairs changed shape and hold `cmp 1280` in both bodies (0x7E5CF2DE, 0x7E5CFCF1).

## 4. Part 1c: the E-PM2 firmware

All addresses are E-PM2 1.6, block 0. All of this code and data is in segment 1 unless marked.

### 4.1 What is there

| # | Finding | Evidence | Label |
|---|---|---|---|
| I1 | Texts "ISO LOW" (id 1954) and "LOW" (id 1955) | English text table extracted with `lang_enu.py`: 1,970 ids | **V now** |
| I2 | The screen-label table has the record "value 2 → text 1955" beside "value 0 → text 71 (Auto)" and "200 → number" | 0x7F012C68–0x7F012CA0 (segment 3 data), 24-byte records; byte-identical to the E-PL6's at 0x7F0143A0 | **V now** bytes; that the ISO strip uses this table: **I** |
| I3 | The ISO list has no value below 0x0600 | I-table in 3.3 | **V now** |
| I4 | ISO-Auto High Limit and Default: settings 112 and 172, tags 0x949A and 0x9A9A | `experiments/2026-11-17-auto-iso-min-shutter/NOTES.md` §2 | **V note** |
| I5 | The exposure code tests "ISO 200 or more": 0x7E69555A returns 1 if Sv ≥ 0x0600 and setting tag 0xC222 ≠ 2, else 0 | `cmp 1536,d0; blt` → 0 | **V now**. Meaning of tag 0xC222: **U** |
| I6 | For ISO ≥ 200 the code takes an offset f off the Sv before it sets the sensor gain | 0x7E69553A: `if (0x7E69555A(sv)) sv -= f`. 0x7E6952D2 (used by nine program-line functions and by `lss-core`): the same, then the gain function | **V now** |
| I7 | f comes from two calibration values, not from the update file | 0x7E550957 → 0x7E550D48: 256 × log2(a / b), a and b from 0x7E576180; the constant 0x43B8A63B is 369.3 = 256 / ln 2; the result is limited to 512 (2 stops) | **V now** instructions; the value on a camera: **U** |
| I8 | The sensor gain function has its lowest row at Sv 0x0500 | 0x7E695262: clamps to 0x0500…0x0D00 (`cmp 1280 … mov 1280`), index = (Sv − 0x0500) × 3 / 256 into settings tag 0x193A, interpolated, plus tag 0x1A4A | **V now**. Table content: **U** (camera data) |
| I9 | The still pipeline computes a digital gain and knows a case "below ISO 200" | 0x7E7106B9: d = Sv − (value at +16556); if d ≥ f − 1 then d −= f; gain = 256 × 2^(d/256) stored at +4358; then `cmp 1535`: flag at +4484 = 1 for ISO ≥ 200 (and f is added to a level at +5730), 0 below | **V now** instructions; field names: **U** |
| I10 | The Sv → ISO number table starts at ISO 25 | 0x7E7E13CA (u16): 25, 30, 40, 50, 64, 80, 100, 125, 160, 200 … 25600; read by 0x7E6A8F41 | **V now** |
| I11 | The mod's exposure patch does not add an ISO floor | `gen/lss-core/mkspec.py` holds no 0x600 constant; it calls 0x7E6952D2 | **V now** |

How an ISO becomes gain (**I**, from I5–I9): the user's Sv, minus f for ISO 200 and up, is the sensor's gain value.
ISO 200 therefore runs the sensor near its lowest gain row, with f of headroom that the tone stage puts back. A value
of 0x0500 would skip the offset (I5), land on the lowest gain row (I8), and get no lift in the tone stage (I9). That
is "same gain, one stop more light, no pull-back room": it matches the measurements in 3.1.

The offset f is about 0.9 stop on the E-PM2 if the DxOMark figure 106 at ISO 200 is its effect (**I**).

A note in `experiments/2026-11-15-feature-survey/firmware-diff.md` says "LOW has 7 data references, the E-PL6 has
21". I could not reproduce it: aligned 32-bit words with the value 1955 are 5 in the E-PM2 and 4 in the E-PL6.

### 4.2 What an ISO 100 on the E-PM2 could be

| Option | What it is | Evidence | Cost | A mistake costs |
|---|---|---|---|---|
| **0. Today, no firmware** | Shoot RAW at ISO 200 with +1 EV. The RAW holds the same data as a LOW frame would | 3.1 (3P), I6–I9 (**I**) | none | nothing; the camera's JPEG is one stop too bright |
| **(i) LOW as the E-PL6 has it** | Two new ISO lists and number lists with the extra entry; the two list records re-pointed (4 pointers, 2 sizes); 1536 → 1280 in the seven functions of 3.3 | 3.3, 4.1 | Small in bytes: about 12 immediates of equal length and 4 short lists. All in segment 1, which the project ranks last. No hook, no new code | Wrong exposure or tone at LOW or at ISO 200; a start-up fault is possible only through the list records. Run the boot test and update-path test first |
| **(ii) A true lower gain** | A sensor gain below the row for Sv 0x0500 | The gain function clamps at 0x0500 (I8). No row below it is known. The sensor's register map is unknown | — | — |
| **(iii) Not possible** | — | No evidence for this | — | — |

Open points of option (i):

- 0x7E7107C9 classes the frame's ISO against the base ISO (equal, up to double, more). With the base at 100, ISO 200
  moves from class 0 to class 1. What reads the class (+2436) was not traced: **U**. The E-PL6 lives with it.
- The RAW would record ISO 100 (**I** from I10 and the E-M10 files). SensorCalibration at LOW: **U**.
- Headroom at LOW: about 0.9 stop less than at ISO 200 (**I** from 3P). No own measurement: none of the 50 RAW + JPEG
  pairs in the repository has a clipped JPEG area (`scripts/headroom.py`).
- ISO Auto would not use LOW: its Default list starts at 200 (I4), as the manuals of bodies with LOW say
  ("[AUTO], which starts at ISO 200", E-PL6 p.56).

### 4.3 Probes for Part 1

| # | Unknown | Probe | Needs |
|---|---|---|---|
| P1 | Does the E-PM2 screen draw "LOW" for the marker 2? | A build description that re-points the two list records to lists with the extra entry (lists in free segment-1 data space). `emulator/boot-test`, `emulator/update-path-test`, then `emulator/emu-run data/builds/NAME.json play.mjs OUTDIR STEP...` on the ISO live control | Emulator only |
| P2 | Does the exposure program accept Sv 0x0500 after the seven edits? | The function harness of `experiments/2026-11-17-auto-iso-min-shutter/` with manual Sv 0x0500 against 0x0600: the shutter time must double at the same brightness | Emulator only |
| P3 | Real headroom at ISO 200 | Stock or current firmware. RAW + JPEG, ISO 200, a scene with a lamp or window, at 0 and +1 EV. Read with `scripts/headroom.py`: the RAW level where the JPEG clips | One camera run, no build |
| P4 | Same gain at LOW and 200; what the ORF records | After P1 and P2 pass: mode M, same shutter and aperture, ISO 200 and LOW, evenly lit wall. The RAW means must be equal. Then mode A: LOW must double the time. Read ISO, SensorCalibration, BlackLevel2 | One camera run with the build |
| P5 | The value of f | A log line from 0x7E550957 in the Debug Log build | Folded into P4's build |

## 5. Part 2a: 1/8000 s bodies

Specification pages, read now. "Sync" is the fastest flash sync speed.

| Body | Mechanical shutter | Sync | Electronic shutter | Pages and quotes |
|---|---|---|---|---|
| E-P3 | 1/4000 | 1/180 | — | `manual_ep3` p.111 "Shutter 1/4000 - 60 sec., Bulb shooting"; p.112 "Sync speed 1/180 s or slower" |
| E-M5 | 1/4000 | 1/250 | — | `em5` p.116 "Shutter 1/4000 - 60 sec., bulb photography, time photography"; "Sync speed 1/250 s or slower" |
| E-PL5, E-PM2 | 1/4000 | 1/250 | — | `epl5` p.116, p.117; `epm2` p.116 "Shutter 1/4000 – 60 sec., bulb photography, time photography"; p.117 "Sync speed 1/250 s or slower" |
| E-PL6 | 1/4000 | 1/250 | — | `epl6` p.120; p.118 "# X-Sync. 1/250" |
| E-P5 | 1/8000 | 1/320 (1/250 with an external flash) | — | `ep5` p.132 "Shutter 1/8000 - 60 sec., bulb photography, time photography"; p.133 "Sync speed 1/320 s or slower"; press release: "Synchronization speed will change based on the flash used. 1/250 when using an external flash." |
| E-M1 | 1/8000 | 1/320 | 1/16000 (firmware 4) | `em1_v4` p.152; p.153 "Sync speed 1/320 s or slower (FL-LM2)"; p.172 "Shutter speed can be set to values between 1/8 s and 1/16000 s." |
| E-M10, II, III, IV | 1/4000 | 1/250 | IV: 1/16000 | `em10` p.144, p.145; `em10m2` p.153, p.154; `em10m3` p.152, p.153; `em10m4` p.173, p.174; p.58 "Shutter speeds as fast as 1/16000 s are available in s (silent) mode." |
| E-PL7, 8, 9, 10; E-P7 | 1/4000 | 1/250 | E-PL10, E-P7: 1/16000 | `epl7` p.141, p.142; `epl8` p.144, p.145; `epl9` p.169, p.170; `epl10` p.166, p.167, p.54; `ep7` p.188, p.189, p.39 |
| E-M5 II | 1/8000 | 1/250 | yes; no figure in the pages read | `em5m2` p.159 "Shutter speed 1/8000 - 60 sec., bulb photography, time photography"; p.160 "Sync speed 1/250 s or slower" |
| PEN-F | 1/8000 | 1/250 | yes; no figure in the pages read | `penf` p.166, p.167 |
| E-M1 II | 1/8000 | 1/250 | yes; no figure in the pages read | `em1m2` p.177; p.178 "X-Sync. 1/250 s or slower" |
| E-M5 III | 1/8000 | 1/250 | 1/32000 | `em5m3` p.243, p.244; p.74 "The fastest available shutter speed is 1/32000 s." |
| E-M1 III | 1/8000 | 1/250 | 1/32000 | `em1m3` p.318 "Flash sync speed Up to 1/250 sec."; p.81 |
| E-M1X | 1/8000 | 1/250 | 1/32000 | `em1x` p.656 "Shutter speed 1/8000 – 60 s, bulb, time"; "Flash sync speed Up to 1/250 s" |
| OM-1, OM-5 | 1/8000 | 1/250 | OM-1: 1/32000 | OM-1 p.330, p.132; `om5` p.453 |

Finding (**V now**): the sync speed does not separate the two classes. The E-M5 II, PEN-F and E-M1 II reach 1/8000 s
with the same 1/250 s sync as the 1/4000 s bodies. Only the E-P5 and E-M1 have a faster sync.

## 6. Part 2b: how 1/8000 s is made mechanically

- Olympus, E-P5 press release (2013-05-10): "The 1/8000 sec. high-speed shutter found to date only on certain cameras
  is now available for the first time with a mirrorless interchangeable-lens camera." Footnote: "As of May 2013,
  Excluding the Electronic Shutter". It gives no curtain time, no slit width and no maker of the unit (**V now**).
- Olympus, E-M5 II press release (2015-02-05): "This model is equipped with a high-speed 1/8000 sec shutter usually
  only included on high-end interchangeable lens cameras." (**V now**).
- The principle (exposure through a moving slit, slit set by the delay between the curtains) is general knowledge. I
  found no maker document, patent or datasheet in this pass that gives a curtain travel time or a timing tolerance
  for an Olympus unit. Those figures are in "Not verified, excluded".
- The E-PM2 firmware shows the principle directly: see S4–S6 below.

## 7. Part 2c: the E-PM2 firmware

| # | Finding | Evidence | Label |
|---|---|---|---|
| S1 | The shutter-speed lists already hold values up to 1/8000 s | 1/3-step list at 0x7E849322 (59 values: 0x8000 for bulb, then 0xFA00 … 0x0C00, 0x0C55, 0x0CAA, **0x0D00**); 1/2-step list at 0x7E849398 (… 0x0C80, 0x0D00); 1 EV list at 0x7E8493E8 (… 0x0C00, 0x0D00). The E-PL6 holds the same lists | **V now** |
| S2 | The limit 1/4000 s is the constant 0x0C00 (3072) in code, not the list | 52 instructions with the immediate 3072 in the function listing of block 0; 0x0D00 (3328) appears 30 times, shared with ISO 25600. Which of them stops the dial at 1/4000: **U** | count **V now**; roles **U** |
| S3 | The exposure program's fastest corner is Tv 12.0 | Program table 0x7E7DB508 (auto-ISO note §2, feature map 12 §1.3) | **V note** |
| S4 | The shutter request carries the time in microseconds | The test command 0x7E511267 puts a number in the request at +4 and the Tv from 0x7E69B37C at +12. 0x7E69B37C uses the constant 0xF4240000 = 4,096,000,000 = 2^12 × 10^6 and `cmp 1000000`. The still sender 0x7E65D276 fills +4 (time) and +8 (Tv) | **V now** |
| S5 | The curtain delay is the time plus one signed calibration value | Handler 0x7E513C93: delay = 0x7E51466D(time) = time + (parameter block +40). For times up to 36,000 µs (0x7E51467B) it starts one timed sequence. It has three cases: delay below 0, equal 0, above 0. No table per speed is read on this path | **V now** |
| S6 | A hardware timer releases the second curtain, not a task | 0x7E51018F writes five steps (a code, a 16-bit word and a 20-bit count each) to the timing unit at 0x9A300028–0x9A300078 and starts it. 0x7E510829 turns microseconds into counts: µs × (clock / 1000) / 1000, limit 0xFFFFF | **V now**. Clock rate (0x7E46AB96, id 2): **U** |
| S7 | 40 mechanical parameters come from settings tags | Loader 0x7E516933, 40 calls of the settings read 0x7E457C75. Names in the debug printer 0x7E51150C: `MS_MGWAIT`, `MS_BOUNDWAIT`, `MS_UPBREAK`, `MS_DOWNBREAK`, `MS_PIWAIT` … | **V now**; which tag is the offset of S5: **U** |
| S8 | The E-P5's shutter driver differs | E-P5 command layer takes codes 0–33, the E-PM2 0–18, with two more magnet requests (`experiments/2026-11-17-anti-shock/NOTES.md` §2.1) | **V note**, not re-read |
| S9 | The earlier "blocked, verified" for 1/8000 s | `research-2026-features.md` §6.2 cites "Manual p.116: 1/4000 s"; `docs/dev/feasibility.md` lists "1/4000 s shutter … Hardware, Manual" | It proves what Olympus specified. It does not prove what the unit can do |

Whether the E-PM2 and the E-P5 use different shutter units: **U**. No service manual or parts list was obtained. S8
shows a different driver, which fits a different unit but does not prove it.

### 7.1 Numbers from the manual's sync speed

Inputs: sync 1/250 s (E-PM2 manual p.117), frame height 13.0 mm (p.116 "Screen size 17.3 mm (H) × 13.0 mm (V)").
Model: both curtains cross the frame at one constant speed. All results are **I**.

- At the sync speed the frame must be fully open, so a curtain crosses 13.0 mm in at most 1/250 s = 4.0 ms.
- Slit = 13.0 mm × exposure time / travel time. At 1/4000 s (250 µs): at least 0.81 mm. At 1/8000 s (125 µs): at
  least 0.41 mm. A faster curtain gives a wider slit.
- A third of a stop at 1/8000 s is a factor 1.26: +32 µs or −26 µs on 125 µs. At 1/4000 s it is +65 or −52 µs.
- If the two curtains' travel times differ by 30 µs (0.75 % of 4.0 ms), the exposure changes by a third of a stop from
  one edge of the frame to the other at 1/8000 s, and by a sixth at 1/4000 s.

### 7.2 Hardware or firmware

| Part | Kind | State |
|---|---|---|
| The list rows for 1/5000 to 1/8000 s | Firmware | Present (S1) |
| The limit 0x0C00 in the dial, the program and the clamps | Firmware | Present in many places (S2); not mapped |
| Delay computation in microseconds, signed, one offset | Firmware | Takes 122 µs as it takes 244 µs (S4, S5) |
| Timer resolution | Hardware | Sub-microsecond if the clock is in the megahertz range (S6): **U** |
| Curtain speed, and how equal the two curtains are | Hardware | **U** |
| Release jitter of the magnets | Hardware | **U** |

Conclusion (**I**): a firmware-only 1/8000 s is not shown to be impossible. Nothing I read in the driver stops a
122 µs delay. It is a risk for exposure accuracy and evenness, twice as sensitive as 1/4000 s to the same curtain
error (7.1). Olympus sold this body at 1/4000 s and gave the E-P5 another driver; that is a hint that the unit was
not made for it, not a measurement.

### 7.3 Options and probe for Part 2

| Option | What it is | Cost | A mistake costs |
|---|---|---|---|
| A. Probe only | A debug build that halves the time in the shutter request when a debug setting is on. The site is the still sender 0x7E65D276 (the anti-shock note's hook point 0x7E65D30D is in it). Shoot at 1/4000 s with the setting off and on | Small code, but the hook is in segment 1 (ranked last): `emulator/hookcheck.py`, `boot-test`, `update-path-test` first | Wrong exposure in test frames. The delay stays inside the handler's own cases (S5), so no new shutter command is sent |
| B. The feature | After A passes: find and move every 0x0C00 limit (dial, program corner, clamps), keep flash and bulb paths | Large: tens of sites in segment 1 and the GUI | Exposure errors in modes that were not retested |

Probe sheet for A, in words (the menu path of the debug setting comes with the build): tripod, evenly lit wall in
daylight, lens out of focus, mode M, ISO 200, RAW, 1/4000 s, an aperture that puts the wall at mid-grey. Ten frames
with the setting off, ten with it on. Reading per frame: mean of the green RAW channel per sensor row.
Results: on/off = 0.50 in every row, same in all ten → 1/8000 s works and is even. A slope from top to bottom → the
curtains differ; its size in stops is the evenness error. A ratio that varies from frame to frame → release jitter.
Black or partly black frames → the slit closes; 1/8000 s is not reachable on this unit.

## 8. Part 2d: the electronic route

- A short electronic exposure needs the sensor to reset each row a set time before it reads that row.
- The E-PM2's sensor does this in movie mode: manual p.48, mode M for movies, "shutter speed from values between
  1/30 s and 1/4000 s" (**V now**). That is a reduced read-out (sensor mode table 0x7E7BA370, `research-2026-features.md`
  F4: **V note**).
- For stills the firmware starts the sensor in the dark and lets the curtains time the exposure
  (`experiments/2026-11-17-anti-shock/NOTES.md` §1.2, **V note**). The E-PM2 writes only 00 and 04 to sensor register
  01; the bodies with an electronic first curtain use another register set (§2.2, **V note**).
- A full-size read-out takes 24.3 ms (F4). An electronic 1/8000 s still would expose each row for 122 µs but the rows
  24 ms apart from top to bottom: moving subjects bend and lamps give bands.
- The wall test (`research-2026-features.md` §9) has not been run. Its outcomes bear on this as follows. A straight
  ramp proves a reset of all rows at once: good for an electronic first curtain, useless for a short electronic
  exposure, because the rows then differ by the read-out time. A flat result does not show whether a row-wise reset at
  a chosen distance exists for full-size stills: that stays **U** and needs the sensor register that sets it.

## 9. Not verified, excluded

| Claim | What I tried | State |
|---|---|---|
| Curtain travel time, slit width or timing tolerance of an Olympus shutter unit from a maker's document | One web search; the shutter maker's product pages (no focal-plane data found); the E-P5, E-M1, E-M5 II press releases | Excluded. Section 7.1 is arithmetic on the manual's sync speed |
| Patents on shutter timing | Not read | Excluded |
| E-PM2 and E-P5 shutter units differ (parts list, service manual) | Not obtained | Excluded; S8 is a hint |
| A LOW RAW file from an E-P5, E-M10 or E-PL6 | A review site's sample files returned HTTP 403; the open archive has only ISO 200 files for these bodies | Excluded; E-M10 III and IV files used |
| The E-P5 or E-M10 ISO table in firmware | Not fetched. The E-PL6 and E-M5 are closer to the E-PM2 and were read | Not claimed |
| Electronic shutter top speed of the E-M5 II, PEN-F, E-M1 II, E-M10 II/III, E-PL8/9 | No figure in the pages I searched | Excluded |
| The firmware version that gave the E-M1 II L64 and L100 | The manual page gives no version | Excluded |
| "LOW has 7 data references, the E-PL6 has 21" | Recounted: 5 and 4 aligned words | Not reproduced |
| Meaning of SensorCalibration's second number; of settings tag 0xC222; the value of f; the timer clock rate | Not found | Unknown |
| That the ISO strip reads the label table of I2 | Not traced, not run | Inferred; probe P1 |

## 10. What I did not check

- No manual was read cover to cover. I extracted every page of 25 manuals to text and read the ISO pages, the movie
  mode M page, the flash page and the specification pages in full, plus every line that matched the searches.
- The press releases: the shutter, ISO and flash paragraphs and their footnotes, not the whole text.
- Nothing was run in the emulator. P1 and P2 are not done.
- The 52 sites of the constant 0x0C00 were counted, not classed.
- The magnet handler was read for times up to 36 ms only. The handlers for longer times and for bulb were skimmed.
- Branches and worktrees: `git grep` for "ISO LOW" and "1/8000" over all local and remote branches found the same
  nine documents as `origin/main` and nothing newer. The untracked experiment folders hold nothing on either topic.
- The other bodies' firmware files were taken from another session's scratch copy of the maker's update files
  (sha256 in `out/`), not fetched again.

## 11. Sources

Maker documents:

- Manuals: `https://download.omsystem.com/pages/inst/MODEL/manual_MODEL_ENU.pdf` for epm2, epl5, epl6, em5, ep5, em10,
  em5m2, em10m2, penf, epl7, epl8, epl9, epl10, em1m2, em10m3, em1x, em5m3, em1m3, em10m4, ep7, om5, ep1, ep3; the
  E-M1 as `…/inst/em1/manual_em1_v4_ENU.pdf`. OM-1: local copy `OM-1_ENU_02_FW170.pdf`.
- Firmware history: `https://support.jp.omsystem.com/en/support/imsg/digicamera/download/software/firm/e1/` and its
  pages `https://dl01.om-digitalsolutions.net/ww/ud2/ENU/0001/NNNN/indexNNa.html` for the E-M5 (0970), E-PL5 (1000),
  E-PM2 (1010), E-P5 (1080), E-PL6 (1120).
- Press releases: `https://www.olympus-global.com/en/news/2013a/nr130510ep5e.html`,
  `…/2013b/nr130910em1e.html`, `…/2015a/nr150205em5mk2e.html`.

Third-party measured data:

- `https://www.dxomark.com/dakdata/graph/sensor/ID/iso`, ID 840 (E-PM2), 839 (E-PL5), 793 (E-M5), 883 (E-P5),
  937 (E-M10), 909 (E-M1), 972 (E-PL7), 1070 (PEN-F), 1136 (E-M1 II).
- `https://www.photonstophotos.net/Charts/RN_e.htm` (page source).
- `https://raw.pixls.us/data/Olympus/` (three ORF files).

Firmware: E-PM2 1.6 (`uv run python tools/fwmap.py fn ADDR --dis`, function listing in `build/map/`), E-PL6 1.4
(`uv run python tools/fwmap.py --fw /path/to/OLY_E_112_1400_0000_0000.BIN --out /path/to/map-epl6 build`), E-M5 2.3
(`scripts/em5.py`).

Repository notes: `docs/dev/feasibility.md`, `experiments/2026-11-17-auto-iso-min-shutter/NOTES.md`,
`experiments/2026-11-17-anti-shock/NOTES.md`, `experiments/2026-11-15-feature-survey/firmware-diff.md`,
`experiments/2026-11-08-feature-map/sections/12-exposure-af-files.md`, `13f`.
