# The camera probe for color, grain, and halation edits in RAW Data Edit (2026-12-30)

Build `raw-edit-probe-1`, label 2027.03.23, on webcam-19. It ran on the camera on 2026-12-30:
[PROBE-2.md](PROBE-2.md) has the results and the next build. This text is from before that run. The build has no menu rows: setting 293 chooses one of 20
built-in edits for Custom1 and Custom2. It replaces the design of [NOTES.md](NOTES.md) sections 3, 8, and 10 that needs code in
segment 1.

Labels: **V** verified, **I** inferred, **U** unknown. "Emulator" means the firmware runs, but the image hardware does not, so no
picture was seen.

## 1. No code in segment 1

| Question | Answer | Label |
|---|---|---|
| Where does a RAW development start? | `play_rec_raw_edit` (0x7E948E4F, segment 2). Its call at 0x7E948EE8 sends the job and waits until it ends, for the preview and for the JPEG. ART BKT, live view, and photos do not pass here | V emulator |
| What does the edit change? | Only data in RAM, and only during that call: the word that names the color table, 6 words in the pass tables of two art effects (Star Light and Soft Focus), and 6 bytes of the photo's own effect switches | V emulator |
| Does the next job get Olympus's values? | Yes. The words go back after the call, and the key byte that forces a new color stage is set both times | V emulator |
| Do Natural and film simulations both work? | Yes. Each has its own table word, 0x7E78B884 and 0x7EE40728 | V emulator |
| Does the second processor see the new words? | The code writes them past the cache. Load Looks does the same, and works on the camera | I |

| Place | Bytes | What |
|---|---|---|
| 0x7E948EE8, segment 2 | 7 | the call that sends the development goes to the probe |
| 0x7EACF7EF, segment 3 | 7 | the check for a changed preview also sees setting 293 |
| 0x7E9BA8A4, segment 2 | 1,824 | code and constants, in the place of the PENPAL commands p13 to p31 |
| RAM from 0x7E4F7800 | 3,060 | the edited color table. The camera's own use of this area is not known (I: free) |

`hookcheck` finds 0 new jumps from early to late code, so no hook needed a review.

**The bytes of p13 to p31.** The generator checks four facts on the finished base: the bytes are Olympus's, only the command
table refers to them, each command's word goes to a stock `clr d0; retf`, and no other spec of the build changes them afterward.
Earlier specs of webcam-19 used this area, and `console-restore` gave it back. The build tool still refused it, so
`cli/src/epm2mod/spec.py` now frees an area when a spec puts all of it back to stock.

**Left out of the build:** nothing. **Not served:** Adobe RGB (it has a third table word), Dramatic Tone (its color stage is off),
and ART BKT. An art effect that the slot itself has is switched off during an edited development.

**Room for the feature.** 1,083 bytes stay free in p13 to p31. The feature does not need the list of edits (240 bytes) and needs
about 1,000 more for rows, texts, and storage (NOTES.md section 8). So it fits with about 280 bytes to spare (I).

## 2. The edits

| Setting 293 | Hue, saturation, luminance | Grain of 256 | Halation of 256 |
|---|---|---|---|
| 1 | 0, 0, 0 with two empty records | | |
| 2, 3, 4, 5 | all colors: hue +5; saturation +5; saturation -5; luminance +5 | | |
| 6, 7, 8 | hue, saturation, luminance: +5 and -5 in turns | | |
| 9 | blue: luminance -5 | | |
| 10 | +5, -4, +3 and -5, +4, -3 in turns | | |
| 11, 12, 13, 14 | | 0, 64, 128, 256 | |
| 15, 16 | | | 0, 128: blurred picture as it is |
| 17, 18 | | | 128, 256: only brightness over 200, red |
| 19 | as 10 | 64 | 128, red |
| 20 | none; a film simulation gets Natural's own color table | | |

0, 60 (the default), and all other values change nothing.

- **Grain** runs Olympus's Grainy Film passes, but adds the noise to the color picture and leaves out the pass that makes it gray.
- **Halation** runs Olympus's Soft Focus passes with weights that add (256 and the value). The step for the bright areas and the
  red fits in the build, and works on the small picture before the blur.

The Debug Log has `raw_probe_start`, `raw_probe_table` (records in use, sum of the table), `raw_probe_add` (weight), `raw_probe_glow`
(pairs of pixels over the threshold, the middle pair), and `raw_probe_end`.

## 3. Checked in the emulator

| Check | Result |
|---|---|
| `scripts/probecheck.py`: each edit in Natural and in a film simulation, preview and JPEG | The table equals the Python encoder's, the passes and weights are the planned ones, Olympus's words are back, and every picture buffer is given back |
| The same with a write-back data cache in the emulator: edits 1, 12, 16, 19, and 20 in the film simulation | pass. One of 13 runs stopped after edit 0 and gave no answer for 13 minutes. The same command passed in 3 of 3 repeats, so the cause is U |
| The red step on a random picture | equal to the formula, 9,600 of 9,600 pairs |
| The console commands of the changed area, against stock | Only the commands p13 to p31 of the probe and those that webcam-19 already replaced answer differently |
| [Current] with edit 2 chosen, and Custom1 at 60 | Olympus's table |
| The entry with Natural's values and edit 20, against Natural | The image engine gets the same settings: all stages, curves, and the color table. One slope after the last chroma point (255) differs, because the look pack has no place for it; no color reaches it (I) |
| `scripts/rehearse.py`: the 48 developments of the synthetic RAW | 48 JPEGs, all logs right |

