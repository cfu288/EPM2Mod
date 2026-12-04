# 1/8000 s with the mechanical shutter: research and the candidate build `ss-8000`

Date: 2026-12-04. Desk work, function harness and full-boot emulator. Nothing was flashed.

Labels: **V** = instructions, bytes or pages read in this work, or run in the harness or emulator; **I** = inferred;
**U** = unknown. **Tv** is the shutter value 256 × log2(1 / seconds): 1/4000 s = 0x0C00 = 3072, 1/8000 s = 0x0D00 =
3328. All addresses are E-PM2 1.6, block 0, unless a body is named. `SCRATCH` is the session's scratch folder.

## 1. Result

- The candidate `data/builds/ss-8000.json` is the pinned build `snap-focus` plus `data/specs/ss-8000.json`: four
  immediates 3072 become 3328. Label **2026.12.12**. sha256
  `e0554632aa0f51d2b9392eb0ba32d4ab3ac66be600c2f2906f59199863e761a1` (no-stabilizer variant `a8be3e50…d728f`).
- 1/8000 s is offered in **S and M**. P and A keep 1/4000 s. Flash sync, bulb and movie are unchanged.
- The E-P5 1.8 has 3328 at the same four places and the same driver path for a normal still. Nothing read in either
  firmware shows a different mechanism or a short-time correction.
- What the E-PM2's shutter unit does with a 122 µs delay is **U**. Only the camera can show it (section 9).

## 2. The shutter path

| Step | Address | What it does | Label |
|---|---|---|---|
| Value lists of setting 4 (shutter speed) | records 0x7E84A6CC, 0x7E84A6E0, 0x7E84A6F4; lists 0x7E849322 (59 values), 0x7E849398, 0x7E8493E8 | 1/3, 1/2 and 1 EV lists; each ends at 0x0D00; byte sizes 0x76, 0x50, 0x2A include that value | V |
| Mode-conflict maps of setting 4 | record 0x7E825E34, 15 blocks | Maps go up to 0x0E00; no map stops at 0x0C00 | V |
| Range for the arrow pad | 0x7E695444 (in `exp_cal_still` 0x7E693D00) | Result +36 = fastest Tv: `mov 3072,d0` at 0x7E695474, or X-Sync (mode +16) with flash; +38 = −1536 (60 s). Movie (modes 89, 90): 1280..3072 | V |
| Range published | 0x7E586D9F | Copies result +36/+38 to RAM 0x60515E04/06 and result Tv to settings tag 0xA02A (info 3000) | V |
| Range read | `api_rec_Get_ShutterRange` 0x7E688708 → 0x7E587158 | Used by the step functions of setting 4 (0x7E7012D3 next, 0x7E701359 previous) and by the GUI (0x7E97538A text, 0x7E975445 `getShutterSpeedLimit`) | V |
| S (and P, A, scenes) | Tv corner resolver 0x7E6944D5 | `mov -1536,d1; mov 3072,a0; call 0x7E6A8EA4` (clamp) at 0x7E69452F | V |
| M | manual path 0x7E69464B | The same clamp at 0x7E69468D | V |
| P, A | program records 0x7E7DB508 | Fastest Tv corner is the table value 0x0C00 (note of 2026-11-17, not re-read; the harness run in section 6 shows P and A stop at 0x0C00) | V run |
| Still time chain | 0x7E65D763 → 0x7E635FB5 → 0x7E636317 | Tv of the shot → 0x7E63642D → cap 0x7E695679 → 0x7E6364EF → 0x7E69B34C | V |
| Cap | 0x7E695679 | min(Tv, cap); cap = `mov 3072,d1` at 0x7E6956B4, or with a flash record min(flash state 0x7E5E2976, tag 0x94BA X-Sync) | V |
| Tv → microseconds | 0x7E69B34C, helper 0x7E507D75 | 0xF4240000 / (2^(Tv/256) × 65536 / 16); 0x0C00 → 244, 0x0D00 → 122. The helper takes whole stops up to 15 | V run |
| Correction branch | 0x7E636397, 0x7E6363D6, 0x7E63640A | Only when shot flag 0x100 is set: Tv reduced by a table value (RAM pointer 0x60554668) indexed by a lens value (0x7E51F326). When it is set: U | V code |
| Sender | 0x7E65D276 → 0x7E6558AD | Request +4 = microseconds, +8 = Tv. Test mode (0x6056EB60 bit 0x400): 250 or 100000 µs | V |
| Driver handler | 0x7E513C93 | delay = time + offset (0x7E51466D: s32 at parameter block +40). Up to 36000 µs: one timed sequence | V |
| Offset | loader 0x7E516933 | +40 from settings tag 0x2DFA (s16), lead time +44 from tag 0x2DEA. Value on a camera: U (the emulator has no adjustment data) | V code |
| Sequence builder | 0x7E514434, jump table 0x7E737744 (14 cases) | delay > 0: output word 0x8C, times lead (1), delay, 2 steps. delay = 0: word 0x0C, 1 step. delay < 0: word 0x4C, times lead, −delay, 2 steps. No minimum, no table by speed | V run |
| Timer | 0x7E51018F, 0x7E510829 | Five steps to 0x9A300028..78; count = µs × (clock / 1000) / 1000, 20 bits; clock = 0x7E46AB96(2), from PLL registers at 0x98800000: rate U | V code |

