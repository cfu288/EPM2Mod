# Saturation in RAW Data Edit

Custom1 and Custom2 of RAW Data Edit each keep a Saturation, so you can set how strong the colors of a film simulation are after you
took the photo.

```mermaid
flowchart TD
    list["RAW Data Edit<br/>cursor on Custom1 or Custom2"]
    strip["The slot's settings<br/>cursor on Saturation"]
    preview["The preview<br/>Yes or No"]
    done["The JPEG is saved"]
    play["The RAW in playback"]
    list -->|"RIGHT"| strip
    strip -->|"LEFT or RIGHT"| strip
    strip -->|"OK"| preview
    list -->|"OK"| preview
    preview -->|"MENU"| strip
    preview -->|"No"| play
    preview -->|"Yes"| done
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `raw_saturation/step` | The slot's settings | RIGHT or LEFT | Saturation goes up or down by 1, and the other slot keeps its own | [Notes] |
| `raw_saturation/limit` | Saturation at +2 or -2 | RIGHT at +2, LEFT at -2 | Saturation stays | [Notes] |
| `raw_saturation/preview` | The slot's settings | OK | A new preview with the new Saturation | [Notes] |
| `raw_saturation/develop` | RAW Data Edit | The slot, Yes | A JPEG with the slot's Saturation | [Notes] |
| `raw_saturation/current` | RAW Data Edit | Current, Yes | A JPEG without the Saturation of a slot | [Notes] |
| `raw_saturation/art-bkt` | RAW Data Edit | ART BKT, Yes | JPEGs of film simulations with their own colors | [Notes] |
| `raw_saturation/next` | A development with a slot ended | Current, live view or a photo | The film simulation has its own colors | [Notes] |
| `raw_saturation/stop` | A development with a slot runs | A key, power-off or an error | The film simulation has its own colors after it | [Notes] |
| `raw_saturation/off-on` | Any | Switch the camera off and on | Both values stay | [Notes] |
| `raw_saturation/reset` | Any | Reset Full | Both values are 0. Reset Basic leaves them | [Notes] |
| `raw_saturation/myset` | Any | Load a Myset | Both values stay | [Notes] |

[notes]: ../../../../experiments/2026-12-30-raw-edit-saturation/NOTES.md
