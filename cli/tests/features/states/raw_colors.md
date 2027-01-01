# Color, grain and mist in RAW Data Edit

Custom1 and Custom2 of RAW Data Edit each keep edits of eight colors, a Grain, a Mist and a Date Stamp, so you can change a photo
after you took it, on top of the slot's film simulation. All Edits puts them all back at once. Aspect has the ratios 21:9 and 65:24 too.

```mermaid
flowchart TD
    list["RAW Data Edit<br/>cursor on Custom1 or Custom2"]
    strip["The slot's settings<br/>cursor on Color to All Edits"]
    preview["The preview<br/>Yes or No"]
    done["The JPEG is saved"]
    list -->|"RIGHT"| strip
    strip -->|"LEFT or RIGHT"| strip
    strip -->|"OK"| preview
    list -->|"OK"| preview
    preview -->|"MENU"| strip
    preview -->|"Yes"| done
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `raw_colors/rows` | The slot's settings | DOWN | The new rows are between the aspect ratio and Noise Filter | [Notes] |
| `raw_colors/step` | The slot's settings | RIGHT or LEFT | The value of the chosen color goes up or down by 1, and the other slot keeps its own | [Notes] |
| `raw_colors/limit` | A value at its end | RIGHT or LEFT | The value stays | [Notes] |
| `raw_colors/off` | All Edits On | LEFT on All Edits | Every edit is 0 | [Notes] |
| `raw_colors/on` | All Edits Off | RIGHT on All Edits, or a new value | RIGHT brings the values back. A new value does too, and its step counts from the old value | [Notes] |
| `raw_colors/ratio` | The slot's settings | RIGHT on Aspect | 21:9 and 65:24 come after the camera's five ratios, and a development crops to them | [Date notes] |
| `raw_colors/date` | The slot's settings | RIGHT on Date Stamp | The date of the RAW is in the lower right corner of the crop, in the order of the camera's clock setting | [Date notes] |
| `raw_colors/no-effect` | Dramatic Tone or i-Enhance in the slot | Color | The row says that the color edits have no effect | [Notes] |
| `raw_colors/preview` | The slot's settings | OK | A new preview after a new value, and none without one | [Notes] |
| `raw_colors/develop` | RAW Data Edit | The slot, Yes | A JPEG with the slot's edits | [Notes] |
| `raw_colors/mist` | Mist Low or High | The slot, Yes | Bright areas glow in their own color, and the dark far from them stays | [Date notes] |
| `raw_colors/mist-focal` | Mist Low or High | The slot, Yes | The glow is wider for a photo with a longer focal length | [Date notes] |
| `raw_colors/mist-old` | A slot with a Mist of 3 to 7 from an older build | Any | The slot has High | [Date notes] |
| `raw_colors/ways` | A color edit | The slot, Yes | The colors that the edit does not name stay, with Natural's own color regions on, in another order or replaced | [Notes] |
| `raw_colors/one-step` | Two neighboring colors, one with a value | One step of the other one, also to the opposite sign | The colors between them change by one step too | [Notes] |
| `raw_colors/neutral` | Every value 0 | The slot, Yes | The JPEG of a camera without the edits | [Notes] |
| `raw_colors/next` | A development with edits ended | Current, ART BKT, live view or a photo | A picture without the edits | [Notes] |
| `raw_colors/stop` | A development with edits runs | A key, power-off or an error | The camera has Olympus's colors after it | [Notes] |
| `raw_colors/off-on` | Any | Switch the camera off and on | Every value stays | [Notes] |
| `raw_colors/reset` | Any | Reset Full | Every value is 0. Reset Basic leaves them | [Notes] |
| `raw_colors/myset` | Any | Load a Myset | Every value stays | [Notes] |

[notes]: ../../../../experiments/2026-12-30-raw-edit-colors/NOTES.md
[date notes]: ../../../../experiments/2026-12-31-raw-edit-aspect-date/NOTES.md