Which magnet each output bit drives: U. That 0x8C / 0x4C swap the order of the two curtain releases: I.

A callback (pointer 0x6056EC44, +4) gets the microseconds in 0x7E65CEB7 and can set shot flag 0x200. Not read: U.

A factory routine with the string "Shutter" (0x7F0D23F5) builds default parameters with the triplets 1536, 512,
2816 and 1536, 512, 3072. Read as Sv, Av, Tv this is an adjustment at 1/2000 s and 1/4000 s: I.

## 3. The sites of the constant 3072

57 instructions in the function listing have the immediate 3072 (`sites.py` in `SCRATCH/ss-8000/`). The earlier count
of 52 left out four `btst` and one `or`.

| Site | Function | Class | What it does | Change |
|---|---|---|---|---|
| 0x7E695474 | 0x7E695444 | user limit | fastest speed of the range | **3328** |
| 0x7E694532 | 0x7E6944D5 | user limit | Tv clamp, program line | **3328** |
| 0x7E694691 | 0x7E69464B | user limit | Tv clamp, M | **3328** |
| 0x7E6956B4 | 0x7E695679 | internal clamp | cap before the time is made | **3328** |
| 0x7E695455 | 0x7E695444 | movie limit | movie range 1/30..1/4000 s | no |
| 0x7E694793, 0x7E694799 | 0x7E694780 | movie limit | clamps 1280..3072 beside an ISO clamp 1536..2560 (I: movie) | no |
| 0x7E6965B0, 0x7E6965B6 | 0x7E69658F | movie limit | modes 89, 90 only | no |
| 0x7E65D7A8 | 0x7E65D763 | test mode | debug flag: Tv 3072, 250 µs | no |
| 0x7E5EAF5D (and 0x7E5EAD69) | 0x7E5EA6BD | debug shell | number → Tv or Sv of a debug command | no |
| 0x7E5F3D0C | 0x7E5F3B02 | debug print | Tv → "1/8s" … text | no |
| 0x7E632845, 0x7E632A00 | 0x7E6326FD, 0x7E632889 | debug | "Expcal Movie / Still Start" sweeps up to 3072 | no |
| 0x7F0D24B5 | 0x7F0D23F5 "Shutter" | factory defaults | see section 2 | no |
| 0x7F0CC211, 0x7F0CC339, 0x7F0CC46A, 0x7F0CE8A9 | "Sense", "Defect" | factory defaults | lists 2560, 2816, 3072 (I: ISO values) | no |
| 0x7E6A30F5, FB, 10F, 115 | 0x7E6A30CA | ISO (I) | clamp 256..3072 of a value built on 1536; the E-PL6 lowers that 1536 to its ISO floor | no |
| 0x7E57B264 | 0x7E57AE08 | ISO (I) | image pipeline ramp between 2816 and 3072 | no |
| 0x7E597879, 0x7E59CA2A, 0x7E59CB56, 0x7E59FAC3 | 0x7E59xxxx | unrelated | command codes 0x300, 0xA00, 0xB00, 0xC00, 0x2100 | no |
| 0x7E550C5F, 0x7E575A60, 0x7E941798 | — | unrelated | ramps 1024, 2048, 3072, 4096 … | no |
| 0x7E54E3D6, 0x7E5D3619, 0x7E5D52DA, 0x7E5D7E44, 0x7E5D85A8, 0x7E554B54 | — | unrelated | structure offsets and fixed-point arithmetic | no |
| 0x7E571C39, 0x7E5E3965, 0x7E6E1618, 0x7E6E1DE3, 0x7EA22CCF, 0x7EA3FBD6 | — | unrelated | sizes, video out, histogram parameters | no |
| 0x7E95B257, 0x7E9623C1, 0x7E9ED429, 0x7F0C7EFE, 0x7EE06C17, 0x7EE06E35, 0x7EE077ED, 0x7EE079F3 | — | unrelated | register bits and masks | no |
| 0x7EF474C6, 0x7EF5C170, 0x7EF70E24, 0x7EF72EB4, 0x7EF94B64 | — | not code | data pages decoded as instructions | no |

