# Sharpness in RAW Data Edit, for Custom1 and Custom2 (2026-12-30)

This is the first part of issue 186: the photographer sets the sharpness of a film simulation in the camera. It follows
the feasibility study in `experiments/2026-12-28-raw-edit-options/NOTES.md`.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the stock v1.6 bytes, "V emulator" is seen in a
run. Section 11 has what the camera has shown so far.

## 1. User stories

1. I develop a RAW with a film simulation and find it too soft or too crisp. I open Custom1, set Sharpness, and get a JPEG
   with that sharpness.
2. I keep a crisp version in Custom1 and a soft one in Custom2, so that I can develop the same RAW both ways.
3. When I leave Sharpness at 0, my JPEG is the one that I got before.
4. When I come back tomorrow, my two values are still there.
5. My other film simulations and my new photos do not change.

## 2. Acceptance criteria

| ID | Criterion | Judged by |
|---|---|---|
| A1 | The Custom1 and Custom2 strips have the row Sharpness, with -2 to +2 in steps of 1. The other nine rows keep their order, icon and values | emulator screenshots, settings read back |
| A2 | Each slot keeps its own value | emulator: settings 632 and 633 |
| A3 | A development with Custom1 or Custom2 uses the slot's value, with a film simulation and with a normal Picture Mode | emulator: the sharpness in the take context and the gain words |
| A4 | At 0 the numbers for the image stages are the ones of webcam-19 | emulator: table memory is equal |
| A5 | [Current], ART BKT and new photos do not use the value | emulator: no `raw_sharp_use` event, take context 0 |
| A6 | A changed value makes a new preview. An unchanged one does not | emulator: the change check's answer |
| A7 | The value stays after power-off. Reset Full sets 0 | emulator |
| A8 | The log shows the row, each stored value and each value in use | emulator: the decoded log |
| A9 | Every console command but p03 and p05 to p11 answers as before | emulator: the console comparison |

## 3. The dead-end questions

| Question | Answer |
|---|---|
| Where do the row order and the icons live? | In five tables of segment 3 (section 4), each named by one constant. V code |
| Does a tenth row fit? | Yes. The page object holds the number of rows and takes its lists from the heap by that number. Four loops have the number as a constant. The strip shows seven rows and scrolls. V code |
| Is there a place for each slot that stays after power-off? | Settings 632 (tag 0x9D39) and 633 (tag 0x9D49): signed bytes in the MODE bank, default 0, named by no stock code. V code |
| What do Mysets, Reset and the settings snapshot do with it? | The same as with Hi and Sh of the strip (497 to 500). Mysets and Reset Basic have none of these ids in their lists. Reset Full sets 0. The snapshot can put both back (`data/cam/restore.tsv`). V emulator |
| Does a changed value make a new preview? | Not by itself. The check 0x7EACF5D6 compares 16 bytes that are all in use. Its last field is the white balance in kelvin, a multiple of 50, so the patch adds the sharpness to it. That field is only compared. V emulator: OK after a change renders again, OK without one does not |
| Does only PENPAL lose code? | Yes: p03 and p05 to p11 (section 5). V code |

## 4. The strip (V code)

| What | Address (Custom1, Custom2) | Rows |
|---|---|---|
| Row order, u32 setting ids | 0x7F001E2C, 0x7F001E50 | 9 |
| Column icons {id, list, list of the selected icon, count} | 0x7F002674, 0x7F002704 | 9 |
| Label and slider {id, type, pointer, count} | 0x7F0030C0, 0x7F003108 | 6 |
| Bar at the bottom {id, type, kind, lists, count} | 0x7F003150, 0x7F003204 | 9 |
| Values that a setting can take, one table for all settings | 0x7E84A0B8, 505 records | 505 |

The new row stands after the aspect ratio and before Noise Filter. The seven rows of the first screen stay as they are.
The row uses Olympus's text 256 "Sharpness", which every menu language has, and Olympus's "S" pictures 0x55A and 0x57D.

