# The first camera run and the second probe build (2026-12-30)

`raw-edit-probe-1` ran on the camera: 51 developments, 51 JPEGs, no freeze. Section 1 gives the cause of each failure. Section 2
describes `raw-edit-probe-2`, label 2027.03.26, and section 6 has its camera results. [PROBE.md](PROBE.md) describes the first build.

Labels: **V** verified, **I** inferred, **U** unknown. A code is one step of 0 to 255 in Y, Cb, or Cr.

## 1. What the first run showed

| Failure | Cause | Evidence |
|---|---|---|
| Edits downward change nothing, and edits in turns are too small | The 12 regions of the color table are two groups: 0 to 5 and 6 to 11. Of each group the hardware takes only the first region that a color is in, and it adds the two results. The probe had the pluses and the minuses in one group, so the empty record of the pluses hid the minuses | V camera data: the table below |
| Natural: edits upward are 0.53 to 0.73 of the planned size, with hard borders | The same rule. Olympus's regions 0 to 3 were in front of the edit, so inside them the edit did nothing. The borders are the borders of those regions | V camera data: the table below |
| ART1: saturation +5 is 0.64 of the planned size, and grays move by 2 codes | The film simulation's own chroma curves come after the color table. They press strong colors together. Portra 400 also gives grays a small tint, and more saturation makes that tint stronger. Nothing is cut off | V camera data: with the curves after the edit, the model misses 0.44 codes instead of 3.28 |
| Halation: the upper half turns green, the lower half has no red | The small blurred picture has 4 bytes for each pixel (Y, Cb, Cr, 0). The step read it as 2 bytes for each pixel. So it reached only half of the picture and wrote 0 to Cr, which is green | V code: 0x7E721CD1 reserves width x height x 4. V camera data: the border is at row 1736 of 3456, and the logged pixel 0x..946E8E is Y 142, Cb 110, Cr 148, a skin color that the picture has there |

Difference between model and JPEG in codes (rms), for edits 2 to 10 of the first build (`scripts/probe1fit.py`):

| Model | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|
| ART1, all regions add (the old model) | 2.63 | 3.28 | 27.17 | 1.23 | 4.93 | 11.13 | 6.66 | 2.93 | 14.61 |
| ART1, first region of a group, before the film simulation's curves | 0.22 | 0.44 | 0.00 | 0.62 | 0.35 | 0.42 | 0.66 | 0.00 | 0.67 |
| Natural, all regions add | 5.03 | 8.43 | 36.67 | 7.75 | 5.34 | 19.32 | 8.59 | 4.35 | 14.85 |
| Natural, first region of a group | 0.82 | 1.50 | 0.01 | 1.56 | 0.45 | 0.57 | 0.71 | 0.01 | 0.93 |

The camera measurements of November agree with the rule. For four color tables on two film simulations the new model misses 0.5 to 1.1
codes, and the old one 0.5 to 1.1. Those tables could not show the difference.

**What works already (V camera):** the zero edit, the way back to Olympus's picture, grain in color, and the blurred picture as a
glow. Grain also makes the picture brighter, by 6.6 codes at weight 64, because the noise has a mean of 26 and not 0. Natural's color
table gives a film simulation exactly Natural's picture.

## 2. What the second build tests

Setting 293 chooses the edit. All of them run in Natural and in ART1 (Portra 400).

| Setting 293 | Edit | Question |
|---|---|---|
| 1, 2, 3, 4 | hue, saturation, luminance +5, -4, +3 and the opposite in turns; saturation -5; hue -5 with luminance -5; blue luminance -5. **Encoding A:** pluses in region 0, minuses in region 6, Olympus's regions off | Do edits downward work, and do both signs work together? |
| 5, 6, 7 | as 1, 2, and 4. **Encoding B:** one region 6 with levels from -63 to 63, Olympus's regions 0 to 3 stay on | Does the hardware read a level below 0? Then Natural keeps more of its own colors |
| 8, 9 | glow of the areas over 200, weight 128 and 256, red | Is the halation right with 4 bytes for each pixel, and how strong must it be? |
| 10 | as 9, over 150 | Which start fits ART1, whose white is only 219? |
| 11 | grain 64, picture at 243 of 256 | Is the brightness back? This costs about 5 percent of the color |
| 12 | grain 64, then the same noise again with -64, moved by 32 pixels | Does the adder take a negative weight? Then the grain has a mean of 0 and the color stays |
| 13 | edit 1 with grain 64 and red glow 128 over 170 | Do the three work in one development? |

The red step: s is twice the brightness over the start, 160 at most. The glow gets Y = s, Cb = 128 - 7/16 s, and Cr = 128 + 3/4 s.

Encoding A in Natural turns Olympus's seven color regions off while an edit is on. The model says that this changes the picture by 1.1
codes (rms), and by 4.1 codes or less for 95 percent of the colors in `PB130001.ORF`. Encoding B changes it by 0.8 codes (I).

The code has the same hooks and place as the first build: two hooks of 7 bytes, and 1,932 bytes in the place of the PENPAL commands
p13 to p31, with 975 bytes free. Segment 1 and the kernel range do not change.

## 3. Checked in the emulator

