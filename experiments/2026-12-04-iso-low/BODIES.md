# ISO LOW on other Olympus bodies: RAW files, firmware, published data

2026-12-07. Read-only research. Nothing was built or flashed. Question: is LOW's sensor gain the same as ISO 200's on
the bodies Olympus shipped, and does our port (`iso-low-2`) copy the E-PL6 truly?

Labels: **V** verified (read or measured now), **I** inferred, **U** unknown.

Firmware of other bodies, the RAW files and every script stayed in a scratch folder (`/path/to/scratch/iso-bodies/`).
None of it is in the repository.

## 1. Answer

1. Olympus shipped **two designs** of LOW (V, section 2 and 3):
   - **2013 design: E-P5, E-PL6, E-M1.** LOW sends the sensor ISO value 0x0500 with no headroom offset. ISO 200 sends
     0x0600 − f. So LOW has (f − 256)/256 stop **more** sensor gain than ISO 200: 0.33 stop on the E-P5 (f = 341),
     0.15 stop on the E-M1 (f = 294). `SensorCalibration` is "N 646" at LOW.
   - **2014 design: E-M10 and every later PEN, E-M10 and E-M5 II.** A table of headroom offsets has one value for
     ISO 200 and above and one for LOW, exactly 256 apart. LOW gets **ISO 200's sensor value**. `SensorCalibration`
     is "N 512" at LOW.
2. `iso-low-2` is a true copy of the 2013 design. Its tags and its measured +0.33 stop are the E-P5's (V files).
   The port lacks nothing.
3. `iso-low-3` is the 2014 design. The E-M10 Mark III's table holds the same two numbers that `iso-low-3` makes on
   the E-PM2: 341 for ISO 200 and above, 85 for LOW (V firmware bytes and files).
4. DxOMark's "LOW = ISO 200" is right for the E-M10 and E-PL7 and wrong for the E-P5 and E-M1 (V: the same studio
   frames measure +0.35 and +0.17 stop).
5. No LOW file of an E-PL6 was found. The E-PL6 is placed in the 2013 design by its code, which is the E-P5's byte
   for byte at these points (I, strong).

## 2. RAW files

### 2.1 Sources

- `https://old.imaging-resource.com/PRODS/PAGE/FULLRES/FILE.ORF`: the studio series of 17 bodies, 62 files. The
  file lists are the pages `PRODS/PAGE/PAGETHMB.HTM`. `hVFAI` is a flat test chart, `hSLI…NR0` a still life. Both
  are shot on a stand under fixed lamps, the same aperture at LOW and at ISO 200, the shutter time changed.
  Pages: `olympus-ep5`, `olympus-epl5`, `olympus-epm2`, `olympus-e-m10`, `-e-m10-ii`, `-e-m10-iii`, `-e-m10-iv`,
  `-e-m1`, `-e-m1-ii`, `-e-m1-iii`, `-e-m1x`, `-e-m5-ii`, `-e-m5-iii`, `-e-pl7`, `-e-pl8`, `-e-pl9`, `-pen-f`,
  `om-system-om-1`, `om-system-om-5`. No page with samples exists there for the E-PL6, E-M5, E-PL10 or E-P7.
- `https://raw.pixls.us/data/Olympus/` and `…/data/OM Digital Solutions/`: every folder of a mirrorless body
  listed, the first 2.5 MB of each of the 55 ORF files read. Only two are at LOW (E-M10 III, E-M10 IV, already
  known). The E-PL6 file there is at ISO 200.
- `www.imaging-resource.com` and `www.dpreview.com` refuse scripted requests (HTTP 403). They were not read.

### 2.2 The tags

Tags read with `exiftool -n -U`. `Olympus_FocusInfo_0x0201` is three numbers (`NOTES.md` 10.1): the sensor ISO
value, that value plus the body's gain correction, and the second plus an offset. Units are 1/256 stop. The ISO
setting 200 is 0x0600 = 1536, LOW (100) is 0x0500 = 1280.

- "Offset at 200" = 1536 − the first number at ISO 200.
- "Offset at LOW" = the LOW setting's value − the first number at LOW.
- "Gain by tags" = (first number at LOW − first number at 200) / 256 stop.
- "Measured" = section 2.3.