The table of values has no free record. Settings 293 and 446 have a record, but no code, menu or page names them, so
their records now serve 632 and 633. Setting 446 belongs to a page "EVF Info Settings" that no menu of the camera
opens; the other three settings of that page already serve Debug Log, the card runner and Load Looks.

## 5. The code space

The owner allows the developer commands `sdk api` p01 to p34 of the PENPAL accessory as code space. The strict reference
test of `gen/card-runner/mkspec.py` searches the whole image for each address inside a handler, in all four address
forms, and the disassembly for each call, jump and branch into it. For p03 (0x7E9BA312, 440 bytes) and for p05 to p11
(0x7E9BA504, 868 bytes) it finds each handler's own word in the command table and nothing else, on stock and on webcam-19.
The patch uses 1,210 of these 1,308 bytes.

- **p02, p04, p12 and p34 are not free.** The test fails for them. For p34 the hits are real: the functions after it load
  addresses inside its last bytes (0x7E9BB889 and 0x7E9BCD6E).
- **p13 to p33 pass the test but are a poor choice.** Earlier specs of the same build put code there and gave it back, and
  the build tool refuses a new owner for the bytes that happened to be equal to Olympus's.

What the eight commands do on the stock camera, from the emulator (`data/cam/sdk-api.tsv`): p03 requestConnection, p05
searchDevice, p06 cancelSearchDevice, p07 sendImage, p08 cancelSendImage, p09 requestPairing, p10 cancelPairing and p11
waitRequest each print API_ERROR_FAIL without the accessory. In the patched build they print nothing. The PENPAL menus
call the functions behind the commands, which stay.

## 6. Contrast: no row

On an ART entry the Contrast value changes no image stage, and Hi and Sh do (V emulator, feasibility study section 3).
Hi and Sh are on the strip for each slot. Hi up with Sh down is an S-curve, which is more contrast, and the other way
round is less. A Contrast row for film simulations could only write those two values again, so it is left out.

## 7. Range

-2 to +2 is the range of Sharpness in Olympus's own Picture Mode menu. The stage takes the value plus 5 as an index from 0
to 10. With a normal Picture Mode the value adds to the Picture Mode's own sharpness, so the sum is -4 to +4 and stays
inside (V code).

## 8. Test plan, emulator

Each case has one reason to fail. The cases are in `cli/tests/features/test_raw_sharpness.py`.

1. The strip shows the row with its text and value, and the keys change the setting between -2 and +2 (A1, A2).
2. A development with the slot has the value in the take context for an ART entry (A3), and 0 with [Current] (A5).
3. The table memory at 0 is equal to webcam-19's, and at -2 and +2 only the sharpness gains differ (A4).
4. After a change the next OK renders again (A6).
5. The value stays over a restart (A7).
6. The log has `raw_sharp_row`, `raw_sharp_set` and `raw_sharp_use` with these values (A8).
7. The existing checks: hookcheck, boot-test, update-path-test, free space, menu comparison, artbkt-test, the console
   comparison with p03 and p05 to p11 declared (A9).

## 9. Test plan, camera (no person)

