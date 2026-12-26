# Lowest shutter speed

With ISO Auto in P and A, the row Lowest S/S Setting sets the slowest shutter speed that the camera uses before it raises
the ISO.

```mermaid
flowchart TD
    auto["Auto<br/>Olympus's own limit"]
    enough["The light is enough<br/>shutter speed at or above my limit"]
    iso["Less light<br/>shutter speed at my limit, ISO rises"]
    slow["ISO at the High Limit<br/>shutter speed slows down"]
    auto -->|"Choose a speed"| enough
    enough -->|"Darker"| iso
    iso -->|"Darker still"| slow
    enough -->|"Auto, or Reset Full"| auto
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `lowest_shutter_speed/row-stores` | Any | Choose a speed in Lowest S/S Setting | The row keeps it | [Guide] |
| `lowest_shutter_speed/limit-p` | P, ISO Auto below its High Limit, a limit faster than Olympus's | The light gets less | The shutter speed stays at my limit, and the ISO rises | [Guide] |
| `lowest_shutter_speed/limit-a` | A, ISO Auto below its High Limit, a limit faster than Olympus's | The light gets less | The shutter speed stays at my limit, and the ISO rises | [Guide] |
| `lowest_shutter_speed/iso-at-high-limit` | P, ISO Auto, a limit | Darker, with the ISO at its High Limit | The shutter speed slows down below my limit | [Guide], [probe] |
| `lowest_shutter_speed/bright` | P, ISO Auto, a limit | More light | The shutter speed gets faster, and the ISO stays low | [Probe] |
| `lowest_shutter_speed/slow-limit` | P, ISO Auto, a limit slower than Olympus's | The light gets less | The shutter speed goes down to my limit first, and then the ISO rises | [Guide] |
| `lowest_shutter_speed/auto` | P or A, ISO Auto | Lowest S/S Setting on Auto | The shutter speed goes as low as Olympus's own | [Guide] |
| `lowest_shutter_speed/fixed-iso` | P, a limit | Set the ISO myself | The limit does nothing | [Guide] |
| `lowest_shutter_speed/s-m` | S or M, a limit | Shoot | The limit does nothing | [Guide], [probe] |
| `lowest_shutter_speed/iauto-scn-art-movie` | iAUTO, SCN, ART or movie, a limit | Shoot | The limit does nothing. The row can still be set | [Guide], [probe] |
| `lowest_shutter_speed/flash` | P or A, a limit, flash up | Shoot | The limit does nothing | [Guide] |
| `lowest_shutter_speed/myset` | Any | Load a Myset | The limit of the Myset comes into use | [Mysets guide] |
| `lowest_shutter_speed/off-on` | A limit | Switch the camera off and on | The limit is still in use | [Probe] |
| `lowest_shutter_speed/reset-basic` | A limit | Reset Basic | The limit stays | [Probe] |
| `lowest_shutter_speed/reset-full` | A limit | Reset Full | The row is on Auto | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26. The limit was 1/250. The probe gave the exposure calculation four amounts of
light, and read the shutter speed and the ISO that it chose.

[guide]: ../../../../docs/guide/lowest-shutter-speed.md

[mysets guide]: ../../../../docs/guide/mysets.md#settings-saved-in-a-myset

[probe]: #probes
