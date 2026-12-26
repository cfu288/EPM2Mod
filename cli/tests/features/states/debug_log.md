# Debug Log

With Debug Log On, the camera writes what it did to EPM2LOG.BIN on the card, so a fault can be found later.

```mermaid
flowchart TD
    off["Off<br/>nothing is recorded"]
    memory["On<br/>records wait in memory"]
    card["EPM2LOG.BIN<br/>on the card"]
    off -->|"Debug Log On"| memory
    memory -->|"Menu, playback<br/>or switch off"| card
    card -->|"Live view"| memory
    memory -->|"Debug Log Off,<br/>or Reset Full"| off
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `debug_log/on-writes` | On, no USB since the start | Open a menu | The records go to EPM2LOG.BIN on the card | [Reference] |
| `debug_log/playback-writes` | On, no USB since the start | Open playback | The records go to the card | [Reference], [probe] |
| `debug_log/off-writes` | On, no USB since the start | Switch the camera off | The records go to the card | [Reference] |
| `debug_log/off-no-file` | Off | Use the camera | No file is written | [Tests] |
| `debug_log/turned-off` | On, a log on the card | Debug Log Off | The file stays and does not grow | [Probe] |
| `debug_log/no-card` | On, no card | Use the camera | The camera works on | [Tests] |
| `debug_log/card-full` | On | The card is full | Unknown | None |
| `debug_log/file-full` | On | EPM2LOG.BIN reaches 4 MiB | The camera writes no more until the file is deleted | [Reference] |
| `debug_log/memory-full` | On | No menu, playback or switch-off for a long time | The oldest records are lost. With peaking lines that takes about 100 s ([to do]) | [Reference] |
| `debug_log/card-busy` | On | Open a menu while a photo is saved | The camera writes the log later (from the code, not run) | [Reference] |
| `debug_log/movie-records` | On | A movie records | Unknown | None |
| `debug_log/usb-session` | On | The camera was on USB | The records stay in memory. The camera writes no log until I switch it off and on | [Scripts], [firmware] |
| `debug_log/crash` | On | The camera freezes, and the battery is taken out | Records that were not on the card are lost, or are in the next session if the memory kept them. Not known for the camera ([to do]) | [Reference] |
| `debug_log/off-on` | On | Switch the camera off and on | Debug Log is still On | [Probe] |
| `debug_log/myset` | Any | Load a Myset | Debug Log does not change | [Probe] |
| `debug_log/reset-basic` | On | Reset Basic | Debug Log is still On | [Probe] |
| `debug_log/reset-full` | On | Reset Full | Debug Log is Off | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26. After each event the probe read setting 447 (Debug Log) and the size of
EPM2LOG.BIN.

[probe]: #probes

[reference]: ../../../../docs/reference/logging.md

[tests]: ../test_debug_log.py

[to do]: ../../../../TODO.md#foundations

[scripts]: ../../../../docs/dev/camera-scripts.md

[firmware]: ../../../../gen/log-pc-off/mkspec.py
