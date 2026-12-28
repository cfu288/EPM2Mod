# Interval shooting

The camera takes up to 240 photos by itself at an interval that you choose, for a time-lapse without a remote.

```mermaid
flowchart TD
    off["Time Lapse Settings Off<br/>my own settings<br/>On needs P, A, S or M and the clock"]
    wait["Waiting for the<br/>shutter button<br/>S-AF, one photo at a time<br/>It stays in P, A, S and M"]
    run["Taking photos"]
    off -->|"On"| wait
    wait -->|"Shutter button"| run
    run -->|"The last photo"| off
    wait -->|"Off, playback,<br/>switch off, or iAUTO,<br/>ART, SCN or movie"| off
    run -->|"MENU, shutter button,<br/>or another mode"| off
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `interval_shooting/on` | Off | Time Lapse Settings On | The camera waits for the shutter button | [Guide] |
| `interval_shooting/off` | Waiting | Time Lapse Settings Off | What On changed comes back: AF mode, drive mode and ART BKT | [Tests] |
| `interval_shooting/other-modes` | iAUTO, ART, SCN or movie | Open Time Lapse Settings | The row is gray | [Guide] |
| `interval_shooting/no-clock` | Off, clock not set | Open Time Lapse Settings | The row is gray | [Guide] |
| `interval_shooting/pasm-change` | Waiting | Change between P, A, S and M | The camera still waits | [Probe] |
| `interval_shooting/mode-ends` | Waiting | Change to iAUTO, ART, SCN or movie | The wait ends, and Time Lapse Settings is Off | [Probe] |
| `interval_shooting/start` | Waiting | Press the shutter button | The camera takes the number of photos that I set | [Guide] |
| `interval_shooting/interval` | Taking photos | Wait | The photos are at least my interval apart. With 1 s they are about 3 s apart | [Guide] |
| `interval_shooting/start-delay` | Waiting, with a Start Waiting Time | Press the shutter button | The first photo comes after that time | [Guide] |
| `interval_shooting/long-interval` | Taking photos, interval over 90 s | Wait | The camera sleeps between the photos and wakes for each one (from the code, not run; [to do]) | [Notes], [to do] |
| `interval_shooting/cancel` | Taking photos | Press MENU or the shutter button, or change the mode | The sequence ends, and the photos so far stay (from the code, not run; [to do]) | [Notes] |
| `interval_shooting/movie` | Taking photos, Time Lapse Movie On | The last photo is done | The camera also makes a movie of the photos (seen on the camera with 125 photos) | [Guide], [notes] |
| `interval_shooting/full-240` | Taking photos | 240 photos | Unknown ([to do]) | None |
| `interval_shooting/card-full-before` | Waiting | Set more photos than the card holds | The camera shows "Card Full" (emulator; the camera's behavior is unknown) | [To do] |
| `interval_shooting/card-full-off-on` | "Card Full" on the screen | Switch the camera off and on | Time Lapse Settings is Off (emulator) | [To do] |
| `interval_shooting/card-full-during` | Taking photos | The card fills up | Unknown ([to do]) | None |
| `interval_shooting/no-card` | Off, no card | Time Lapse Settings On | The camera waits, as with a card | [Probe] |
| `interval_shooting/battery-low` | Taking photos | The battery gets empty | The camera switches off (from the code, not run). Whether it makes the movie is unknown | [Working notes] |
| `interval_shooting/playback` | Waiting | Open playback | The wait ends, and Time Lapse Settings is Off | [Probe] |
| `interval_shooting/menu-info` | Waiting | Open a menu, or press INFO or the movie button | The camera still waits, and no movie starts | [Probe] |
| `interval_shooting/myset-settings` | Off | Load a Myset | Frame, the two times and Time Lapse Movie do not change | [Probe] |
| `interval_shooting/art-bkt` | Off, ART BKT On | Time Lapse Settings On | ART BKT is Off while the camera waits, and On again after it | [Probe] |
| `interval_shooting/off-on` | Waiting | Switch the camera off and on | Time Lapse Settings is Off, and Frame and the times stay | [Probe] |
| `interval_shooting/lost-clock` | Time Lapse Settings stored On, clock lost | Switch the camera on | The camera starts normally in my shooting mode, and Time Lapse Settings is Off (emulator) | [Tests] |
| `interval_shooting/start-with-clock` | Time Lapse Settings stored On, clock set | Switch the camera on | The camera starts in my shooting mode and waits for the shutter button (emulator) | [Tests] |
| `interval_shooting/reset` | Waiting | Reset Basic or Full | Time Lapse Settings is Off, Frame is 99 and both times are 1 s. The notes expected 10 photos and 5 s ([to do]) | [Probe] |

For Fn while the camera waits, see the [Mysets chart] and the [snap focus chart].

## Probes

Emulator, build webcam-17, 2026-12-26, clock set. After each event the probe read setting 482 (Time Lapse Settings), the
screen in use, and the settings 483 to 486.

[guide]: ../../../../docs/guide/interval-shooting.md

[mysets chart]: mysets.md

[notes]: ../../../../experiments/2026-11-13-intervalometer/README.md

[probe]: #probes

[snap focus chart]: snap_focus.md

[tests]: ../test_interval_shooting.py

[to do]: ../../../../TODO.md#interval-shooting

[working notes]: ../../../../experiments/2026-11-13-intervalometer/NOTES.md