| Body (firmware word) | Low setting | SensorCalibration LOW / 200 | 0x0201 at LOW | 0x0201 at 200 | Offset at 200 / at LOW | Gain by tags | Measured | GainControl LOW / 200 |
|---|---|---|---|---|---|---|---|---|
| E-P5 (0x1003) | LOW | 3964 **646** / 3964 256 | 1280 1260 1260 | 1195 1175 1516 | 341 / 0 | +0.33 | **+0.35** | 0 / 1 |
| E-M1 (0x1005) | LOW | 4094 **646** / 3971 290 | 1280 1275 1275 | 1241 1236 1531 | 295 / 0 | +0.15 | **+0.17**, +0.17 | 0 / 1 |
| E-M10 (0x1003) | LOW | 4093 **512** / 4093 256 | 1203 1186 1263 | 1203 1186 1519 | 333 / 77 | 0 | **0.00**, 0.00 | 0 / 1 |
| E-PL7 (0x1000) | LOW | 3949 512 / 3949 256 | 1203 1198 1275 | 1203 1198 1531 | 333 / 77 | 0 | +0.01, +0.05 | 0 / 1 |
| E-PL8 (0x1001) | LOW | 4093 512 / 4093 256 | 1203 1193 1270 | 1203 1193 1526 | 333 / 77 | 0 | +0.01 | 0 / 1 |
| E-M5 II (0x1000) | LOW | 3956 512 / 3956 256 | 1195 1182 1267 | 1195 1182 1523 | 341 / 85 | 0 | +0.02, −0.01 | 0 / 1 |
| E-M10 II (0x1004) | LOW | 4087 512 / 4087 256 | 1195 1190 1275 | 1195 1190 1531 | 341 / 85 | 0 | −0.01, +0.01 | 0 / 1 |
| E-M10 III (0x1003) | LOW | 4092 512 / 4092 256 | 1195 1195 1280 | 1195 1195 1536 | 341 / 85 | 0 | +0.01, +0.01 | 0 / 0 |
| E-PL9 (0x1001) | LOW | 4076 512 / 4076 256 | 1195 1195 1280 | 1195 1195 1536 | 341 / 85 | 0 | +0.01 | 0 / 0 |
| E-M10 IV (0x1001) | LOW | 4094 512 / 4094 290 | 1195 1195 1280 | 1241 1241 1536 | 295 / 85 | −0.18 | −0.18 | 0 / 0 |
| PEN-F (0x1007) | L80 | 3950 581 / 3950 232 | 1155 1155 1194 | 1160 1160 1536 | 376 / 39 | −0.02 | −0.06, −0.01 | 0 / 2 |
| E-M1 II (0x1004) | L64 | 4095 646 / 4095 206 | 1116 1116 1116 | 1116 1116 1536 | 420 / 0 | 0 | −0.03, +0.01 | 0 / 0 |
| E-M1 III (0x1000) | L100 | 4095 646 / 4095 290 | 1280 1280 1280 | 1241 1241 1536 | 295 / 0 | +0.15 | +0.16 | 0 / 0 |
| E-M1 III | L64 | 4095 646 | 1116 1116 1116 | | 295 / 0 | −0.49 | −0.47 | 0 |
| E-M1X (0x1011) | L100 | 4095 646 / 4095 290 | 1280 1280 1280 | 1241 1241 1536 | 295 / 0 | +0.15 | +0.15 | 0 / 0 |
| E-M1X | L64 | 4095 646 | 1116 1116 1116 | | 295 / 0 | −0.49 | −0.48 | 0 |
| E-M5 III (0x1000) | L64 | 4095 646 / 4095 290 | 1116 1116 1116 | 1241 1241 1536 | 295 / 0 | −0.49 | −0.49 | 0 / 0 |
| OM-5 (0x1000) | L100 | 4095 646 / 4095 290 | 1280 1280 1280 | 1241 1241 1536 | 295 / 0 | +0.15 | +0.17 | 0 / 0 |
| OM-5 | L64 | 4095 646 | 1116 1116 1116 | | 295 / 0 | −0.49 | −0.54 | 0 |
| OM-1 (0x1002) | L100 | 4095 627 / 4095 281 | 1280 1280 1280 | 1242 1242 1536 | 294 / 0 | +0.15 | +0.14 | 0 / 0 |
| OM-1 | L80 | 4095 627 | 1194 1194 1194 | | 294 / 0 | −0.19 | −0.20 | 0 |
| **E-PM2 `iso-low-2`** (owner's body, `NOTES.md` 10.1) | LOW | **646** / 256 | 1280 1265 1265 | 1195 1180 1521 | 341 / 0 | +0.33 | **+0.33** (camera log) | 0 / 1 |
| **E-PM2 `iso-low-3`** (design, not camera-tested) | LOW | 513 / 256 | 1195 … (I) | 1195 … | 341 / 85 | 0 (I) | U | 0 / 0 |

Bodies without a LOW file, ISO 200 only (V): E-PL6 `4040 256`, `1195 1178 1519`, GainControl 1 (firmware word
0x1301); E-PL5 `4010 256`, `1195 1171 1512`, GainControl 0; E-PM2 stock `4045 256`, `1195 1185 1526`, GainControl
0; E-M5 (0x2000) `4044 256`, `1195 1177 1433`, GainControl 1. The E-M5's third number is the second plus 256, not
plus 341: not explained (U).

What the table shows:

- **The second number of SensorCalibration at LOW names the design: 646 (or 627) = no offset at LOW, 512 = ISO
  200's sensor value** (V, 17 bodies). The E-PM2's own ISO 200 value (256) says nothing by itself: the E-P5 has 256
  too.
- GainControl is "Low gain up" (1) at ISO 200 on the E-P5, E-PL6, E-M1, E-M10, E-M10 II, E-M5 II, E-PL7 and
  E-PL8, as on `iso-low-2`, and "None" (0) on the E-M10 III and E-PL9, as on `iso-low-3` (V).
- BlackLevel2 and ValidBits do not differ between LOW and ISO 200 on any body (V).
- The firmware word (`BodyFirmwareVersion`) seems to hold the version in its high byte (0x10 = 1.0, 0x13 = 1.3):
  I. All studio files are from launch firmware.

### 2.3 The formula

The brief's formula `f = 256 × log2(second number at LOW / second number at 200)` holds only where LOW's offset is
0. The general form, tested on every row (V):

- 256 × log2(LOW number / 200 number) = offset at 200 − offset at LOW.
  E-P5 342 against 341 − 0. E-M1 296 against 295. E-M10 256 against 333 − 77. E-M10 IV 210 against 295 − 85.
  PEN-F 339 against 376 − 39. E-M1 II 422 against 420. OM-1 296 against 294.
- **Sensor gain of the low setting against ISO 200, in stops = log2(LOW number / 200 number) − log2(200 / low ISO).**
  E-P5 +0.34 (measured +0.35). E-M1 +0.16 (+0.17). E-M10 0 (0.00). E-M10 IV −0.18 (−0.18). E-M1 III L64 −0.49
  (−0.47). E-PM2 `iso-low-2` +0.34 (+0.33). `iso-low-3` with 513: 0.00.

So a body's f is not readable from its ISO 200 tag alone. The E-M10 III and IV write 512 at LOW with offsets
341 / 85 and 295 / 85.

### 2.4 Measured RAW levels

Method: `rawpy`, the green pixels less the black level, means of 64 × 64 pixel tiles; tiles kept where both
frames are above 150 and no pixel is above 3300 (2,700 to 4,600 tiles); the median of log2(LOW / 200) less the
exposure difference. The exposure difference is the shutter time rounded to a third of a stop (the aperture is
the same in each pair). The quartiles of the tile ratios are within 0.01 stop of the median in every pair but one
(E-PL7 still life, 0.03). Uncertainty: the lamps and the shutter, about ±0.05 stop, judged from the two pairs of
one body (0.00 to 0.05 apart) and from the gap between the measured value and the tags' value (largest 0.05).

"Measured" in table 2.2 lists the chart pair first and the still-life pair second where both exist.

## 3. Firmware

Block 0 of each update file, decoded with `tools/oetool.py`, searched by byte pattern and disassembled with the
project's `mn10300-elf-objdump`. Offsets are block-0 file offsets. Runtime addresses are given where the base is
known (E-PM2 and E-PL6 0x7E421020, E-M10 0x7D991020, E-M1 0x6DAF1020).

### 3.1 The 2013 design: E-PM2, E-PL5, E-PL6, E-P5, E-M5

| Piece | E-PM2 1.6 | E-PL5 1.6 | E-PL6 1.4 | E-P5 1.8 | E-M5 2.3 | Label |
|---|---|---|---|---|---|---|
| Offset function (32 B, starts `92 F0 62 18 CD`) | 0x27451A (0x7E69553A) | 0x2748D6 | 0x274CF5 (0x7E695D15) | 0x26D85D | 0x346DAB | V |
| Test "ISO 200 or more" (36 B, `18 FA C8 00 06 C0 19 FC CC 22 C2 00 00`) | 0x27453A | 0x2748F6 | 0x274D15 (0x7E695D35) | 0x26D87D | 0x346DCB | V |
| Bytes against the E-PM2 | — | equal but the call displacement | equal but the call displacement | equal but the call displacement | pattern found, not compared whole | V |
| Curve set 0 and set 1, first curve (0x400 B) | 0x32D79C (0x7E74E7BC) | 0x32DC6C | 0x32E190 (0x7E74F1B0) | 0x33A96C | 0x46265C | V |
| The 0x400 bytes against the E-PM2 | — | equal | **equal** | equal | not compared; p values equal | V |
| p0, p1 (where the curve reaches 472), f | 646, 256, 341 | 646, 256, 341 | **646, 256, 341** | 646, 256, 341 | 646, 256, 341 | V |
| ISO list `0000 0500 0600 0655` | none | none | 0x42924E | 0x44613A | 0x55F8EE | V |

- The E-PL6 computes f = 341 from its own curves in its own image. The earlier claim holds (V).
- LOW on the E-PL6 sends 0x0500 and ISO 200 sends 0x04AB, as on the E-P5, whose files show exactly these numbers
  (1280 and 1195) and +0.35 stop in the RAW (V for the E-P5; I for the E-PL6: same code and data, no file).
- Why row 0 for both values and still 0.33 stop apart (V code, `fwmap.py fn 0x7E695262 --dis`): 0x7E695262 limits
  its argument to 0x0500…0x0D00 only to pick the **row of the per-body correction table** (settings tags 0x193A
  and 0x1A4A). It returns the correction, not the gain. The sensor ISO value itself is not limited: 0x04AB goes to
  the sensor as 1195 + correction and 0x0500 as 1280 + correction. The tag 0x0201 shows both numbers on the E-P5
  and on the E-PM2. There is no floor. The exposure module of the E-PL6 is the E-PM2's code but for the six
  functions of `NOTES.md` section 1 (V note).
- The E-M5 2.3 has the same form and the same curves. Its LOW is the 2013 design (I: no LOW file).

### 3.2 The 2014 design: E-M10, E-PL7, E-M10 III, and the E-M1's table

The offset function is gone. In its place (E-M10 offsets; V):

- 0x53A00C `class(Sv, tag 0xC222)`: 0 when the tag is 2; 5 when Sv ≥ 0x0600; **6 below 0x0600 (LOW)**. The same
  21 bytes (`08 1D A5 02 C8 0D 8A 05 18 FA C8 00 06 C2 04 8A 06 88 DE 80 04`) are in the E-PL7 (0x567717), the
  E-M10 III (0x3FEB23) and the E-M1 4.6 (0x32B084).
- 0x53A057 `offset(class)`: reads a table of six 16-bit values, class 1 to 6.
- 0x52D53A (still exposure) and 0x52C092 (ISO bracketing): sensor value = Sv − offset(class(Sv, tag)).
- The firmware's own debug texts name the six values (0x5D37FE…): `DrmValueWide`, `DrmValueNarrow`,
  `DrlValueWide`, `DrlValueNarrow`, `DrsValueWide`, `DrsValueNarrow`. Class 5 is DrsValueWide, class 6
  DrsValueNarrow. Olympus's name for LOW is the **narrow dynamic range**.

| Body | Table at | Values | ISO 200 offset (Wide) | LOW offset (Narrow) | LOW sensor value against ISO 200's | Curves found (p) | Label |
|---|---|---|---|---|---|---|---|
| E-M1 4.6 | 0x543504 (0x6E034524) | 256, 0, 256, 0, **294, 0** | 294 | 0 | +38/256 = +0.15 stop | 646 and 291 (0x5E9D2C, 0x5E9F2C) | V |
| E-M10 | 0x5D4DC4 (0x7DF65DE4) | 256, 77, 256, 77, **333, 77** | 333 | 77 | equal | **512** and 256 (0x580C98, 0x580E98); no 646 curve | V |
| E-PL7 | 0x61E5A0 | 256, 77, 256, 77, 333, 77 | 333 | 77 | equal | 512 and 256 (0x5C4DBC, 0x5C4FBC) | V |
| E-M10 III 1.2 | 0x519EE0 | 256, 85, 256, 85, **341, 85** | 341 | 85 | equal | not found by my search | V table |

- The table values are the offsets the files show (table 2.2) on each of the four bodies, the E-M1 within one
  unit (294 in firmware 4.6, 295 in the launch-firmware file) (V).
- Wide − Narrow is 256 on the E-M10, E-PL7 and E-M10 III: one stop, by a constant. On these bodies LOW is ISO
  200's sensor gain, one stop more light, one stop less highlight room (V files and levels).
- How LOW's picture is made there: the E-M10 and E-PL7 carry a curve that reaches 472 at 512, one stop over the
  ISO 200 curve, and none at 646. So their "N 512" is a curve's own value, not 646 divided by a digital gain (I:
  the curve's reader was not traced). The third number of 0x0201 is the second plus the Narrow value (77 or 85)
  at LOW. Whether that part is a digital gain: U.
- The E-M1 II 3.7, E-M1 III 1.6 and OM-5 1.2 images decode, but neither the 2013 pattern nor this class function
  is in them. Their behaviour is known from the files only.
- E-P5 firmware later than 1.8 and E-M1 firmware between 1.0 and 4.6 were not read. The E-M1 4.1 file in the
  archive still shows 1242 at ISO 200 (V).

## 4. Published data

DxOMark "Measured ISO" (`https://www.dxomark.com/dakdata/graph/sensor/ID/iso`, read again today for 883, 909,
937): E-P5 102 / 102, E-M1 122 / 122, E-M10 108 / 108. The RAW files say the E-P5's LOW saturates 0.35 stop
earlier than that and the E-M1's 0.17 stop. So DxOMark's LOW value is not a separate measurement to that
accuracy, or the bodies they tested differ: U which. Do not use it to tell the two designs apart. IDs of the
bodies missing from `RESEARCH.md` 3.1 were not looked up.

Photons to Photos, page source of `Charts/RN_e.htm` and `Charts/PDR.htm`, every Olympus body with a low point
(log2 values; the low points are marked as extended):

| Body | Read noise, low / 200 (log2 e⁻) | Photographic dynamic range, low / 200 (stops) | Design by our files |
|---|---|---|---|
| E-M1 | 1.83 / 1.76 | 9.04 / 9.12 | no offset at LOW |
| E-M10 | 2.92 / 2.78 | 9.10 / 9.04 | ISO 200's gain |
| E-M10 II | 2.66 / 2.65 | 9.33 / 9.25 | ISO 200's gain |
| E-M5 II | 2.69 / 2.68 | 9.32 / 9.32 | ISO 200's gain |
| E-PL7 | 2.61 / 2.60 | 9.24 / 9.29 | ISO 200's gain |
| E-M10 IV | 1.89 / 1.98 | 9.62 / 9.55 | less gain at LOW |
| E-P7 | 2.25 / 2.35 | 9.66 / 9.57 | no file |
| PEN-F (L80) | 2.56 / 2.56 | 9.43 / 9.37 | ISO 200's gain |
| E-M1 II (L64) | 2.82 / 2.84 | 9.80 / 9.82 | ISO 200's gain |
| E-M1 III (L64, L100) | 2.24, 2.13 / 2.05 | 9.74, 9.53 / 9.74 | L100 more gain, L64 less |
| E-M1X (L64, L100) | 2.19, 2.11 / 1.95 | 9.72, 9.48 / 9.71 | the same |
| E-M5 III (L64) | 2.37 / 2.19 | 9.41 / 9.69 | less gain at L64 |
| OM-5 (L64, L100) | 2.21, 2.07 / 2.03 | 9.78, 9.65 / 9.77 | the same as E-M1 III |
| OM-1 (L80, L100) | 2.31, 2.06 / 1.99 | 9.44, 9.41 / 9.54 | L100 more gain, L80 less |

The dynamic range agrees with the files (I): where LOW has ISO 200's gain it equals ISO 200's within 0.1 stop;
where L100 has more gain (E-M1, E-M1 III, E-M1X, OM-5, OM-1) it is 0.1 to 0.2 stop lower. The E-P5 and E-PL6 are
not in these charts.

Maker statements: nothing beyond `RESEARCH.md` section 2 was found. The firmware's own words "Drange", "Wide" and
"Narrow" (3.2) are the nearest thing to one.

## 5. Conclusions

| # | Point | Label |
|---|---|---|
| 1 | E-P5: LOW has 0.33 stop more sensor gain than ISO 200. E-M1: 0.15 stop more. E-M10, E-PL7, E-PL8, E-PL9, E-M5 II, E-M10 II, E-M10 III: the same gain. E-M10 IV: 0.18 stop less. E-M1 III, E-M1X, OM-5, OM-1 at L100: 0.15 stop more. PEN-F L80 and E-M1 II L64: the same gain | V files and RAW levels; V firmware for the E-P5, E-M1, E-M10, E-PL7, E-M10 III |
| 2 | The E-PL6 is like the E-P5, not like the E-M10: f = 341 from its own curves, LOW at 0x0500, ISO 200 at 0x04AB, +0.33 stop | V code and curves; I for the picture (no LOW file) |
| 3 | `iso-low-2` reproduces the E-PL6 and the E-P5 truly. Nothing is missing: no curve, table row or calibration value. The 0.33 stop is Olympus's own 2013 behaviour | V (E-P5 files against the E-PM2's) |
| 4 | Both builds match something Olympus ships. `iso-low-2` is the E-P5 and E-PL6. `iso-low-3` is the E-M10 line: ISO 200's sensor value at LOW, the offsets 341 and 85 of the E-M10 III, GainControl None at ISO 200 as on the E-M10 III and E-PL9 | V |
| 4a | `iso-low-3` reaches that RAW by its own way inside: the E-PM2's 646 curve and a digital gain of 1.26, where the E-M10 and E-PL7 have a 512 curve. Olympus writes 512; `iso-low-3` writes 513 | I for the E-M10's inside; U for the E-M10 III's |
| 4b | That the RAW is stored before the digital gain on the E-PM2 | U; the camera sheet of `NOTES.md` 10.7 measures it |
| 5 | The E-M5 2.x got LOW in the 2013 form (same function, same curves) | I: no LOW file |

Smallest further checks:

- E-PL6, to make point 2 verified: one ORF shot at LOW by any E-PL6. Read `SensorCalibration` (646 expected) and
  `Olympus_FocusInfo_0x0201` (first number 1280 expected). No measurement is needed.
- `iso-low-3` on the camera: the M pairs of the existing sheet. Expected by the E-M10 III: 0x0201 `1195 x x+85` at
  LOW, the RAW equal to ISO 200's at one exposure.
- To write 512 as Olympus does, where `iso-low-3` writes 513: a constant, or rounding down. Not needed for the
  picture.

## 6. Not obtained, not done

- A LOW file of an E-PL6 or of an E-M5 with firmware 2.x.
- Studio files from `www.imaging-resource.com` (current site) and `www.dpreview.com`: both answer 403 to scripts.
  The old site had the same series.
- DxOMark data of the bodies added here (their IDs).
- The E-M10's recording routine (digital gain, the reader of the 512 curve) and the sensor driver of any body.
- The curve tables of the E-M10 III and later bodies.
- sha256 of the downloaded files were not recorded here; the URLs are stable file names.
