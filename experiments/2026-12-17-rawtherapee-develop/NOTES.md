# Develop ten RAWs in the RawTherapee film simulations with a camera script (2026-12-17)

Labels: V (verified here), I (inferred), U (unknown).

Camera task 042 requires developing ten RAWs using the look pack of the twelve RawTherapee film simulations (PR #149): the test RAW for their camera check, and the nine site RAWs for the Films page photos. Owner decision (2026-12-17): do not build a new develop tool; instead, use a camera script run by the e2e suite's cable runner, just as regression-shipped's ABK steps do.

## 1. User stories

1. As a developer, I can run a single e2e session and get all 13 JPEGs for each RAW without touching the camera.
2. The camera and its card are left in their original state: settings, look pack, pictures, and USB Mode.
3. Development uses the same settings as the earlier site photos: Natural, WB Auto with Keep Warm Color Off, and image quality LF.

## 2. The scripts

`tools/release-test/rawtherapee-films-1.src` loads the look pack and develops RAWs 1 to 5. `rawtherapee-films-2.src` develops RAWs 6 to 10. A single script would not finish within the emulator check's 600 s limit.

- The RAWs sit on the card as LUTC9999.ORF down to LUTC9990.ORF, the last pictures in the last picture folder.
- Each part sets Natural (111 = 2, 363 = 0), WB Auto (9 = 0), Keep Warm Color Off (429 = 0), image quality LF (10 = 2), ART BKT Off with its 12 rows On, and the RAW Data Edit cursor on its first row (527 = 0). The cable runner restores every setting that a script writes (`envs.CameraEnv.run_script`).
- Each DEV step runs: MENU, SETUP, Playback Menu, Edit, Sel. Image, then LEFT 14 × K for develop K (starting from 0), then RAW Data Edit, ART BKT, Yes, a 42 s wait, No, and a half press to return to live view.
- `data/cam/allow.json` allows setting 429 with values 0 and 1.

## 3. Lab results (V)

Build webcam-7-pin-hole-wb Disable IBIS (the build on the camera), in the lab's P state:

- `epm2mod script check` passes both parts from the lab, history, and mode M starting states (688 B and 1,031 B compiled). Because the emulator has no RAW on its card in that check, it verifies the screens and settings rather than a develop.
- Keep Warm Color is user setting 429. Changing its picker in Custom Menu G from On to Off changed 429 from 1 to 0 and left the rest of the 800 user values unchanged. Setting 429 = 0 by cable in both stores read back as 0, and the menu row showed Off.
- `scripts/lab.py` replays the key presses of step DEV 1 on a card containing two RAWs with different dates. Sel. Image opens on the card's last picture, even after a previous develop wrote its JPEGs to 101OLYMP. LEFT steps back to the preceding picture. After stepping LEFT past the first develop's JPEGs and RAW, the second develop wrote JPEGs carrying the first RAW's date. Because the emulator fails some RAW saves, a develop there writes 1 to 3 JPEGs instead of 13, so the lab steps back by the count it observed.

## 4. Test plans

Emulator: `epm2mod script check` on both parts, and `scripts/lab.py` (section 3).

Camera (task 042): `pytest tests/e2e --env camera -k rawtherapee`. Pass criteria:

1. PRE, LOOK, and DEV pass in both parts, with no NO RECORD.
2. 130 JPEGs are returned, 13 per RAW. Each JPEG's DateTimeOriginal matches its RAW's, and in each group of 13, JPEG k+1's ImageDescription names ART k.
3. Every JPEG has WhiteBalance2 "Auto (Keep Warm Color Off)" and CompressionFactor 4 (LF).
4. The suite's restore list is empty, meaning every setting reads back as before.

## 5. Unknowns

- U: Whether 0.4 s between LEFT presses is enough time on the camera for Sel. Image to register every press. Check 2 settles this, because picking the wrong image produces the wrong date.
- U: Whether 42 s is long enough to cover all 13 saves for every RAW. One develop took 34 s (lut-check run 11). The DEV expectations count 13 frames, so a wait that is too short will fail there.
