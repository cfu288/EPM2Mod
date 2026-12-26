# Spot metering

Spot, Spot Hilight and Spot Shadow meter at your AF target, so a subject outside the center gets the right exposure
without moving the camera.

```mermaid
flowchart TD
    center["Meters at the center<br/>as Olympus's own"]
    target["Meters at my AF target"]
    center -->|"Row On for the metering mode in use,<br/>and one AF target"| target
    target -->|"Row Off, or All Targets"| center
    target -->|"C-AF+TR, iAUTO, SCN<br/>or movie mode"| center
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `spot_metering/spot` | Spot, its row On, one AF target | Move the AF target | Spot meters at the target | [Guide] |
| `spot_metering/spot-hilight` | Spot Hilight, its row On, one AF target | Move the AF target | Spot Hilight meters at the target | [Guide] |
| `spot_metering/spot-shadow` | Spot Shadow, its row On, one AF target | Move the AF target | Spot Shadow meters at the target | [Guide] |
| `spot_metering/touch` | Spot, its row On, any AF target | Tap the subject | The camera meters at that point (seen on the camera) | [Guide], [notes] |
| `spot_metering/row-off` | Spot, its row Off | Move the AF target | Spot meters at the center | [Guide] |
| `spot_metering/all-targets` | Spot, its row On, no tapped point | Choose All Targets | Spot meters at the center | [Guide] |
| `spot_metering/row-stores` | Any | Set the row Spot to On | The row keeps it | [Tests] |
| `spot_metering/esp-center-weighted` | ESP or center-weighted, all rows On | Move the AF target | No change. The rows act only on the three spot modes | [Guide] |
| `spot_metering/gray` | iAUTO, SCN or movie | Open the menu row Spot Metering | The row is gray | [Guide] |
| `spot_metering/c-af-tr` | Spot, its row On | AF Mode C-AF+TR | Spot meters at the center | [Notes], [probe] |
| `spot_metering/face-priority` | Spot, its row On, Face Priority on | A face is in the picture | The camera meters at the AF point, not at the face | [Guide], [probe] |
| `spot_metering/magnified` | Spot, its row On | Magnify live view, or Digital Tele-converter On | Unknown. The notes list it as open | [Notes] |
| `spot_metering/target-after-mode` | Spot, its row On, target off the center | Change the shooting mode | The target stays where it was, also in A and back in P | [Probe] |
| `spot_metering/movie-mode` | Spot, its row On | Change to movie mode | Movie mode has its own metering mode, and it is not moved | [Probe] |
| `spot_metering/movie-records` | Spot, its row On, P | Record a movie with the movie button | Unknown | None |
| `spot_metering/myset` | Any | Load a Myset | The three rows, the metering mode and the target of the Myset come into use | [Mysets guide], [probe] |
| `spot_metering/off-on` | Spot, its row On | Switch the camera off and on | The row, the metering mode and the target stay (seen on the camera for the row and the mode) | [Notes], [probe] |
| `spot_metering/reset-basic` | Spot, its row On | Reset Basic | The row stays On. The metering mode is ESP and the target is back at the start | [Probe] |
| `spot_metering/reset-full` | Any | Reset Full | The three rows are Off | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26. The live view picture was bright at the AF target and dark elsewhere. After each
event the probe read how far the exposure moved when the row went from Off to On.

[guide]: ../../../../docs/guide/spot-metering.md

[mysets guide]: ../../../../docs/guide/mysets.md#settings-saved-in-a-myset

[notes]: ../../../../experiments/2026-11-24-af-spot-metering/NOTES.md

[probe]: #probes

[tests]: ../test_spot_metering.py
