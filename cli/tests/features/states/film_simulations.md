# Film simulations

Load Looks puts the film simulations of a look pack in the ART entries, so your photos and live view have their colors.

```mermaid
flowchart TD
    olympus["Olympus's 12 art filters"]
    pack["The look pack's<br/>film simulations"]
    load["Loading<br/>the file is checked"]
    olympus -->|"Load Looks, Load"| load
    pack -->|"Load Looks, Load"| load
    load -->|"A good look pack"| pack
    load -->|"No file or a bad file:<br/>nothing changes"| olympus
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `film_simulations/load` | Any | Load Looks, Load, with a look pack on the card | The film simulations are in the ART menu, and the row reads Loaded | [Guide] |
| `film_simulations/replace` | Film simulations loaded | Load another look pack | It replaces the first one. An entry that it leaves out has its Olympus filter again | [Guide] |
| `film_simulations/no-file` | Any | Load Looks, Load, no look pack on the card | The row reads "No file", and nothing changes | [Tests], [loader] |
| `film_simulations/no-card` | Any, no card | Load Looks, Load | Nothing changes, and the camera works on | [Probe] |
| `film_simulations/damaged` | Any | Load Looks, Load, with a damaged look pack | The row reads "Bad file", and nothing changes | [Tests], [loader] |
| `film_simulations/card-out` | Film simulations loaded | Start the camera without the card | They are still there | [Guide] |
| `film_simulations/battery-out-after` | Film simulations loaded, the row reads Loaded | Take the battery out without switching off | They are still there. The camera saves them at once | [Probe], [notes] |
| `film_simulations/battery-out-loading` | Loading | Take the battery out | The camera starts with all of the old ones or all of the new ones | [Probe], [notes] |
| `film_simulations/entry-in-use` | A film simulation is the Picture Mode | Load another look pack | The entry stays chosen and has the new film simulation | [Probe] |
| `film_simulations/in-myset` | A Myset is on | Load Looks, Load | They load, and the Myset stays on | [Probe] |
| `film_simulations/myset-entry` | A Myset holds an ART entry | Load another look pack, then the Myset | The Myset holds the place, so it uses what is there now (from the code, not run) | [Mysets guide] |
| `film_simulations/interval-waits` | Time Lapse Settings On | Load Looks, Load | They load, and the camera still waits for the shutter button | [Probe] |
| `film_simulations/photo` | A film simulation in use | Take a photo | EXIF Image Description names the film simulation | [Guide] |
| `film_simulations/art-bkt-shot` | ART BKT On | Take a photo | One JPEG for each entry, with its name | [Guide] |
| `film_simulations/art6` | A film simulation in ART 6, Pin Hole's place | Take a photo | The same white balance as in another place | [Tests] |
| `film_simulations/movie` | A film simulation in use | Record a movie | The movie has only part of the film simulation | [Guide] |
| `film_simulations/add-effects` | A film simulation in use | Add Effects or Filter Type | Unknown. The guide calls it not tested | [Guide] |
| `film_simulations/off-on` | Film simulations loaded | Switch the camera off and on | They are still there | [Guide] |
| `film_simulations/reset` | Film simulations loaded | Reset Basic or Full | They stay. Only a look pack with Olympus's filters takes them out | [Probe], [guide] |

## Probes

Emulator, build webcam-17, 2026-12-26, with the look pack of the tests. After each event the probe read the names of the
ART entries. One battery pull was 150 ms into the load; the camera then had the new names.

[guide]: ../../../../docs/guide/film-looks.md

[loader]: ../../../../gen/stock-films/loader.py

[mysets guide]: ../../../../docs/guide/mysets.md#settings-saved-in-a-myset

[notes]: ../../../../experiments/2026-11-17-card-looks/design.md

[probe]: #probes

[tests]: ../test_film_simulations.py
