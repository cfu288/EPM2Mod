# Light Box

Light Box shows two photos side by side in playback, so you can compare similar shots.

```mermaid
flowchart TD
    off["Row Off<br/>INFO shows no Light Box"]
    on["Row On<br/>one photo in playback"]
    box["Light Box<br/>two photos"]
    off -->|"Light Box row: On"| on
    on -->|"Light Box row: Off,<br/>or Reset"| off
    on -->|"INFO until two photos show"| box
    box -->|"INFO, or leave playback"| on
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `light_box/info-skips-box` | Row Off, playback | Press INFO | INFO goes through the other displays and skips the Light Box | [Tests] |
| `light_box/info-reaches-box` | Row On, playback | Press INFO | INFO reaches the Light Box | [Guide] |
| `light_box/two-photos` | Row On, several photos | Press INFO | Two of my photos are side by side | [Guide] |
| `light_box/browse` | Light Box | Press RIGHT or LEFT | The photo on the right changes, and the left one stays | [Guide], [notes] |
| `light_box/pick` | Light Box | Press OK | The right photo is also on the left | [Guide], [notes] |
| `light_box/zoom` | Light Box | Turn the control dial | Both photos zoom in, and the arrow pad moves both | [Guide], [notes] |
| `light_box/fn-magnify` | Light Box | Press Fn with Magnify | It does not zoom | [Guide] |
| `light_box/one-photo` | Row On, one photo on the card | Press INFO | INFO reaches the Light Box, and the same photo is on both sides | [Probe] |
| `light_box/no-photo` | Row On, empty card or no card | Press INFO in playback | The display does not change | [Probe] |
| `light_box/movie-file` | Light Box | Go to a movie | Unknown | None |
| `light_box/leave-playback` | Light Box | Leave playback and open it again | Playback starts with one photo | [Probe] |
| `light_box/off-on` | Light Box | Switch the camera off and on | The row is still On, and playback starts with one photo | [Probe] |
| `light_box/reset` | Row On | Reset Basic or Full | The row is Off | [Probe] |
| `light_box/myset` | Any | Load a Myset | The Light Box row of the Myset comes into use | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26, with cards that hold several photos, one photo and none. After each event the
probe read setting 27 (the playback display; 11 is the Light Box) and setting 257 (the row).

[guide]: ../../../../docs/guide/light-box.md

[notes]: ../../../../experiments/2026-11-19-light-box/NOTES.md

[probe]: #probes

[tests]: ../test_light_box.py
