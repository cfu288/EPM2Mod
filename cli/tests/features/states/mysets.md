# Mysets

A Myset is a saved group of settings. One press of Fn or the movie button, or a choice on the mode screen, switches to it,
and another press switches back.

"Button" means Fn or the movie button (◉) with a Myset as its function. "My settings" are the ones from before the Myset.

```mermaid
flowchart TD
    off["No Myset on<br/>P, A, S or M"]
    on["Myset on<br/>its settings and mode<br/>It stays after a menu,<br/>playback, and off and on"]
    other["iAUTO, ART, SCN or movie<br/>The button does nothing"]
    second["Another Myset on"]
    off --->|"Button, or<br/>mode screen"| on
    on -->|"Button, or<br/>P, A, S, M,<br/>or Reset Basic"| off
    on -->|"No button has it,<br/>and Mysets for<br/>iAUTO is Off"| off
    off -->|"Mode screen"| other
    on -->|"Mode screen:<br/>that Myset"| second
    other -->|"Mode screen"| off
    on -->|"Mode screen,<br/>or Reset Full"| other
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `mysets/save` | No Myset on | Reset/Myset, Myset n, Set | The Myset holds my settings and my shooting mode | [Guide], [tests] |
| `mysets/added-rows` | No Myset on | Save a Myset, then load it | The rows that EPM2Mod adds come back with it: Peaking, Preset MF distance, Lowest S/S Setting and Spot Metering | [Guide], [tests] |
| `mysets/interval-settings` | No Myset on | Save a Myset, change the Time Lapse Settings, load the Myset | Frame, the two times and Time Lapse Movie stay as I changed them. The Myset does not hold them ([to do]) | [Probe] |
| `mysets/fn-on` | No Myset on | Press Fn | The Myset loads | [Guide] |
| `mysets/name-shown` | No Myset on | Press Fn | Live view shows the name of the Myset, such as My1 | [Guide] |
| `mysets/fn-off` | Myset on | Press Fn again | My settings and my shooting mode come back | [Guide] |
| `mysets/movie-button-on` | No Myset on | Press the movie button | The Myset loads. The button no longer records | [Guide], [button notes] |
| `mysets/movie-button-off` | Myset on | Press the movie button again | My settings come back | [Guide] |
| `mysets/long-press` | No Myset on | Hold the button | One change, as with a short press | [Button notes] |
| `mysets/screen-on` | No Myset on, Mysets for iAUTO On | Choose a Myset on the mode screen | It loads with its shooting mode | [Guide] |
| `mysets/screen-off` | Myset on, Mysets for iAUTO On | MENU, OK | My settings come back | [Guide] |
| `mysets/screen-on-fn-off` | Myset on from the mode screen | Press Fn that has the same Myset | My settings come back | [Guide] |
| `mysets/screen-to-other-myset` | Myset on | Choose another Myset on the mode screen | The other Myset loads. Leaving it brings back my settings, not those of the first Myset | [Screen notes] |
| `mysets/touch-on` | No Myset on, Mysets for iAUTO On | Tap a Myset's row on the mode screen | That Myset loads | [Guide] |
| `mysets/touch-same` | Myset on | Tap the row of the Myset that is on | The screen closes. Nothing loads again | [Touch notes] |
| `mysets/screen-lists-saved` | Some Mysets saved, Mysets for iAUTO On | Open the mode screen | Only the saved Mysets are there, in the place of iAUTO | [Guide] |
| `mysets/screen-none-saved` | No Myset saved, Mysets for iAUTO On | Open the mode screen | iAUTO is in its place | [Guide] |
| `mysets/unsaved` | No Myset on | Press a button whose Myset was never saved | Nothing | [Guide] |
| `mysets/other-myset-on` | Myset on | Press the button that has another Myset | Nothing | [Guide] |
| `mysets/iauto-art-scn` | iAUTO, ART or SCN | Press the button | Nothing | [Probe] |
| `mysets/movie-mode` | Movie mode | Press Fn | Nothing | [Guide] |
| `mysets/movie-mode-movie-button` | Movie mode | Press the movie button that has a Myset | Nothing. No recording starts either | [Probe] |
| `mysets/movie-records` | A movie starts, records or ends | Press Fn | Nothing | [Cycle tests], [cycle notes] |
| `mysets/movie-in-myset` | Myset on | Record a movie | Unknown | None |
| `mysets/menu-open` | A menu is open | Press Fn | Nothing | [Tests] |
| `mysets/playback-press` | Playback | Press Fn | Nothing | [Probe] |
| `mysets/interval-waits` | Time Lapse Settings On, no Myset on | Press Fn | Nothing | [Tests] |
| `mysets/interval-in-myset` | Myset on | Time Lapse Settings On, then Fn | The camera waits for the shutter button, and Fn does nothing. MENU, OK leaves the Myset and ends the wait | [Probe] |
| `mysets/change-dropped` | Myset on | Change a setting, leave, load the Myset again | The Myset has its saved values | [Guide] |
| `mysets/photo` | Myset on | Take a photo | The photo has the film simulation and the exposure of the Myset | [Tests] |
| `mysets/menu-playback` | Myset on | Open and close a menu, or playback | The Myset stays on | [Probe] |
| `mysets/mode-chosen` | Myset on | Choose P, A, S, M, ART, SCN or movie on the mode screen | The Myset is left, and my settings are back | [Latch notes] |
| `mysets/fn-reassigned` | Myset on, Mysets for iAUTO Off, no other button has the Myset | Give Fn a function that is not a Myset | The Myset is left | [Guide] |
| `mysets/fn-reassigned-other-button` | Myset on, the movie button has it too | Give Fn another function | The Myset stays on. The movie button can still leave it | [Tests] |
| `mysets/screen-row-off` | Myset on from the mode screen, no button has it | Set Mysets for iAUTO Off | The Myset is left | [Probe] |
| `mysets/save-over` | Myset on | Reset/Myset, the same Myset, Set | The Myset holds the settings in use now, and they come back at its next load | [Probe] |
| `mysets/recall` | No Myset on | Reset/Myset, Myset n, Yes | The settings come into use, my shooting mode stays, and live view shows no Myset name. Fn gets the function that it had when the Myset was saved | [Guide], [probe] |
| `mysets/recall-older-than-button` | No Myset on | Press Fn, when the Myset was saved before Fn had a Myset | The Myset loads, Fn keeps the Myset as its function, and the next press leaves it | [Probe] |
| `mysets/myset-reset` | Myset on | Reset/Myset, the same Myset, Reset | The Myset stays on with the settings in use. The next press leaves it, and the press after that does nothing ([to do]) | [Probe] |
| `mysets/off-on` | Myset on | Switch the camera off and on | The Myset is still on with its saved values. A press leaves it | [Guide] |
| `mysets/sleep` | Myset on | The camera sleeps, then wakes | Unknown. The emulator did not go to sleep | None |
| `mysets/battery-out` | Myset on | Take the battery out without switching off | The camera starts without the Myset, with my settings (emulator; the camera may save at other moments) | [Probe] |
| `mysets/reset-basic-row-off` | Myset on by Fn or the movie button, Mysets for iAUTO Off | Reset Basic | The Myset is left. My shooting mode is back with the default settings, also after off and on, and the saved Mysets stay | [Tests] |
| `mysets/reset-basic-row-on` | Myset on, Mysets for iAUTO On | Reset Basic | As with Mysets for iAUTO Off | [Tests] |
| `mysets/reset-full` | Myset on | Reset Full | iAUTO. All Mysets are erased, and Mysets for iAUTO is Off | [Probe] |
| `mysets/preset-mf` | Preset MF on by Fn, the movie button has a Myset | Load the Myset and leave it | The Myset has its own AF mode. After it, Preset MF is on again at my distance ([snap focus](snap_focus.md), build fix-preset-mf-1) | [Tests][preset tests] |

## Probes

Emulator, build webcam-17, 2026-12-26. Myset1 was saved in A with exposure compensation +1.0, and my settings were P with
another value. After each event the probe read the shooting mode, the mode dial state, exposure compensation and the
saved Mysets.

[guide]: ../../../../docs/guide/mysets.md

[button notes]: ../../../../experiments/2026-12-06-myset-button-4/NOTES.md

[latch notes]: ../../../../experiments/2026-12-04-myset-latch/NOTES.md

[screen notes]: ../../../../experiments/2026-12-07-myset-issue40/NOTES.md

[touch notes]: ../../../../experiments/2026-12-10-myset-touch/NOTES.md

[cycle tests]: ../test_myset_cycle.py

[cycle notes]: ../../../../experiments/2026-12-14-myset-cycle/NOTES.md

[probe]: #probes

[tests]: ../test_mysets.py

[to do]: ../../../../TODO.md#myset

[bugs]: ../../../../TODO.md#bugs-to-fix-in-the-next-release

[preset tests]: ../test_snap_focus.py
