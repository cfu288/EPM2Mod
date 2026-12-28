# Snap focus

One press of Fn moves the lens to a distance that you chose, so you can shoot without waiting for autofocus. The camera's
menus call it Preset MF.

```mermaid
flowchart TD
    af["Preset MF off<br/>my AF mode"]
    on["Preset MF on<br/>MF at my distance,<br/>distance on the screen"]
    mf["MF, no distance<br/>on the screen"]
    error["An error in live view<br/>no lens, or<br/>lens not supported"]
    af -->|"Fn"| on
    on -->|"Fn"| af
    on -->|"Another shooting mode,<br/>or Reset Basic"| af
    on -->|"SCN or a Myset"| away["Preset MF waits<br/>the AF mode of<br/>SCN or the Myset"]
    away -->|"Back to P, A, S or M"| on
    on -->|"Off and on,<br/>with a lens"| on
    on -->|"Off and on,<br/>with no lens"| mf
    af ---->|"Fn, but no lens, or<br/>a lens that refuses"| error
    error -->|"A press, menu<br/>or playback"| af
    mf -->|"A lens is on,<br/>and live view<br/>draws again"| on
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `snap_focus/fn-moves-lens` | Preset MF off, a lens that accepts the distance | Press Fn | The lens goes to my distance | [Guide], [tests] |
| `snap_focus/fn-shows-distance` | Preset MF off, a lens that accepts the distance | Press Fn | Live view shows the distance and the sharp zone | [Guide] |
| `snap_focus/fn-mf` | Preset MF off, a lens that accepts the distance | Press Fn | The camera is in MF | [Guide] |
| `snap_focus/fn-back` | Preset MF on, I was in autofocus before | Press Fn again | My AF mode comes back | [Guide] |
| `snap_focus/fn-back-from-mf` | Preset MF on, I was in MF before | Press Fn again | The camera goes to autofocus, as with Olympus's own MF function | [Design] |
| `snap_focus/no-lens` | Preset MF off, no lens | Press Fn | Live view says "PreMF: no lens", and the AF mode stays | [Design], [firmware], [probe] |
| `snap_focus/lens-refuses` | Preset MF off, a lens that refuses or stops more than a quarter off the distance | Press Fn | Live view says "PreMF: lens not supported", and my AF mode comes back (from the code, not run) | [Firmware] |
| `snap_focus/lumix-lens` | Preset MF off, one of the Lumix lenses that the guide names | Press Fn | The lens does not go to the distance. What live view then says is unknown | [Guide] |
| `snap_focus/error-goes` | An error of Preset MF in live view | A press, a menu or playback | The error goes (from the code, not run) | [Firmware] |
| `snap_focus/distance-changed` | Preset MF on | Change Preset MF distance | The camera sends the lens to the new distance when live view is back (from the code, not seen with a real lens). Preset MF stays on | [Firmware], [probe] |
| `snap_focus/aperture-zoom` | Preset MF on | Change the aperture or the zoom | The sharp zone on the screen follows (from the code, not run) | [Design] |
| `snap_focus/hyperfocal-aperture` | Preset MF on, distance Hyperfocal | Change the aperture by a quarter stop or more | The camera works out the distance again and sends the lens there (from the code, not run) | [Firmware] |
| `snap_focus/focus-ring` | Preset MF on | Turn the focus ring | Unknown | None |
| `snap_focus/half-press` | Preset MF on | Press the shutter button | The camera is in MF, so it takes the photo without autofocus | [Guide] |
| `snap_focus/menu-playback` | Preset MF on | Open and close a menu, or playback | Preset MF stays on | [Probe] |
| `snap_focus/playback-fn` | Preset MF on, in playback | Press Fn | Nothing | [Probe] |
| `snap_focus/other-fn-function` | Preset MF on | Give Fn another function | Preset MF stays on. AF Mode is then the way back to autofocus | [Probe] |
| `snap_focus/pasm-change` | Preset MF on | Change from P to A | Preset MF is off and the AF mode is back | [Tests] |
| `snap_focus/iauto-art` | iAUTO or ART | Press Fn | Preset MF goes on there too. A change to P switches it off | [Probe] |
| `snap_focus/scn` | SCN | Press Fn | Nothing | [Probe] |
| `snap_focus/scn-and-back` | Preset MF on in P, A, S or M | Change to SCN and back | Preset MF is on again: MF, the lens at my distance, and the distance on the screen. The next Fn brings my AF mode back | [Tests] |
| `snap_focus/movie-mode` | Movie mode | Press Fn | Nothing | [Tests] |
| `snap_focus/movie-and-back` | Preset MF on, from autofocus | Change to movie mode and back to P, also with the camera switched off and on in movie mode | My AF mode is back | [Tests], [probe] |
| `snap_focus/movie-and-back-mf` | Preset MF on, from MF | Change to movie mode and back to P | Preset MF stays on, with the lens at my distance | [Tests] |
| `snap_focus/movie-records` | A movie records | Press Fn | Unknown | None |
| `snap_focus/interval-waits` | Time Lapse Settings On, interval shooting waits | Press Fn | Nothing, as with Olympus's own MF function. My AF mode is there after Time Lapse Settings Off | [Tests] |
| `snap_focus/myset` | Preset MF on in P, A, S or M | Load a Myset and leave it | The Myset has its own AF mode. After it, Preset MF is on again, and the next Fn brings my AF mode back | [Tests] |
| `snap_focus/on-in-a-myset` | Myset on | Press Fn, then leave the Myset or switch the camera off and on | Preset MF is off, as with every change that I make inside a Myset | [Probe] |
| `snap_focus/myset-distance` | Any | Load a Myset | The Preset MF distance of the Myset comes into use | [Mysets guide] |
| `snap_focus/off-on` | Preset MF on, a lens on the camera | Switch the camera off and on | Preset MF is on again: MF, the lens at my distance, and the distance on the screen. The next Fn brings my AF mode back | [Tests] |
| `snap_focus/late-lens` | Preset MF on | Switch the camera off, and on without a lens | MF, no distance on the screen and no error. When a lens is on and live view draws its panel again, Preset MF is on again | [Tests] |
| `snap_focus/af-mode-off-on` | Preset MF on | Choose another AF Mode, then switch the camera off and on | Preset MF stays off, and the camera is in the AF mode that I chose | [Probe] |
| `snap_focus/own-mf` | AF Mode MF, Preset MF off | A start, a Myset, SCN, movie mode or A | MF stays as it is. The lens does not move, and Preset MF stays off | [Tests] |
| `snap_focus/sleep` | Preset MF on | The camera sleeps, then wakes | Unknown. The emulator did not go to sleep | None |
| `snap_focus/lens-change` | Preset MF on | Change the lens | Unknown | None |
| `snap_focus/reset-basic` | Preset MF on | Reset Basic | Preset MF is off, Fn has its default function, and the distance stays | [Probe] |
| `snap_focus/reset-full` | Any | Reset Full | The distance is 2m again | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26, with a made-up lens. The rows for a start, a Myset, SCN, movie mode and
interval shooting come from the build fix-preset-mf-1, 2026-12-27. After each event the probe read the focus mode in use, the
state byte of Preset MF and AF Mode, current and stored.

[guide]: ../../../../docs/guide/snap-focus.md

[mysets guide]: ../../../../docs/guide/mysets.md#settings-saved-in-a-myset

[design]: ../../../../experiments/2026-11-28-snap-focus/design.md

[probe]: #probes

[tests]: ../test_snap_focus.py

[firmware]: ../../../../gen/snap-focus/snap.s
