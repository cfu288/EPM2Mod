# 2026-12-31: raw-edit-crop-date-2, the probe for 65:24 and a date stamp without the RAM at 0x7E4CA000

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-31 | `data/builds/raw-edit-crop-date-2.json`, label 2027.04.08: as `raw-edit-crop-date-1`, but its 8 bytes of state stand beside its code, so it needs no other free RAM. A probe for one camera test, never for release | Standard `1f8357e232cd8451739cd76c87b0be92a68640c4fa7b8c9671aa8cb30cc27a9c`; Disable IBIS `a669557bc3660654c7bfbf9619aa45f95d4ae69ea4e15b18a490646ce3942383` | Disable IBIS installed on the test camera over USB. The run passed: 65:24 comes out at 4608 x 1704, the date is in the photo, and the last 4:3 photo equals the first. Settings and files as before |

The plan of the run and the emulator results are in section 5, and the results on the camera in section 7, of
[the notes](../../experiments/2026-12-31-raw-edit-aspect-date/NOTES.md).

Not shown: how playback displays a 65:24 photo. The screenshot has the RAW of the run. Standard is not flashed.