The classes "unrelated" and "ISO" rest on the 15 instructions around each site, not on a full reading of each
function.

## 4. The E-P5 1.8 and the PEN-F 3.1

Read by a second agent in `SCRATCH/ss-8000/ep5/` (map base 0x7E101020); the four limit sites, the movie branch and
the offset function were read again here in its listing (V). The rest of the table is its reading (V by that agent).

| E-PM2 | E-P5 | Finding |
|---|---|---|
| 0x7E695474 `mov 3072,d0` | 0x7E36E7CB `mov 3328,d0` | range; the movie branch keeps 3072 (0x7E36E7AC) |
| 0x7E694532 | 0x7E36D73C `mov 3328,a0` | program-line clamp |
| 0x7E694691 | 0x7E36D8DB `mov 3328,a0` | M clamp |
| 0x7E6956B4 | 0x7E36EA13 `mov 3328,d1` | cap; flash branch the same |
| time chain 0x7E636317..0x7E636510, 0x7E69B34C | 0x7E306B0E.., 0x7E3746E5 | same instructions |
| handler 0x7E513C93, offset 0x7E51466D | 0x7E1D63E3, 0x7E1D734D (+44, tag 11770) | same class 1: cases for delay < 0, = 0, > 0, words 0x4C / 0x0C / 0x8C, one offset |
| builder 0x7E514434 (14 cases) | 0x7E1D7008 (21 cases) | cases 16–20 are a second timed path (MEC code 24), chosen by a shot flag and gated at Tv ≤ 2133 (1/320 s): not the 1/8000 s path |
| loader 0x7E516933 | 0x7E1D99E9 | two more tags (13082, 59313), for the second path |
| timer 0x7E51018F, 0x7E510829 | 0x7E1D2702, 0x7E1D2D9C | same registers, same clock id |
| MEC codes 0–18 | 0–33 | most are renumbered; 22 and 24 are new and not on the normal still path |

So the E-P5 differs from the E-PM2 on the normal still path **only in the four limits** (firmware). Whether its
shutter unit is another part: U; the values of its calibration tags: U.

PEN-F 3.1 (base 0x60021020): handler 0x6014BCD8 has the same three cases and output words, from ROM templates; no
correction by speed was found. Its exposure module was not read.

## 5. Hardware evidence

Documents are in `SCRATCH/ss-8000/hw/` (collected by a second agent; four quotes checked here in the saved files).
No maker document gives a curtain travel time, a slit width, a part number or the unit's maker for the E-PM2, E-PL5,
E-M5 or E-P5. The patents below are Olympus's, name no camera model, and are quoted from Google's machine translation.

| Statement | Quote | Document |
|---|---|---|
| The curtains run at one speed; the delay sets the time | "the curtain speed Cs of the front curtain 311 and … of the rear curtain 312 can be constant independently of the shutter speed. The shutter speed can be determined according to the slit interval D or the traveling start timing of the rear curtain 312." | US20170289476A1 [0061] |
| A 1/8000 s delay is not 1/8000 s of exposure | "even if the energization to the trailing curtain locking magnet 144 is canceled 1/8000 seconds after … the obtained shutter time (exposure time) is not necessarily 1/8000 seconds." | JP2010217277A [0036] |
| Example of the error and its correction | "the target second time is 122 microseconds, and the actual second time is 142 microseconds." | JP2010217277A [0050] |
| The error is one value for all speeds | "the shutter time error … has a property that is substantially constant even when the shutter time is changed." | JP2010217277A [0059] |
| Unequal curtains give an uneven frame | "−40 microseconds near the upper end … −30 microseconds near the center … −20 microseconds near the lower end" | JP2010217277A [0105] |
| E-P5 sync | 1/320 s with the built-in flash, 1/250 s with an external flash | Olympus Japan release, 2013-05-10 |

The firmware matches the patent: one signed offset for all speeds (section 2).

Arithmetic (I), from the manual's sync speed 1/250 s (p.117) and frame height 13.0 mm (p.116), with both curtains at
one constant speed: a curtain crosses the frame in at most 4.0 ms; the slit is at least 0.81 mm at 244 µs and
0.41 mm at 122 µs; a third of a stop at 1/8000 s is +32 or −26 µs.

## 6. Design

