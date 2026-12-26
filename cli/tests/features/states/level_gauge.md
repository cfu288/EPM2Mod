# Level gauge

The Level Gauge shows two tilt bars in live view, so you can keep horizons and verticals straight.

```mermaid
flowchart TD
    off["Row Off<br/>INFO shows no gauge"]
    on["Row On<br/>another live view display"]
    gauge["Level Gauge on the screen<br/>It stays after a menu, playback,<br/>a mode change, and off and on"]
    off -->|"Level Gauge row: On"| on
    on -->|"Level Gauge row: Off"| off
    on -->|"INFO until the bars show"| gauge
    gauge -->|"INFO, or Reset Basic"| on
    gauge -->|"Row Off, or Reset Full"| off
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `level_gauge/info-skips-gauge` | Row Off | Press INFO in live view | INFO goes through the other displays and skips the gauge | [Tests] |
| `level_gauge/info-reaches-gauge` | Row On | Press INFO in live view | INFO reaches the Level Gauge | [Guide] |
| `level_gauge/reset-basic` | Row On, gauge on the screen | Reset Basic | The row stays On. Live view goes back to its first display | [Probe] |
| `level_gauge/reset-full` | Row On | Reset Full | The row is Off | [Probe] |
| `level_gauge/myset-load` | Row On | Load a Myset | The row and the live view display that the Myset holds come into use | [Probe] |
| `level_gauge/tilt` | Gauge on the screen | Tilt the camera | The bars follow the tilt. A bar is green when its axis is level | [Guide] |
| `level_gauge/upright` | Gauge on the screen | Hold the camera upright | A bar moves to the left edge of the screen, for one way of holding it (seen on the camera) | [Notes] |
| `level_gauge/info-leaves-gauge` | Gauge on the screen | Press INFO | The next display shows | [Tests] |
| `level_gauge/row-off-on-gauge` | Gauge on the screen | Set the row Off | Live view goes to its first display | [Probe] |
| `level_gauge/menu-playback` | Gauge on the screen | Open and close a menu, or playback | The gauge is there again | [Probe] |
| `level_gauge/mode-change` | Gauge on the screen | Change to A, iAUTO, ART or SCN | The gauge stays | [Probe] |
| `level_gauge/movie-mode` | Gauge on the screen | Change to movie mode | The gauge stays in Olympus's own form, without the added shooting information (the form is from the code, not run) | [Probe], [notes] |
| `level_gauge/movie-records` | Gauge on the screen | A movie records | Unknown | None |
| `level_gauge/off-on` | Gauge on the screen | Switch the camera off and on | The gauge is there again | [Probe] |
| `level_gauge/interval-waits` | Gauge on the screen | Time Lapse Settings On | The gauge stays while the camera waits for the shutter button. INFO does not change the display | [Probe] |
| `level_gauge/adjust` | Any | Level Adjust, Adjust | The present position becomes level (seen on the camera) | [Guide], [camera log] |
| `level_gauge/adjust-reset` | Any | Level Adjust, Reset | The camera goes back to its factory level. Not yet seen on the camera ([to do]) | [Guide] |

## Probes

Emulator, build webcam-17, 2026-12-26. The row was On and INFO pressed until setting 28 (the live view display) was 11,
the gauge. Setting 28 was read again after each event.

[guide]: ../../../../docs/guide/level-gauge.md

[notes]: ../../../../experiments/2026-11-19-gauge-info/NOTES.md

[probe]: #probes

[tests]: ../test_level_gauge.py

[to do]: ../../../../TODO.md#level-gauge

[camera log]: ../../../../docs/camera-log/2026-11-14-level-adjust-row.md
