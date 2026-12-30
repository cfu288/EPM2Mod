# 2026-12-30: raw-edit-probe-1, color, grain, and halation edits in RAW Data Edit

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-30 | `data/builds/raw-edit-probe-1.json`, label 2027.03.23: webcam-19 with `raw-edit-probe` and `raw-edit-probe-log` | Standard `07f84b765cda7ae98242b167cf6a457ab27516363d25f24bac6612fa2c3a9066`; Disable IBIS `6a2dfe485e0f74e864d3725d603cca2e7cfa79351d3bc8d1294574b5c7ed3039` | **Flashed 2026-12-30 (Disable IBIS), over USB in MTP from the rig's Raspberry Pi.** The camera's check of the file passed. After 10 minutes the servo pressed ON/OFF twice, and the camera started with label 2027.03.23. All 51 developments made a JPEG, and the camera did not freeze. Grain passed all limits. Natural's color table in a film simulation gave Natural's picture. Color edits upward work in a film simulation for hue and luminance, and edits downward change nothing. The step for the bright areas and the red of the halation is wrong: the upper part of the picture turns green. |

The run, its limits, and what each result means are in section 4 of
[PROBE.md](../../experiments/2026-12-30-raw-edit-hsl/PROBE.md).
The causes of the failures are in [PROBE-2.md](../../experiments/2026-12-30-raw-edit-hsl/PROBE-2.md).

This is the first build that runs code in the place of the PENPAL commands p13 to p31, segment 2 at 0x7E9BA8A4.