| Check | Result |
|---|---|
| `scripts/probecheck.py`: edits 0 to 13 in Natural and in ART1, preview and JPEG, Disable IBIS image. Edits 1, 5, 12, and 13 also on the standard image | pass: the color table equals the Python encoder's, the passes and weights are the planned ones, Olympus's words are back, and every picture buffer is given back |
| The same with a write-back data cache: edits 1, 5, 10, 12, and 13 in ART1 | pass |
| The red step on a random picture | equal to the formula, 19,200 of 19,200 pixels |
| [Current] with edit 2 chosen, and Custom1 at 60 | Olympus's table |
| `scripts/rehearse.py`: the 30 developments | 30 JPEGs, all logs right |
| The console commands of the changed area, against stock | only p13 to p31 and the commands that webcam-19 already replaced answer differently |
| `hookcheck`, `boot-test`, `update-path-test`, free-space check | pass (the last three on both images) |

The emulator does not run the image hardware, so it shows no picture. The weight of -64 and the levels below 0 are U until the run.

| Image | sha256 |
|---|---|
| Disable IBIS | `121678f1e5cd3f0002f54857acf439979f8f123423bc312c410c0d9ce8e40bf2` |
| standard | `3143156f5d89124b8dc01df0d1302437b54eb5388e4e7c03fff1e385096fe2b1` |

## 4. The camera run

**Before the update:** the update tool's own start-up checks with the full menu comparison have not run on these images. They must
pass first. Write the sha256 in the camera log. Debug Log is On, and the camera is in live view, in USB mode MTP.

```
uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py run /path/to/LUTC9999.ORF /path/to/new-folder
```

`LUTC9999.ORF` is the synthetic RAW of the first run. The run makes 30 developments: 0, 1 to 13, and 0 again, in Natural and in ART1. It
then puts the look pack and the settings back. It needs no assembler. Copy the new folder to a computer and judge it there:

```
uv run python experiments/2026-12-30-raw-edit-hsl/scripts/camera_run.py judge /path/to/new-folder
```

**Wear and time:** no shutter press, one flash, about 10 restarts, about 15 minutes (I: the rehearsal used 10 minutes of camera time
without the restarts and the transfers).

The limits were set before the run:

| Development | Passes when | Another result means |
|---|---|---|
| 0 again | no pixel differs from the first 0 | something of an edit stays: stop |
| 1 to 7, size | 0.9 to 1.15 of the model's change | near 0 in 2, 3, and 4: the hardware does not take region 6 as planned |
| 1 to 7, rest | at most 1 code from the model in ART1, 2 in Natural | 5, 6, 7 only: compare the printed models "read as unsigned" and "minuses as zero". The one that fits tells how the hardware reads the levels, and the feature takes encoding A |
| 1 to 7, steps | at most 6 codes more between neighbors in a gradient than the model | hard borders. In the first run good edits had 4, and the borders in Natural 7 to 14 |
| 1 to 7, grays | Cb and Cr at most 1.5 codes from the model | the edit colors grays |
| 8, 9, 10 | beside the bright square: 1.5 codes or more of light, 1 or more of red, blue not higher. Areas under the start move by at most 1 code | no red: read the logged pixel. Green or blocks: the format is still wrong |
| 11, 12 | flat areas within 1.5 codes of their brightness, noise 3.5 to 7 codes (12: 4.9 to 9.9), the wheel keeps 0.93 to 1.03 of its color | 12 much too bright or white: the adder reads the weight as a large positive number. The feature takes 11 |
| 13 | noise as 11, light as 8 | the three do not work together |
| every log | as many ends as starts, the planned passes and regions, Olympus's words back | restart the camera and stop |

`camera_run.py self-check` runs the judge on pictures from the model: the right ones pass, and pictures under wrong names fail. Look at the JPEGs
too: 12 can show a repeated pattern, because it uses the noise twice.

If the camera freezes, remove the battery. Only setting 293 is stored, and the changed words are only in RAM.

## 5. The feature as expected before the run

- **Color:** hue, saturation, and luminance for 8 colors work in a film simulation. Edits upward are measured, and edits downward follow
  from the rule (I). Natural and the other Picture Modes work with encoding A (I), and keep more of their colors with B if it passes.
- **Grain:** a strength works, and needs a correction of the brightness.
- **Halation:** the blur and its strength work. The bright areas and the red follow from the format (I).

## 6. Camera results of the second run (2026-12-30)

30 developments, 30 JPEGs, no freeze, and nothing stayed changed. 13 checks missed their limits. V camera.

| Edits | Result | Decision |
|---|---|---|
| 1 to 4, encoding A | Size 0.98 to 1.02 of the plan. Rest 0.2 to 1.2 codes. Grays within 1.1 codes. One miss: edit 1 in ART1 has a rest of 1.16 with a limit of 1 | Encoding A is the feature's |
| 5, 6, 7, encoding B | 6 and 7 pass, and 5 fails with a rest of 13.1 codes and steps of 77 in Natural. Levels below 0 work, but not next to levels above 0 | Encoding B is out |
| 8, 9: glow over 200 | Right in Natural. In ART1 only 0.7 to 0.9 codes of light, because its white is 219 | The start follows the picture's white |
| 10: glow over 150 | Light and red are right. The limit for areas under the start fails (27 codes in Natural, 13 in ART1), because the flat area of the RAW is brighter than 150 there (I) | As above |
| 8 to 10, bright area | The bright area itself turns orange (seen in the JPEGs) | The glow must leave the source |
| 11: darker picture under the grain | Brightness -2.2 and -1.7 codes, color 0.95 | Out |
| 12: second noise pass with a negative weight | Brightness +0.3 codes, color 1.00, noise 7.0 codes | This is the feature's grain |
| 13: all together | Noise, light, and red are right in both | The three work in one development |

A preview takes 0.42 s with a color edit, 1.06 s with halation, 1.38 s with grain, and 2.03 s with both.
