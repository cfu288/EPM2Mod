# Develop several RAWs on the camera over the cable in one session (2026-12-17)

Labels: V (verified here), I (inferred), U (unknown).

Camera task 042 (the twelve RawTherapee film simulations, PR #149) requires developing ten RAWs with a chosen look pack.
Currently, the only cable-based development command, `lut camera-check`, processes one test RAW per run and restarts the
camera twice each time. Developing ten RAWs that way would take about 22 restarts, and a restart on the owner's Mac
previously required replugging the cable by hand (camera task 041).

## 1. User stories

1. As a developer, I can pass a look pack and several RAWs to the camera and automatically receive the 13 JPEGs for each RAW without manual intervention.
2. The camera restarts as few times as possible: twice in total, regardless of how many RAWs are processed.
3. The camera and its card are restored to their original state afterward: USB Mode, Keep Warm Color, all other development settings, the look pack, and the pictures on the card.
4. Development uses the same settings as the site photos: Natural, WB Auto with Keep Warm Color Off, and image quality LF.

## 2. What changed

- Added `epm2mod camera develop --pack FILE --out DIR RAW...` (`cli.py`, `lutcheck.run`, and `lutcheck.develop_raws`).
- `lutcheck.run` copies all RAWs in a single Storage session as LUTC9999.ORF, LUTC9998.ORF, and so on. One MTP session then loads the look pack once and develops them newest first. Finally, a single Storage session restores the card and writes USB Mode back.
- `camrecipes.to_raw_data_edit(cam, back)` presses LEFT `back` times in Sel. Image. For RAW n (starting from 0), `back` equals n plus the number of JPEGs read so far.
- `lutcheck.DEVELOP` sets Keep Warm Color to Off (setting 429 = 0) and restores the owner's original value afterward. Image quality LF (10 = 2) was already included. `data/cam/allow.json` allows setting 429 with values 0 and 1.
- USB Mode: `camrecipes.usb_switch` writes 82 and saves it with `prm psave 8` before each `file reboot`. At the end, the Storage shell restores the value it read at the start, including 255 (Auto).

## 3. Lab results (V)

Tested with `scripts/lab.py` on build webcam-7-pin-hole-wb Disable IBIS (the build on the camera) in P state:

- Keep Warm Color is user setting 429. Changing its picker in Custom Menu G from On to Off changed setting 429 from 1 to 0 without affecting any of the other 800 user values. Setting 429 = 0 over the cable in both stores read back as 0, and the menu row displayed Off.
- Sel. Image opens on the last picture on the card. Pressing LEFT moves to the previous picture, and pressing LEFT on the first picture wraps around to the last. After developing LUTC9999 wrote its JPEG to 101OLYMP, Sel. Image opened on that JPEG, and two LEFT presses reached LUTC9998. The JPEGs from the next development carry LUTC9998's date (2026:01:01 10:00:00), while those from the first carry LUTC9999's date (2026:02:02 20:00:00). Because the emulator fails some RAW saves, each development there writes 1 to 3 JPEGs.
- `lab.py` exits with status 0 when both checks pass. It passed on this branch.

## 4. Test plans

Fake camera (CI, `cli/tests/component/test_lutcheck.py`):

| Story | Test | Pass |
|---|---|---|
| 1, 2 | `test_several_raws_develop_in_one_session_with_two_restarts_newest_first` | 3 RAWs produce 39 JPEGs, developed in the order LUTC9999, 9998, 9997; 2 restarts; 14 then 28 LEFT presses |
| 3 | The same test, plus the existing single-RAW tests | Card files and every setting match their initial state; USB Mode is restored |
| 4 | `test_the_develop_has_keep_warm_color_off_and_the_owners_value_comes_back` | Setting 429 is 0 during key presses and restored to the owner's value of 1 afterward |
| 3 | `test_a_card_folder_with_a_picture_numbered_like_ours_is_refused_before_anything_changes` | Refused with no restart and the card left unchanged |
| 1 | `test_camera_develop_writes_each_raws_13_jpegs_to_a_folder_of_its_name_on_each_platform` | Linux and macOS wiring works; 13 JPEGs written per folder |

Emulator lab: `scripts/lab.py` (section 3).

Camera (camera task 042, not run here): one `camera develop` run of the ten RAWs on the owner's Mac. Pass criteria:

1. Two restarts appear in the log ("usb-switch: restarting" twice), with no manual replug.
2. The log reports "develop N of 10: 13 new JPEGs on the card" for N = 1 to 10.
3. Each output folder contains 13 JPEGs whose DateTimeOriginal matches its RAW, and JPEG k+1's ImageDescription names ART k.
4. Each JPEG has EXIF WhiteBalance2 set to "Auto (Keep Warm Color Off)" and CompressionFactor set to 4 (LF).
5. Afterward, the files on the card are unchanged, and settings 82, 429, and 10 read the same as before the run.

## 5. Unknowns

- U: Whether Sel. Image opens on the last picture after a development during a cable session on the camera. The lab indicates it does; check 3 will confirm this, since selecting the wrong image will produce the wrong date.
- U: How long ten developments take on the camera. A single development took about 34 s of saves (lut-check run 11), so ten should take about 10 minutes within the restart-free MTP session.
