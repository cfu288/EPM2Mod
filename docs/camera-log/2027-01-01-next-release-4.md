# Camera log: next-release-4 (2027-01-01)

The candidate for the next release: every feature since v2026.12.29, with the Mist of `raw-edit-colors-12`, the messages "Baking" and "Out for delivery", and their loaf and bicycle. The notes on Mist are in [experiments/2026-12-31-raw-edit-aspect-date](../../experiments/2026-12-31-raw-edit-aspect-date/NOTES.md).

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2027-01-01 | `data/builds/next-release-4.json`, label 2027.04.21 | Standard `1fc52fa21301b8ead269f14b4dbc7a14b72659c0e057ba629b5c09eff8e129fd`; Disable IBIS `6efdfb0de808092221d68f1ea7c38c8db9f274e37ad054279a393fa328310a7f` | **Passed. Pinned.** Every camera case passed at its last run on the Disable IBIS image, and eight cases passed on the standard image (both below). Disable IBIS image installed over USB on the test camera at 05:54 UTC. Settings and film simulations unchanged. The messages Baking and Out for delivery with their symbols, and Busy with the setting Off: passed, and seen in a screen recording. Mist Off, Low and High on three RAW files: 3 passed, with a mean color within 0.5 of 255 of the computed Mist. Small lights get darker than computed, because the enlargement in the camera blurs the glow (see the notes). The first run of the chart case `mist` failed, and its places and limits are corrected. It then passed at 07:32 UTC. 65 JPEGs of a synthetic chart, each RAW edit at its lowest and highest value: 162 of 165 checks passed, and the other three come from gray squares that are slightly blue in the chart ([notes](../../experiments/2026-12-30-raw-edit-colors/NOTES.md)). Standard image installed at 16:06 UTC (below). |

## Release tests, 2027-01-01

The camera ran every case on the Disable IBIS image, and eight of them also on the standard image (below). In the emulator both images passed `epm2mod build check`, and the standard image passed the menu comparison.

- The camera cases of the release ran from 08:27 to 12:11 UTC. Every case passed at its last run.
- The emulator set passed on the Disable IBIS image: 4889 tests in 8 minutes 15 seconds.
- Seven cases failed before they passed. The firmware caused none of these failures. Each cause and its fix are in the case's file in [docs/camera-runs/cases](../camera-runs/cases/).
- One case of Sharpness, `film_simulation`, failed on 2026-12-30 at 18:08 UTC on `raw-edit-sharpness-1`, because the camera did not answer over USB. Both JPEGs were developed by then. The likely cause is the relay cable with soldered data wires (inferred): the Pi logged a USB transfer error 8 s before the failure, and that cable then gave 48 errors in a read test. A direct cable gave none in 10 minutes, and the case has passed in all 5 runs since ([rig notes](../../experiments/2026-12-29-test-rig/NOTES.md)).

While live view is on Image Only (setting 28 = 0), the icons and the Myset badge go 3 s after each mode change. The stock firmware was not checked for this (inferred to be the same).

When `camera restore` or the test suite writes the settings while Preset MF is on in MF, the stored mark (setting 542) goes to 0 and the state in memory stays on. The next press of Fn then switches Preset MF off.

## The standard image, 2027-01-01

The standard image was installed over USB on the test camera at 16:06 UTC. The byte at 0x7E506FE3, which the Disable IBIS image changes, showed that the standard image ran. Eight cases passed at their first run, from 16:12 to 16:28 UTC: the messages in RAW Data Edit, three of the level gauge, three of spot metering, and Link Lens. The Disable IBIS image was then installed again at 16:29 UTC. After both installations the settings and the film simulations were as before.

At the first installation, the check of the screen photo did not find the OK, because daylight behind the camera was in the picture. The OK was confirmed by eye in the photo.

The Sharpness failure of 2026-12-30 is accepted by the owner. The build is pinned.
