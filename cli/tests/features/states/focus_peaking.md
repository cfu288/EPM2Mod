# Focus peaking

In manual focus, colored lines mark the sharp edges in live view, so you can see what is in focus with any lens.

```mermaid
flowchart TD
    none["No lines<br/>autofocus, or Peaking Off"]
    lines["Lines in live view<br/>MF in P, A, S, M or ART"]
    paused["Lines paused"]
    none -->|"MF, with a Peaking color"| lines
    lines -->|"Autofocus, or Peaking Off"| none
    lines -->|"Half press, photo review,<br/>menu, playback"| paused
    paused -->|"Back in live view"| lines
    lines -->|"iAUTO, SCN or movie mode"| none
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `focus_peaking/mf-on` | Autofocus, Peaking on a color | Set AF Mode to MF | Live view has lines in that color | [Guide] |
| `focus_peaking/default-color` | After Reset Full, or a new camera | Set AF Mode to MF | White lines. Peaking is White until I change it | [Probe] |
| `focus_peaking/autofocus` | Lines in live view | Set AF Mode to S-AF, C-AF or C-AF+TR | No lines | [Guide], [MF notes] |
| `focus_peaking/peaking-off` | Lines in live view | Set Peaking to Off | No lines | [Guide] |
| `focus_peaking/s-af-mf-ring` | S-AF+MF, MF Assist On, Peaking on a color | Hold the shutter button halfway and turn the focus ring | The view zooms in, with lines | [Guide], [MF notes] |
| `focus_peaking/s-af-mf-no-assist` | S-AF+MF, MF Assist Off | Turn the focus ring | No lines | [Guide] |
| `focus_peaking/half-press` | MF, lines in live view | Press the shutter button halfway | The lines go while I hold it, and come back after | [Guide], [MF notes] |
| `focus_peaking/photo` | Lines in live view | Take a photo | No lines in the photo or its review. They come back in live view | [Guide], [MF notes] |
| `focus_peaking/menu` | Lines in live view | Open and close a menu | The lines are there again | [Tests] |
| `focus_peaking/playback` | Lines in live view | Open and close playback | The lines are there again | [Probe] |
| `focus_peaking/art-mode` | Lines in live view | Change to ART | The lines stay | [Probe] |
| `focus_peaking/iauto-scn` | Lines in live view | Change to iAUTO or SCN | No lines. These modes use autofocus | [Probe] |
| `focus_peaking/movie-mode` | Lines in live view | Change to movie mode, recording or not | No lines ([to do]) | [Guide], [probe] |
| `focus_peaking/back-to-p` | Movie, iAUTO or SCN | Go back to P | MF and the lines are there again | [Probe] |
| `focus_peaking/preset-mf` | Autofocus, Peaking on a color | Press Fn with Preset MF | The camera is in MF and has lines. Fn again takes them away | [Probe] |
| `focus_peaking/interval-waits` | Lines in live view | Time Lapse Settings On | The lines stay while the camera waits for the shutter button | [Probe] |
| `focus_peaking/myset` | Any | Load a Myset | The Peaking color of the Myset comes into use | [Mysets guide] |
| `focus_peaking/off-on` | Lines in live view | Switch the camera off and on | The camera starts in MF with the lines | [Probe] |
| `focus_peaking/reset-basic` | Lines in live view | Reset Basic | Autofocus, so no lines. The Peaking color stays | [Probe] |
| `focus_peaking/log` | Lines in live view, Debug Log On | Wait | The Debug Log does not fill with the same record | [Tests] |

## Probes

Emulator, build webcam-17, 2026-12-26. Peaking was Red and AF Mode MF in P. After each event the probe read whether the
firmware's test for the lines passes, and the focus mode in use.

[guide]: ../../../../docs/guide/focus-peaking.md

[mysets guide]: ../../../../docs/guide/mysets.md#settings-saved-in-a-myset

[mf notes]: ../../../../experiments/2026-11-21-peaking-mf/NOTES.md

[probe]: #probes

[tests]: ../test_focus_peaking.py

[to do]: ../../../../TODO.md#focus-peaking
