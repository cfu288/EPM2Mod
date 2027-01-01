# Test report: EPM2Mod 2027.04.21 (next-release-4)

- Standard: 0 passed in the emulator, 0 on a camera (sha256 `1fc52fa21301b8ead269f14b4dbc7a14b72659c0e057ba629b5c09eff8e129fd`)
- Disable IBIS: 279 passed in the emulator, 135 on a camera (sha256 `6efdfb0de808092221d68f1ea7c38c8db9f274e37ad054279a393fa328310a7f`)

| Feature | Emulator | Camera | Hottest sensor reading | Memory blocks changed |
|---|---|---|---|---|
| Messages in RAW Data Edit | 14 of 14 | 1 of 1 | 428 | 220 |
| Camera API | 6 of 6 | 7 of 7 | 346 | 256 |
| Card over USB | 5 of 5 | 2 of 2 | 328 | 1 |
| Debug Log | 3 of 3 | – | – | – |
| Disable IBIS | 1 of 1 | 1 of 1 | 358 | 1 |
| Film simulations | 4 of 4 | 2 of 2 | 330 | 4 |
| Focus peaking | 4 of 4 | 6 of 6 | 335 | 2 |
| Interval shooting | 9 of 9 | 6 of 6 | 333 | 6 |
| Mysets by Lens | 49 of 49 | 6 of 6 | 320 | 11 |
| Level gauge | 2 of 2 | 3 of 3 | 340 | 4 |
| Light Box | 2 of 2 | 1 of 1 | 361 | 50 |
| Lowest shutter speed | 5 of 5 | 2 of 2 | 356 | 3 |
| Mysets | 42 of 42 | 33 of 33 | 313 | 6 |
| Playback over USB | 22 of 22 | 15 of 15 | 310 | 183 |
| ART BKT in RAW Data Edit | 2 of 2 | 2 of 2 | 305 | 97 |
| Color, grain and mist in RAW Data Edit | 31 of 31 | 11 of 11 | 392 | 336 |
| Saturation in RAW Data Edit | 15 of 15 | 2 of 2 | 310 | 1 |
| Sharpness in RAW Data Edit | 6 of 6 | 1 of 2 | 330 | 2 |
| Run Custom Script | 9 of 9 | – | – | – |
| Screen over USB | 18 of 18 | 10 of 10 | 334 | 3 |
| Snap focus | 18 of 18 | 11 of 11 | 313 | 9 |
| Spot metering | 7 of 7 | 3 of 3 | 317 | 2 |
| Tethering | 2 of 2 | 1 of 1 | – | – |
| USB update | 2 of 2 | – | – | – |
| Webcam | 1 of 1 | 8 of 8 | 310 | 264 |
| Camera restore | – | 1 of 1 | 307 | 1 |

A lower reading is hotter: the camera warns at 197 and switches off at 176. The memory column has the largest change from the start of one test to its end.

## Failed

- `Sharpness in RAW Data Edit.film_simulation` (camera): it failed on 2026-12-30 18:08 (raw-edit-sharpness-1) and passed later, with no cause and fix

## Failed before they passed

- `camera API.looks_load_and_go_back` (camera): failed 2 of 3 runs
  - 2027-01-01, fixed in d995fc795: `CalledProcessError: Command '['~/epm2-venv/bin/python', '-m', 'epm2mod', 'films', 'set', '-o', '/tmp/tmp5q8gh1ou/EPM2...`
  - 2027-01-01, fixed in d995fc795: `CalledProcessError: Command '['~/epm2-venv/bin/python', '-m', 'epm2mod', 'films', 'set', '-o', '/tmp/tmpl8mc20ws/EPM2...`
- `Mysets by Lens.link_lens` (camera): failed 1 of 3 runs
  - 2027-01-01, fixed in d995fc795: `AssertionError: Myset1 is on, and the badge is 0 assert 0 == (1 + 1)`
- `Color, grain and mist in RAW Data Edit.mist` (camera): failed 1 of 2 runs
  - 2027-01-01, fixed in 6383791ad: `wrong: the glow, Cr of the green lamp: -9 to -2, the glow, Cb of the green lamp: -6 to -1, the glow, the gray surface...`
- `Color, grain and mist in RAW Data Edit.jpeg_edit_and_an_upright_photo` (camera): failed 1 of 2 runs
  - 2027-01-01, fixed in e4a05e11a: `UnavailableError: P1010001.JPG: it is still on the card (answer 0x2019)`
- `snap focus.from_mf_it_goes_to_autofocus` (camera): failed 1 of 2 runs
  - 2027-01-01, fixed in c2319a12f: `AssertionError: Preset MF is not on assert False`
- `snap focus.it_comes_back_after_a_myset` (camera): failed 1 of 2 runs
  - 2027-01-01, fixed in c2319a12f: `AssertionError: Preset MF is not on: {'state': 0, 'the lens is at (mm)': 2000, 'focus mode in use': 0}, not {'state':...`
- `spot metering.exposure_follows_the_af_target` (camera): failed 1 of 3 runs
  - 2027-01-01, fixed in d995fc795: `wrong: the exposure follows the target`

## Run by hand only

- `Mysets by Lens.two_lenses` (camera): needs a person
- `USB update.install` (camera): needs a person
- `webcam.full_hd` (camera): needs a long run or a fast computer
- `webcam.an_app_gets_the_picture` (camera): needs a long run or a fast computer
- `webcam.no_gap` (camera): needs a long run or a fast computer
- `webcam.no_delay` (camera): needs a long run or a fast computer
- `webcam.every_frame_whole` (camera): needs a long run or a fast computer
- `webcam.soak` (camera): needs a long run or a fast computer

**414 passed, 1 failed**