The rehearsal found a fault that the single developments did not show: the halation kept one picture buffer, and the next
preview did not come. It is fixed, and `probecheck.py` now counts the buffers.

Both images pass `hookcheck`, `boot-test`, `update-path-test`, and the free-space check:

| Image | sha256 |
|---|---|
| Disable IBIS | `6a2dfe485e0f74e864d3725d603cca2e7cfa79351d3bc8d1294574b5c7ed3039` |
| standard | `07f84b765cda7ae98242b167cf6a457ab27516363d25f24bac6612fa2c3a9066` |

## 4. The camera run

Before the run: write the sha256 in the camera log, and check that Debug Log is On. The camera is in live view, in USB mode MTP.

```
uv run epm2mod build make raw-edit-probe-1 --disable-ibis
uv run --with numba python experiments/2026-12-30-raw-edit-hsl/scripts/make_raw.py /path/to/LUTC9999.ORF
uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py run /path/to/LUTC9999.ORF /path/to/new-folder
```

The RAW is made by a program: hue wheels, sky, sunset, skin, and leaf gradients, 16 gray steps, flat areas, and lamps and bright
squares on dark. The script loads its own look pack over USB: Portra 400 in ART1, and in ART3 an entry with Natural's own values. It
develops this RAW 48 times and `emulator/testraw/PB130001.ORF` 3 times with key presses over USB. Then it puts the look pack and the
settings back, removes the RAWs and the JPEGs, and prints the checks. An empty picture folder can stay on the card. The old look pack is
also saved as `owner-EPM2LOOK.BIN` in the new folder, for a run that breaks off.

**Wear and time:** no shutter press, one flash, 5 to 20 restarts, 25 to 35 minutes (I: the rehearsal used 16 minutes of camera
time without the restarts and the transfers). In the emulator webcam-19 also leaves RAW Data Edit after the third JPEG. Whether the camera does is
U. The script then takes the JPEGs off the card, restarts, and goes on.

For Natural and ART1 the order is: [Current], Custom1 with 0, 1, 2 to 19, Custom1 with 0 again, and [Current] with 19 chosen.
ART3 gets 0 and 20 with both RAWs, and Natural gets 0 with the second RAW.
`camera_run.py judge FOLDER` repeats the verdict without the camera. The limits were set before any camera run.

| Development | Passes when | Another result means |
|---|---|---|
| 1 | no pixel differs from 0 | the two empty records are not neutral, or the forced build changes something: the color edit stops here |
| 0 again | no pixel differs from the first 0 | something of an edit stays. If 1 also differs, the camera does not develop the same way twice: compare with means instead |
| [Current] at the end | no pixel differs from the first one | the edit reaches a job that it must not: the feature stops |
| 2 to 10, size | 0.8 to 1.2 of the model's change | near 0: the hardware did not take the table (see `raw_probe_table`). Another factor: the ranges of NOTES.md section 5 change |
| 2 to 10, rest | at most 2 codes from the model, 3 in Natural | the model of the stage is wrong for two records on the full circle. In Natural only: the records do not simply add to Olympus's seven |
| 2 to 10, steps | at most 3.5 codes between neighbors in the gradients | window positions are whole numbers in the hardware: take the fallback of NOTES.md section 4 |
| 2 to 10, grays | Cb and Cr move by at most 1 code | the edit colors grays: raise the start of the chroma curves |
| 11 | flat areas move by at most 1 code, the wheel keeps its color | gray: another step makes the picture black and white. A cast: the adder does not take 128 as no color. Grain in color stops here |
| 12, 13, 14 | noise of 2.5 to 7.5 codes for each 64 of weight | none: the weight has no effect. Not in proportion: the adder has another scale |
| 11 to 14, white | the darkest thousandth of the white area is 200 or more | the sum starts again from black over 255: the noise needs a limit |
| 15 | the area beside the bright square moves by at most 1 code | as 11 |
| 16 | 3 or more codes of light there, Cb and Cr within 2 | no light: the blur is too narrow. A cast: as 11 |
| 17, 18 | light with 1.5 or more codes of red, 18 is 1.4 to 2.4 times 17, a dark area far away moves by at most 1 code | no red: the picture is not packed as expected (see the middle pair in the log, a red patch). Blocks or stripes: the cache was not written back |
| 16 to 18, spots | at most 0.1 percent of the picture is 12 codes darker | the sum starts again from black |
| 19 | noise as 12, light as 17 | the two effects do not work in one development |
| 20 on the entry with Natural's values, both RAWs | at most 0.5 codes (rms) from Natural, and yellow-greens within 0.5 degrees of its hue. 0 on the same entry shows the present gap and has no limit | equal: the switched-off table is the whole gap of a LUT that changes nothing, and film simulations can get it back. Only the hue passes: another stage differs, not the table. No better than 0: the table is not the cause |
| every log | as many ends as starts, the planned passes, Natural's sums as in the emulator, Olympus's words back | the development did not come back, or the words stayed: restart the camera and stop |

Look at the JPEGs too: the numbers do not show a pattern in the grain or a hard edge of the halation.

If the camera freezes, remove the battery. Nothing of the edit is stored but setting 293, and the changed words are only in RAM.

## 5. Not checked

- The picture itself, the time of a development with an edit, and the caches of both processors at work.
- Whether the camera uses the RAM from 0x7E4F7800 in a way that the emulator does not show.
- A new photo or live view after an edit. The run compares [Current] and reads the words in RAM instead.
- With Debug Log switched on in the menu before, webcam-19 and this build make no JPEG on the script's way in the emulator. The
  camera's Sharpness test made JPEGs with the log on. The cause is U.