Least change: `experiments/2026-12-04-ss-8000/scripts/mkspec.py` writes `data/specs/ss-8000.json`, four `mov`
immediates of equal length (12 bytes, 4 of them differ), with the stock bytes asserted. All four are in segment 1,
because the exposure module is there. No new code, no hook, no space used.

- S and M only. P and A would need the table value in the program records; left as a follow-up so that the first
  camera run changes the user-set speed only.
- Kept: the flash branches (range and cap), bulb (0x8000 passes the clamps as before), every movie clamp.
- No Debug Log event. It needs new code and a hook in the still sequence of segment 1 and a new log dictionary; that
  is more risk than the four edits themselves. Follow-up: one event at 0x7E65D313 with Tv, microseconds and the
  offset (tag 0x2DFA), in a debug build.
- No halving probe: the driver has no clamp below 250 µs (section 2), so the plain limit change is the direct test.

## 7. Emulator results

Function harness (stock code, stand-ins named in the scripts):

- `results/expcal.txt` (`scripts/expcal_ss.py`): stock gives Tv 0x0C00 for a user value 0x0D00 in S and M; with the
  spec S and M give 0x0D00 (S opens the aperture one stop), 0x0CAA stays 0x0CAA, range fastest 0x0D00; P and A stay
  at 0x0C00; with flash on the range and the Tv are X-Sync (0x0800) in both; bulb unchanged.
- `results/time-chain.txt` (`scripts/time_chain.py`): cap → microseconds → driver handler up to the entry of the timer
  writer 0x7E51018F. Stock: Tv 0x0D00 → cap 0x0C00 → 244 µs. With the spec: 0x0C55 → 193, 0x0CAA → 154, 0x0D00 →
  122 µs, 0x0E00 → 122 µs. Sequences for offsets 0, −100, −122, −200, +100: 2 steps with word 0x8C, 1 step with
  0x0C at delay 0, 2 steps with 0x4C below 0. **The harness stops there: no register is written, there is no timing
  unit and no shutter.**

Full boot (`scripts/ssplay.mjs`, screenshots in `results/s/`):

- **The arrow pad does not change the shutter speed in the emulator**, on any build: in the state ShootingModeDirect
  the UP event is not taken (`CheckEvent:FALSE`), and the step functions of setting 4 never run. The emulator has no
  live view, so the exposure task does not run. The script therefore writes the range (RAM 0x60515E04/06) and the
  setting (tags 0x80DA, 0xA02A) itself, with the values of the harness. What the screenshots prove is the drawing and
  the storage, not the key path.
- `s-4000.png`, `s-5000.png`, `s-6400.png`, `s-8000.png`: S shows 4000, 5000, 6400, 8000. `m-8000.png`, `m-bulb.png`:
  M shows 8000 and BULB.
- `pinned-s-setting-0d00-range-0c00.png`: the pinned build with the setting at 0x0D00 shows 4000 (the GUI limits the
  text to the range), so a setting kept from this build is harmless on another build.
- Power cycle: POWER, new start: tag 0x80DA is 0x0D00 and the screen shows 8000 (`s-8000-after-power-cycle.png`).
- Reset: Shooting Menu 1 → Reset/Myset → Reset → Yes: tag 0x80DA goes from 0x0D00 to 0x0800 (`s-after-reset.png`).
- **Myset: not shown.** Myset1 → Set, then a load, did not bring back the value; a control with 1/2000 s (0x0B00)
  failed the same way, so this is a limit of the stand-in or the emulator, not of the new value.
- Menu crawl `p-nocard-shallow` against the pinned build: 356 screens the same, 1 differs: the Firmware screen's
  label (`results/crawl-firmware-label.png`, `results/crawldiff-report.txt`).

Checks, each exit 0: `uv run epm2mod make ss-8000`, the same with `--disable-ibis`, `tools/freespace.py check
--build` (both variants), `emulator/hookcheck.py` (0 new transfers), `emulator/boot-test`,
`emulator/update-path-test`, the unit tests (353), `uv run epm2mod generate --check`, `gen/run.sh --check`.

## 8. Risk

- **Hardware: the evidence shows no mechanical risk.** The driver gives the timing unit the same kind of sequence
  for every time up to 36 ms; only the delay between the two release steps changes, and it already handles a delay of
  0 and below (V, section 2). The curtains are driven by springs at one speed (patent, section 5). That the E-PM2
  unit is built this way is I: no document for this unit was found.
- **Pictures at 1/8000 s can be wrong:** too dark or too bright as a whole (the offset was adjusted for speeds up to
  1/4000 s), uneven from top to bottom (unequal curtains: twice the effect of 1/4000 s), dark bands or a black frame
  if the slit closes.
