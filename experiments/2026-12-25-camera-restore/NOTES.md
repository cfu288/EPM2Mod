# Putting a camera back to a snapshot (2026-12-25)

Goal: save everything a photographer set on a camera, and put it back after a test. Image: webcam-17 Disable IBIS,
sha256 `8ab373f2a4319645ae99f8477bdfcc64440d8e2574e808f4753fa18a161076b8`. Labels: V verified, I inferred, U unknown.
Nothing here has run on a camera yet.

## What the camera keeps

| Part | Where | How a restore writes it | Label |
|---|---|---|---|
| Current value of an id | its own parameter tag | `app Set_CameraInfo` | V code, V lab |
| Stored value, ids 0 to 700 | tag 0x8B54 | `app Set_CameraUserInfo` | V code, V lab |
| Bank 0 and 1, ids 0 to 700 | tag 0x8B64, 2 x 701 values | `mcon Set_CameraBankInfo ID BANK VALUE` | V code, V lab |
| Myset flags | ids 1000 to 1007, tag 0x8981 | `app Set_CameraInfo` | V lab |
| Settings inside the Mysets | tag 0x85D4, 9 x 1,402 values | `prm setval IIII85d4 VALUE` (hex) | V lab |
| The mode dial | tag 0x9954 | `prm setval 9954 VALUE` | V lab |

`app tool getmodeinfo` prints the first three parts and the flags. It does not print the last two.

**A write is a plain store (V code).** Set_CameraInfo 0x7E67F882 checks a lock byte and calls the parameter setter
0x7E457CED. The stored value (0x7E67FC78) and the bank value (0x7E67FC26) go to the same setter. None of them runs the
mode controller's rules (0x7E6FF3ED), which is what a menu calls. Only id 6 (ISO) passes a conversion (0x7E6A9359).

**V lab:** each of the 736 ids got another value in its current and stored place. Each time that one id changed, no
other did, and the old value went back. `test_every_setting_takes_a_write` repeats it.

**Where it is kept (V lab, `prm getdevice`):** 730 ids are in the MODE store, which `prm psave 8` writes to flash. So are the
tags above. Ids 617, 618, 1008, 1029 and 1032 are in CPRAM, which a power-off clears. Id 1030 is in battery-backed RAM.

## Which ids are choices

Without a choice of the user, the lab changed no id in 5 s of live view, by opening and closing the menu, or by three power
cycles, one with no clock and one with no card. Seven ids are the camera's own state: the five in CPRAM, 57 (the
lens's focal length, read again at each Myset save: 0x7E700E3A calls api_rec_Get_FocalLength), and 337 (the last place
touched on the top menu). A restore writes them too, and does not fail when they read otherwise after it.

Flash RC Mode On rewrites 99, 180, 332 to 335 and 459 to 462. They are ordinary values: all ten went back.

## Results in the lab

Each run: the camera's own table, mode P by the mode screen, the script by the cable runner, the restore, a new reading,
a power-off by the button, and a last reading. Compared: all four columns of 736 ids, the dial, the saved Mysets, and the
pictures of live view, Shooting Menu 1 and Shooting Menu 2.

| Start | Run | Different before the restore | After it | After a power-off |
|---|---|---|---|---|
| second camera (mode S) | each of the 7 release scripts, whole | 25 to 63 values | 0 | 0 |
| second camera | release-2 and regression-shipped, stopped at 50 % (in the menu, GUI 0x5701) | 39, 28 | 0 | 0 |
| second camera | Flash RC Mode On by keys, the cable out in the first restore | 10 ids | 0 | 0 |
| test camera (4 Mysets saved) | release-1 to 60 %, release-2, stress-1 (resets all Mysets) | 53, 38, 371 values | 0 | 0 |
| both cameras | all 7 scripts, whole and to 50 % (`test_after_a_script`, 28 runs) | not counted | 0 | 0 |
| the test camera's settings | restored to the second camera's | 262 values and the dial | 0 | 0 |

The runs include release-3's playback part and regression-shipped's RAW Data Edit walk. The lab has no sensor, lens or
picture engine, so their pictures are empty.

## Limits

- The settings inside the Mysets are read by memory reads, which only USB mode MTP has. A snapshot in USB mode Storage says
  that they are missing, and a restore from it does not make a Myset up.
- A Myset that was not saved in the snapshot gets its flag back, not its unused values.
- The clock's time is not put back. When it is lost, the restore says so.
- Pictures, card files, the lens and the counters are not settings.

## Open

- I: a memory read takes the uncached copy, so a Myset value that was just written can read old for a moment. The last
  reading comes after `prm psave 8`, which reads the whole store through the cache.
- U: whether a camera takes `mcon Set_CameraBankInfo` and `prm setval` as the lab does. The probe: change ISO and restore; then
  change the shooting mode and restore.
