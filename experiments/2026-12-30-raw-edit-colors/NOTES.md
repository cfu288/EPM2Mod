# Color, grain and halation edits in RAW Data Edit (2026-12-30)

The two probes of `experiments/2026-12-30-raw-edit-hsl` showed that the camera can do these edits. This is the feature with its menu
rows. It stands on `next-release-2` with the Sharpness and Saturation rows of the branch `raw-edit-saturation`.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the v1.6 bytes, "V emulator" is seen in a run.

## 1. User stories

1. The sky in my JPEG is too light. In Custom1 I choose Blue, set Luminance to -4, look at the preview and save the JPEG.
2. The skin is too red. I choose Orange and move its Hue a little towards yellow.
3. I add grain to a clean photo, from faint to strong, and the photo does not get brighter or paler.
4. I add halation: a red glow around the lamps and the bright windows, while the lamps themselves stay white.
5. I do this on top of the film simulation or Picture Mode that the slot has.
6. I step through the eight colors and see at once which ones I changed.
7. I put all edits of a slot back at once, compare, and get them back with one more key press.
8. Custom1 and Custom2 have their own edits, and both are there tomorrow.
9. When I change nothing, my JPEG is the one that I got before.
10. My live view, my new photos and [Current] do not change.
11. When my Picture Mode cannot take the color edits, the camera tells me on that row.

## 2. The rows

After the aspect ratio and before Noise Filter:

| Row | Values | The line above the bar |
|---|---|---|
| Sharpness | -2 to +2 | Sharpness +1 |
| Saturation (of the whole picture) | -2 to +2 | Saturation +1 |
| Color | Red, Orange, Yellow, Green, Aqua, Blue, Purple, Magenta | Blue: H+3 S0 L-4 |
| Hue | -7 to +7 | Blue Hue +3 |
| Saturation of that color | -7 to +7 | Blue Saturation 0 |
| Luminance | -7 to +7 | Blue Luminance -4 |
| Grain | 0 to 7 | Grain +2 |
| Halation | 0 to 7 | Halation +3 |
| All Edits | On, Off | All Edits On |

- Sharpness and the overall Saturation come first because they act on the whole picture. Color stands directly above the three rows that it chooses for.
- The three rows name the color, so the two Saturation rows cannot be confused.
- **All Edits Off** sets all of these rows to 0 for this slot, Sharpness and Saturation too. **On** brings the values back. A new value while it is Off starts from 0 and switches it On.
- The Color row reads "No effect: Dramatic Tone" when the slot has that filter.

## 3. Acceptance criteria

| ID | Criterion | Judged by |
|---|---|---|
| A1 | Both strips have the rows of section 2 in that order. Olympus's rows keep their order and values | emulator: screenshots, settings |
| A2 | Each slot keeps its own 26 values, and they stay after power-off | emulator |
| A3 | A development uses the color table that the Python encoder makes from the slot's values | emulator: 3,028 bytes equal |
| A4 | The table is used in each Picture Mode, film simulation and Olympus filter except Dramatic Tone, in sRGB and Adobe RGB | emulator |
| A5 | With all rows at 0 the camera's numbers for the image hardware and the JPEG are those of the build without the feature | emulator: memory equal; camera: every pixel equal |
| A6 | After a development every changed word is Olympus's again, also after an error, a key press or power-off. [Current], the other slot and ART BKT have no edit | emulator |
| A7 | A changed value gives a new preview, an unchanged one does not | emulator |
| A8 | All Edits Off gives the JPEG of all rows at 0, and On brings the values back | emulator |
| A9 | Reset Full sets every row to 0. Reset Basic and a Myset leave them | emulator |
| A10 | The log has each stored value, the edits of each development and each refusal | emulator: decoded log |
| A11 | Blue Luminance -7 makes a blue area darker by 8 codes or more. Orange skin, green leaves and grays move by 1.5 codes or less | camera |
| A12 | Grain 5: noise of 5 to 10 codes in a flat gray, brightness within 1.5 codes, chroma 0.93 to 1.03 | camera |
| A13 | Halation 7: beside the bright square 8 codes or more of red. The middle of the square moves by 1 code or less, and so do dark areas far from it | camera |

## 4. Test plan

**Integration, emulator** (`cli/tests/features/test_raw_colors.py`): one case for each of A1 to A10. Expected tables come from
`hsl.py`, the halation picture from a Python copy of the step, the rest from fixed numbers.

**End to end, camera** (same file). Each case puts the synthetic RAW of `make_raw.py` on the card, develops it with Custom1 and
all rows at 0, then with the edit, and compares the two JPEGs. No shutter press and no person.

| Case | Developments | Pass |
|---|---|---|
| `test_camera_neutral` | Natural, all rows at 0 | the pixels have the sha256 of the same development before this feature |
| `test_camera_color` | film simulation: 0, Blue Luminance -7 | A11 |
| `test_camera_effects` | film simulation: 0, Grain 5, Halation 7 | A12, A13 |
