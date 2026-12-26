# ART BKT in RAW Data Edit

ART BKT develops one RAW in each film simulation that you chose, so you can compare them on the camera.

```mermaid
flowchart TD
    play["A RAW in playback"]
    list["RAW Data Edit<br/>cursor on ART BKT"]
    busy["Busy<br/>one JPEG after another"]
    done["Reset or No"]
    play -->|"OK, RAW Data Edit"| list
    list -->|"MENU, or No"| play
    list -->|"OK, Yes"| busy
    busy -->|"The last JPEG"| done
    done -->|"No"| play
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `raw_art_bkt/yes` | RAW Data Edit, some entries On | ART BKT, Yes | One JPEG in my Picture Mode and one for each film simulation that is On | [Guide] |
| `raw_art_bkt/no-entry` | RAW Data Edit, all entries Off | ART BKT, Yes | One JPEG in my Picture Mode | [Guide] |
| `raw_art_bkt/names` | ART BKT is done | Look at a JPEG's EXIF | Image Description names its film simulation | [Guide] |
| `raw_art_bkt/custom1` | RAW Data Edit | Custom1, Yes | One JPEG with the name of Custom1's film simulation | [Films guide] |
| `raw_art_bkt/leave` | RAW Data Edit | MENU, or No | Playback, and nothing is saved | [Notes] |
| `raw_art_bkt/jpeg-only` | A photo without a RAW | OK | Unknown | None |
| `raw_art_bkt/olympus-filter` | Dramatic Tone, Key Line or Watercolor is On | ART BKT, Yes | That JPEG looks like Natural | [Guide] |
| `raw_art_bkt/end-no` | The Reset or No screen | No | Playback | [Guide] |
| `raw_art_bkt/end-reset` | The Reset or No screen | Reset | The RAW Data Edit list comes back, as after Olympus's own entries (seen there in the emulator, not after ART BKT) | [Desk study] |
| `raw_art_bkt/picture-mode-back` | ART BKT is done | Go back to live view | My Picture Mode is as before | [Probe] |
| `raw_art_bkt/key-in-busy` | Busy | Press MENU or the playback button | The key does nothing, and all JPEGs are saved | [Probe] |
| `raw_art_bkt/power-in-busy` | Busy | Switch the camera off | All JPEGs are saved, and then the camera switches off | [Probe] |
| `raw_art_bkt/battery-in-busy` | Busy | The battery is taken out | The next start has my Picture Mode. Which JPEGs are whole is unknown | [Probe] |
| `raw_art_bkt/card-full` | Busy | The card fills up | Unknown. The notes list it as not tested | [Notes] |
| `raw_art_bkt/myset` | Any | Load a Myset | The ART BKT entries of the Myset come into use | [Probe] |
| `raw_art_bkt/off-on` | Entries chosen | Switch the camera off and on | The entries stay | [Probe] |
| `raw_art_bkt/reset` | Entries chosen | Reset Basic or Full | The entries go back to the default ones | [Probe] |

## Probes

Emulator, build webcam-17, 2026-12-26, one RAW on the card and two entries On. The probe pressed the key as soon as the
first JPEG was on the card, then counted the JPEGs and read the Picture Mode.

[films guide]: ../../../../docs/guide/film-looks.md#usage

[guide]: ../../../../docs/guide/art-bkt.md

[notes]: ../../../../experiments/2026-11-24-artbkt-production/NOTES.md

[probe]: #probes

[desk study]: ../../../../experiments/2026-11-20-raw-edit-art-bkt/NOTES.md
