# Playback over USB

While a computer holds the camera over USB in MTP, the playback button shows your photos, as it does without the cable.
Olympus opens its print screen there, or its USB screen when the newest file is a movie.

```mermaid
flowchart TD
    live["Live view"]
    photos["Playback:<br/>my photos"]
    print["Olympus's print screen"]
    off["Camera off"]
    live -->|"PLAY"| photos
    photos -->|"PLAY, half press, MENU,<br/>or the computer"| live
    photos -->|"ON/OFF, or the cable out"| off
    live -->|"PLAY in a webcam session<br/>or in USB mode Storage"| print
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `playback_over_usb/play` | Live view, MTP | Press PLAY | My photos | [Plan] |
| `playback_over_usb/info` | Playback, MTP | Press INFO | The same displays as without the cable, the Light Box included | [Plan] |
| `playback_over_usb/browse` | Playback, MTP | Press RIGHT or LEFT | The next or the previous photo | [Plan] |
| `playback_over_usb/back` | Playback, MTP | Press PLAY, press the shutter halfway, or close the menu | Live view | [Plan] |
| `playback_over_usb/computer-live` | Playback, MTP | The computer starts live view | Live view | [Plan] |
| `playback_over_usb/photo-after` | Live view after playback, MTP | Take a photo | The photo arrives on the computer | [Plan] |
| `playback_over_usb/idle` | Playback, MTP | Wait | Playback stays | [Plan] |
| `playback_over_usb/off` | Playback, MTP | Switch the camera off | The camera is off | [Plan] |
| `playback_over_usb/cable-out` | Playback, MTP | Pull the cable | The camera switches off, as in live view | [Plan] |
| `playback_over_usb/print` | Playback without the cable | Plug the cable in, then press OK | Olympus's print screen, then its USB screen | [Plan] |
| `playback_over_usb/storage` | Live view, USB mode Storage | Press PLAY | As Olympus has it | [Plan] |
| `playback_over_usb/webcam` | Webcam session | Press PLAY | As Olympus has it | [Plan] |
| `playback_over_usb/no-cable` | Live view without the cable | Press PLAY | As Olympus has it | [Plan] |
| `playback_over_usb/empty-card` | Live view, MTP, empty card | Press PLAY twice | Playback without a photo, then live view | [Plan] |
| `playback_over_usb/movie` | Live view, MTP, the newest file is a movie | Press PLAY | Playback on the movie | [Plan] |
| `playback_over_usb/recording` | A movie records, MTP | Press PLAY | The movie records on | [Plan] |
| `playback_over_usb/quick` | Live view, MTP | Press PLAY six times quickly | Playback or live view | [Plan] |
| `playback_over_usb/computer-reads` | Playback, MTP | The computer takes a screenshot or reads a file | Playback stays | [Plan] |
| `playback_over_usb/restart` | Playback, MTP | The computer restarts the camera | The USB screen. After live view opens, PLAY shows my photos | [Plan] |
| `playback_over_usb/interval` | Interval shooting waits, MTP | Press PLAY | As without the cable | [Plan] |
| `playback_over_usb/myset` | Playback, MTP, a Myset on with Myset Cycle | Press PLAY | Live view with the same Myset | [Plan] |
| `playback_over_usb/lens-myset` | Playback, MTP, the Myset of my lens on | Press PLAY | Live view with the same Myset | [Plan] |
| `playback_over_usb/raw-data-edit` | Playback on a RAW, MTP | Press OK, then OK on RAW Data Edit | RAW Data Edit, as without the cable | [Plan] |
| `playback_over_usb/snapshot` | Live view, MTP | Save a snapshot, change settings, restore it | My settings, those of the new features included | [Plan] |
| `playback_over_usb/deleted` | Live view, MTP, the computer deleted photos or wrote a file | Press PLAY | The photos that are on the card | [Plan] |
| `playback_over_usb/erase` | Playback after such a delete, MTP | Erase the photo that shows | Only that photo goes | [Plan] |
| `playback_over_usb/photo-after-delete` | Live view after such a delete and playback, MTP | Take a photo | A new file, and the others stay | [Plan] |
| `playback_over_usb/deleted-menu` | Live view, MTP, the computer deleted photos | Press MENU | The menu, with the photos that are on the card | [Plan] |
| `playback_over_usb/delete-refused` | Playback or a menu, MTP | The computer deletes a photo | The camera is busy, and the photo stays | [Plan] |
| `playback_over_usb/deleted-start` | Live view, MTP, after a delete and playback | The camera starts again, then press PLAY | The photos that are on the card | [Plan] |
| `playback_over_usb/list-busy` | Live view, MTP, after a delete, and the camera writes a photo for more than 2 s | Press PLAY | Olympus's print screen; the next PLAY shows the photos | [Plan] |
| `playback_over_usb/card-out` | Playback, MTP | Take the card out | Olympus's USB screen (from the code, not run) | [Plan] |
| `playback_over_usb/printer` | A printer on the cable | Press PLAY | As Olympus has it (from the code, not run) | [Plan] |

[plan]: ../../../../gen/playback-cable/PLAN.md