- Not checked: Super FP flash (the cap for that case is now 3328 too), AE bracketing and program shift at the new
  limit, sequential shooting, anti-shock, what EXIF records, live view brightness at Tv 0x0D00.

## 9. What only the camera can show

Mode M, ISO 200, RAW + JPEG, no flash, IS off, tripod, an evenly lit plain wall out of focus, daylight.

1. Ten frames at 1/4000 s and an aperture that puts the wall at mid-grey. Ten frames at 1/8000 s, one stop wider
   open. Ten frames at 1/4000 s with the same wider aperture (for the ratio).
2. Read the mean of the green RAW channel per sensor row.

| Outcome | Meaning |
|---|---|
| 1/8000 : 1/4000 at the same aperture is 0.50 in every row, in all frames | 1/8000 s works |
| The ratio is the same in every row but not 0.50 | the offset does not fit at this speed; the size is the exposure error |
| The ratio changes from top to bottom | the curtains differ; the slope is the evenness error |
| The ratio changes from frame to frame | release jitter |
| Dark bands or black frames | the slit closes: this unit does not reach 1/8000 s |

Also: 5000 and 6400 appear in S and M, P and A stop at 4000, EXIF ExposureTime of the frames.

## 10. Not verified, excluded

| Claim | State |
|---|---|
| Curtain travel time, slit width, maker or part number of any of these shutter units | no primary document found |
| E-PM2 and E-P5 shutter units are the same or different parts | no parts list or service manual found |
| The timer's clock rate and resolution | not derivable from the code; the registers are not modelled |
| The value of the offset (tag 0x2DFA) on a camera | unknown; follow-up log event |
| Which output bit is which magnet | unknown |
| The key path from the arrow pad to the step functions | not run (emulator limit); read only |
| Myset with the new value | not shown (section 7) |
| ISO 516 tolerances | text not obtained |
| The E-P5 program records, MEC codes 32 and 33, the PEN-F exposure module | not read |

## 11. Camera result (2026-12-04): 1/8000 s is not usable on this shutter

Decision (owner, 2026-12-04): the fastest speed stays 1/4000 s. The candidate is not pinned. Its patch spec and build
description are not in the repository; `scripts/` holds the generator that writes them.

Two bodies ran the candidate (`docs/camera-log/2026-12-04-ss-8000.md`). Each shot one steady scene in M at f/1.8
with the M.Zuiko 45mm F1.8, at 1/1000, 1/2000, 1/4000 and 1/8000 s. `scripts/shutter_evenness.py` divides each set's
row means by the 1/1000 s set of the same body, which removes the scene and the lens.

![A plain grey wall as each shutter speed renders it on two bodies, with the speed each edge really got](results/shutter-wall.png)

The tiles take 1/1000 s as exact, so their speeds are a little faster than the fitted ones in the table below. The
same data as curves, in stops:

![Exposure error across the frame at 1/2000, 1/4000 and 1/8000 s on two bodies](results/shutter-evenness.png)

Numbers: `results/shutter-evenness.csv` (exposure error in stops against 1/1000 s, in 16 bands of the picture's
height).

| | Body 1 (serial BGC5…, ISO 200) | Body 2 (serial BG55…, ISO 1600) |
|---|---|---|
| 1/4000 s, mean | about 1/5100 s, −0.34 stop | about 1/5000 s, −0.32 stop |
| 1/4000 s, across the frame | 0.30 stop | 0.48 stop |
| 1/8000 s, mean | about 1/13900 s, −0.79 stop | about 1/13400 s, −0.74 stop |
| 1/8000 s, across the frame | 0.84 stop | 1.43 stop |

(V, measured. The table's times come from a straight-line fit of signal against nominal time per band; body 1
without the top eighth, where the scene changed between the passes.)

- Every speed loses a fixed time, about 50 µs on average on both bodies, and the loss grows from the top of the
  picture to the bottom: 33 to 74 µs on body 1, 22 to 87 µs on body 2 (V). The second curtain gains on the first
  (I).
- The limit change works as built: the dial reaches 1/8000 s in M and the EXIF records it (V).
- An offset in the driver could centre the mean. Nothing in the firmware changes the slope: the driver sets one
  delay for the whole frame (V code, section 3). After centring, 1/8000 s would still be about 0.5 stop uneven on
  body 1 and more on body 2, and 1/5000 s about 0.3 and 0.5 stop.
- Body 1's frames are dark (13 to 168 counts above black), so its mean has an error of about 11 µs per 2 counts of
  black level. Body 2's frames are 12 times brighter and agree.
- Not measured: a body of another production batch, other temperatures, the E-PL5.
