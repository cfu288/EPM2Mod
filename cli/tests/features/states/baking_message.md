# Messages in RAW Data Edit

While the camera works on a RAW, RAW Data Edit shows a loaf and "Baking" (preview), then a bicycle and "Out for delivery" (save), in place of "Busy". Custom Menu J,
Baking Message switches the messages off.

```mermaid
flowchart TD
    list["RAW Data Edit<br/>list of slots"]
    baking["Box with the bar<br/>Baking"]
    ask["The preview<br/>Yes or No"]
    out["Box with the bar<br/>Out for delivery"]
    done["The JPEG is saved<br/>Reset or No"]
    list -->|"OK"| baking
    baking --> ask
    ask -->|"Yes"| out
    ask -->|"No"| list
    out --> done
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `baking_message/preview` | RAW Data Edit | OK on Current, Custom1 or Custom2 | The box says "Baking" | [Notes] |
| `baking_message/save` | The preview | Yes | The box says "Out for delivery" | [Notes] |
| `baking_message/art-bkt` | RAW Data Edit | ART BKT, Yes | "Baking" for the first preview, then "Out for delivery" until the last JPEG | [Notes] |
| `baking_message/off` | Baking Message Off | RAW Data Edit | The box says "Busy" both times | [Notes] |
| `baking_message/row` | Custom Menu J | Baking Message, Off or On | The choice stays after a power-off | [Notes] |
| `baking_message/language` | Another menu language than English | RAW Data Edit | The box has the language's own text both times | [Notes] |
| `baking_message/elsewhere` | JPEG Edit, All Erase | The camera works | The box says "Busy" | [Notes] |
| `baking_message/after` | A RAW edit was saved, left at the preview, or failed | JPEG Edit | The box says "Busy" | [Notes] |
| `baking_message/reset` | Baking Message Off | Reset Basic or Full | It stays Off | [Notes] |
| `baking_message/myset` | Any | Save or load a Myset | Baking Message stays as it is | [Notes] |

[notes]: ../../../../experiments/2027-01-01-baking-message/NOTES.md