The computer drives the camera over USB. Each case takes one RAW and develops it. The camera records the sharpness that it
used in each JPEG (Olympus's CameraSettings, tag 0x0506), so the file itself is the proof.

1. `test_film_simulation`: Custom1 has a film simulation. Develop at -2, then choose Reset and develop at +2. Pass: the log
   event `raw_sharp_use` and the JPEG each have the value that was set, and the JPEG at +2 has more fine detail. Fine
   detail is the mean absolute difference of neighboring pixels in brightness. Both JPEGs come from one RAW, so only the
   setting differs.
2. `test_custom2`: Custom1 has +2 and Custom2 has -1. Develop with Custom2. Pass: the log and the JPEG have -1.

Only the camera can show how strong a step looks, and whether the picture has halos at +2. The code is in memory that no
camera-tested build runs code from, so the first flash also tests that.

## 10. Results, emulator (build raw-edit-sharpness-1)

sha256: `bec3729e52e4efb16df6b02f5b89e74dd1efee6d787b03b62bd0910469b32bf0`, with Disable IBIS
`080cb18422af87800e2da8b62d08d01d8ee6344c99f3895814b534ab0772c100`.

| Check | Result |
|---|---|
| hookcheck | pass: 114 early-to-late transfers, 0 new |
| boot-test, update-path-test, free space | pass for both variants. The free-space check notes that the code area is new |
| `test_raw_sharpness.py`, ART BKT and Debug Log cases | 44 runs pass |
| The two camera cases, rehearsed with the ART BKT ones | 20 runs pass |
| `emulator/artbkt-test` | pass |
| Menu comparison with webcam-19 | 3,202 screens, 0 differ. It does not open RAW Data Edit |
| Strip screenshots, both slots | the row shows "S", "Sharpness -2" to "Sharpness +2" and a bar with five steps. The other rows are as before |
| Table memory at 0 | equal to webcam-19 for Natural and for an ART entry (A4) |
| Table memory at -2 and +2 | only a few gain words differ |
| First 64 KB of the JPEG at 0 | byte for byte webcam-19's, for Natural and for an ART entry |
| JPEG at -2 and +2 | tag 0x0506 has the value |
| Mysets, Reset Basic, Reset Full | the first two leave both values, the last sets both to 0 |
| All release cases of every feature, few start settings | 2,182 cases. 2,078 passed in the full run. The other 104 pass in a second run of their three test files: 101 needed the five case differences that webcam-19 declares too (`docs/release-tests/raw-edit-sharpness-1.json`), and 3 expected the wrong value in SCN |
| [Current] in SCN | records sharpness -1, and 0 in the other shooting modes, the same on webcam-19 and on this build (29 start settings each) |
| Console comparison | 1,686 lines against stock. All 11 lines of p03 and p05 to p11 differ, as declared. Another 32 lines (`sdk api n01` to `n34`, `flash running`, `speed` and `trace`) differ too and are not declared in `test_console.py`; they differ in the same way on webcam-19, and this build equals webcam-19 there. So `test_console_as_stock` fails on this build because of webcam-19 |

### Limits of the lab

webcam-19 behaves the same in each of these, so the patch is not the cause.

- After two developments of one RAW, the third one renders nothing. The camera case therefore uses two values.
- When playback starts with another display than the plain one (setting 27), Custom1 stops the lab at 0x801E. The feature
  cases start with the plain display. The camera passes `ART BKT in RAW Data Edit.custom1_name` on webcam-19.
- When all eight Mysets are saved, Sel. Image does not open the RAW. The rehearsal of a case with one RAW starts with no
  saved Myset. Before, the rehearsal of `custom1_name` developed nothing and still passed.

## 11. Results, camera (Disable IBIS build, 2026-12-30)

The build was written over USB with `epm2mod camera flash`, and the camera started with label 2027.03.18
(`docs/camera-log/2026-12-30-raw-edit-sharpness-1-usb.md`). So the camera runs code from the new code space.

One RAW was developed six times on the camera with Custom1: once on webcam-19, then on this build at 0, -2, -1, +1 and +2.

| Check | Result |
|---|---|
| At 0 against webcam-19 | no pixel differs |
| Edge contrast at -2, -1, 0, +1, +2 | 9.54, 10.86, 12.33, 13.11, 14.09: it rises at each step |
| Difference in L* between neighboring steps, on detail | 0.66, 0.65, 0.70, 0.79. The target was 1.0 for each step, and it was missed |
| Halos | none that stand out, by eye |

The limit of 1.0 L* was set before the run, as about the smallest difference that a person sees side by side. One step
alone is under it, and two steps together are over it. The owner left the decision to this test, and the steps stay: each
one is one step of Olympus's Sharpness in the Picture Mode menu, so the same number means the same sharpness in both menus.
From -2 to +2 the edge contrast rises by 48 %.

`Light Box.two_photos` passed on this build, run by a card script with the USB power cut by a relay
(`experiments/2026-12-29-test-rig/NOTES.md`). The source that ran differs from the one in the repository in its first
comment line only.

Not run yet: the two camera cases of section 9, and the release cases that the build makes due.
