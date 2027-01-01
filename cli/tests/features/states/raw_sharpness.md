# Sharpness in RAW Data Edit

Custom1 and Custom2 of RAW Data Edit each keep a Sharpness, so you can set how crisp a film simulation looks after you
took the photo.

```mermaid
flowchart TD
    list["RAW Data Edit<br/>cursor on Custom1 or Custom2"]
    strip["The slot's settings<br/>cursor on Sharpness"]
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
| `raw_sharpness/step` | The slot's settings | RIGHT or LEFT | Sharpness goes up or down by 1, and the other slot keeps its own | [Notes] |
| `raw_sharpness/limit` | Sharpness at +2 or -2 | RIGHT at +2, LEFT at -2 | Sharpness stays | [Notes] |
| `raw_sharpness/preview` | The slot's settings | OK | A new preview with the new Sharpness | [Notes] |
| `raw_sharpness/develop` | RAW Data Edit | The slot, Yes | A JPEG with the slot's Sharpness | [Notes] |
| `raw_sharpness/current` | RAW Data Edit | Current, Yes | A JPEG without the Sharpness of a slot | [Notes] |
| `raw_sharpness/off-on` | Any | Switch the camera off and on | Both values stay | [Notes] |
| `raw_sharpness/reset` | Any | Reset Full | Both values are 0. Reset Basic leaves them | [Notes] |
| `raw_sharpness/myset` | Any | Load a Myset | Both values stay | [Notes] |

[notes]: ../../../../experiments/2026-12-30-raw-edit-sharpness/NOTES.md
