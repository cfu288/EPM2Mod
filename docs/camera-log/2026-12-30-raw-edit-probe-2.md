# 2026-12-30: raw-edit-probe-2, the second probe of color, grain, and halation edits

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-30 | `data/builds/raw-edit-probe-2.json`, label 2027.03.26 | Standard `3143156f5d89124b8dc01df0d1302437b54eb5388e4e7c03fff1e385096fe2b1`; Disable IBIS `121678f1e5cd3f0002f54857acf439979f8f123423bc312c410c0d9ce8e40bf2` | **Flashed 2026-12-30 (Disable IBIS), over USB in MTP from the rig's Raspberry Pi.** The screen said OK 5 minutes 20 seconds after the write, and the servo pressed ON/OFF twice. All 30 developments made a JPEG. Hue, saturation, and luminance work upward and downward, in Natural and in a film simulation, with 0.98 to 1.02 of the planned size (edits 1 to 4). Grain with a second pass of negative weight keeps the brightness (0.3 codes). Halation is limited to bright areas and is red. It also colors the bright areas themselves. |

The run and its limits are in [PROBE-2.md](../../experiments/2026-12-30-raw-edit-hsl/PROBE-2.md).
