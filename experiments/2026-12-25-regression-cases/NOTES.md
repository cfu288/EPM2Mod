# From release scripts to regression cases (2026-12-25)

Until today a release needed one sealed record of seven camera scripts and the webcam tests, all passing in one sitting of
45 minutes. One failure lost everything. The scripts are now cases of one feature each, with their own records
([testing](../../docs/dev/testing.md#regression-cases)). This note keeps where each old criterion went, and why the
camera runs since 2026-12-22 failed.

## 1. The 89 old criteria

E is the emulator, C the camera. A case name is a function in `cli/tests/regression`.

| Old criterion | Now |
|---|---|
| PRE (7 scripts), LABEL | What every C case checks before it starts |
| SHUT, SETS, CARD, LOG, WEAR (7 scripts each), FLOW, release-3 END | What every C case measures at its end. The wear is the shutter count and the declared seconds |
| release-1 C1 to C7, C11 | Mysets E `save`, `load_on_the_mode_screen`, `touch` |
| release-1 C8 | Mysets E `leave_on_the_mode_screen` |
| release-1 PNL, LIST; stress-1 PARTIAL | Mysets E `only_saved_mysets_are_offered`, and `test_myset_lab.py` for the picture of each row |
| release-1 BTN | Mysets E `fn_leaves_a_myset_from_the_mode_screen` |
| release-1 LINES, GATE; regression-shipped PK | Focus peaking E `lines_in_mf`, `lines_after_a_menu`, C `lines_on_live_view`, `the_log_is_not_flooded` |
| release-1 B50; release-2 LOOK | Film simulations C `bracket_names`, `pin_hole_white_balance` |
| release-1 HLP, STK | The menu comparison (`tools/menu-check.sh`), which compares every menu screen with the last release |
| release-2 ROWS | Mysets E `added_rows_are_saved` |
| release-2 FN | Mysets E `fn`, C `photo_in_a_myset` |
| release-2 DROP | Mysets E `change_inside_a_myset_is_dropped` |
| release-2 REC | Mysets E `movie_button` |
| release-2 FNF | Mysets E `another_fn_function_leaves_the_myset` |
| release-2 MOV; stress-1 UNSAVED, CONFLICT | Mysets E `fn_does_nothing_in_movie_mode`, `fn_ignores_an_unsaved_myset`, `fn_does_not_replace_the_other_myset` |
| release-2 PMF; stress-2 PMFMODES | Snap focus E `the_lens_is_sent_to_my_distance`, `fn_switches_to_mf`, `fn_again_brings_my_autofocus_back`, `nothing_in_movie_mode`, C `lens_goes_to_the_distance` |
| release-3 RAW | RAW Data Edit C `custom1_name` |
| regression-shipped ABK | RAW Data Edit E `a_jpeg_for_each_film`, `no_film_on`, C `bracket_names` |
| regression-shipped LOOK | Film simulations E `load_looks` |
| stress-2 MISSING | Film simulations E `no_look_pack`, `damaged_look_pack` |
| regression-shipped IV | Interval shooting E `on_waits_for_the_shutter_button`, `off_brings_my_settings_back`, C `takes_my_number_of_frames`, `keeps_my_interval` |
| regression-shipped LG | Level gauge E `info_reaches_the_gauge`, C `follows_the_tilt_sensor` |
| regression-shipped LBX | Light Box E `info_reaches_the_light_box`, C `two_photos` |
| regression-shipped SPT | Spot metering E `spot`, `spot_hilight`, `spot_shadow`, `center_when_off`, C `exposure_follows_the_af_target` |
| LSS (regression-shipped and regression-lss) | Lowest shutter speed E `limit_in_p`, `limit_in_a`, `no_limit_with_a_fixed_iso`, C `iso_rises_at_the_limit` |
| regression-shipped IBS | Disable IBIS E `image_stabilizer_is_gray` |
| GRB (3 scripts) | Dropped: it tested the script's own screen copies, which are no feature of the camera |

The webcam, tethering and screen tests became C cases too, one for each criterion. Three moved to a made-up camera, because
only our code decides them: the settings after a killed command, after a killed app, and after a killed tethering run. A C
case restarts the camera in the middle of the stream (`back_after_the_camera_left`). The soak and the update over USB are no
cases (`cli/tests/on_request`).

One check was lost on purpose: `myset_press` says `no_change` after a Myset is left (a known fault of the record, not of the
camera's settings, in `TODO.md`). No case reads that record.

## 2. Why the runs failed

056 is webcam-14, 061b to 065 are webcam-15, 070 and 072 are webcam-17. "Test" is a fault of the test code.

| Run | Failed | Cause | Now |
|---|---|---|---|
| 056 attempt 3 | regression-shipped IV | Precondition: the clock was not set, so the menu row was gray, and fixed key presses landed on another row | The clock is checked. Rows are found by their text |
| 056 attempt 4 | taps, and 73 tests after it | Nobody pulled the cable within 30 minutes, and the lost link failed every later test | No case needs a person. A lost link is opened again for the next case |
| 056 attempts 5, 6 | stress-2 | Test, then firmware: the look pack was looked for in the wrong list; then webcam-14 refused to remove it. webcam-15 fixed that | The camera case writes a file of its own and removes it |
| 061b | release-3 RAW, END and SETS; regression-lss SETS; stress-1 CONFLICT, PARTIAL and SETS | Test: a fixed wait after a shot was shorter than a long exposure, so later keys landed elsewhere | Each step waits for the camera's state |
| 061b | release-2 FN | Firmware: the leave of a Myset was right, but its log record was written too early (`TODO.md`) | No case reads that record |
| 061b | crash restore of the app, USB update | Precondition: the app's page was not built. The update was declined | As for 062 |
| 062 | crash restore of the app, USB update | Test: the menu bar app held the webcam's port. The update was declined | The webcam cases use a free port. The update runs only for an install |
| 064 | The record, with every check passed | Test: 10.8 h at a question counted as live view | No case asks anything. Each case has its own record |
| 065 | Stopped by hand at 92 passed | None | A stop keeps the cases that ran |
| 070 | The screen test | Test: it counted log records that were lost before it began | Records are counted from the case's start |
| 072 | B50, both LOOK and RAW, ABK | Test: it expected the names of one look pack, and the card held another | The names come from the camera's own ART menu |
| 072 | release-3 SETS | Test: setting 78 was not declared | It is declared as one that the camera derives |
| 072 | LSS, twice | Precondition: the room was so bright that ISO 200 was enough | The case sets the limit from the light it finds |
| 072 | PHOTO, and FLOW with it | The camera took no photo. Inferred: S-AF found no focus | The cases use MF |
| 072 | stress-2 CARD | Test: a file was read back right after the camera had written it, and that read was wrong. The file on the card was right | The case reads until the card has it, for 8 s at most |
| 072 | The 6 webcam tests | Inferred: the battery. Its raw reading had fallen from 137 to 112, and its level still said 50 % | Each case needs a raw reading of 118 |

No failure in this list is a proven fault of webcam-17. The log record of 061b is in it too, as in v2026.12.11.

## 3. The first runs on a camera

Both ran on the second camera with webcam-17 on 2026-12-25, and both ended with all 736 settings and the card as before.

The first ran three screen cases. Their behavior passed. The case did not expect settings 16 and 540 to change: they are the
flash mode in use, which follows the shooting mode.

The second ran 12 cases and stopped at the raw battery reading 117, about 10 minutes after 125. Six passed. Five failures
were faults of the cases, and their files give each cause. The normal movie did not start, for a cause that is not known yet.

The seal of the Motion JPEG attempt did not match its file, because it was made over numbers that JSON writes as text. With
the numbers put back, the original seal matched. The attempt was then sealed again over the text.
