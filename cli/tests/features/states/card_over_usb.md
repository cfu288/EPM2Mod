# Card over USB

Your computer puts a look pack or a firmware file on the card through the camera, so you do not take the card out.

```mermaid
flowchart TD
    ready["Camera in MTP<br/>card as it was"]
    writing["Writing<br/>the old file is gone"]
    whole["The new file is whole"]
    part["Part of the file<br/>on the card"]
    ready -->|"Write a file<br/>that the camera knows"| writing
    writing -->|"The last piece"| whole
    writing -->|"Cable out, or<br/>camera off"| part
    part -->|"Write it again"| whole
    ready -->|"Another file, no card<br/>or a locked one: refused"| ready
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `card_over_usb/write` | Camera in MTP, no look pack on the card | Write a look pack | It is on the card byte for byte | [Notes], [tests] |
| `card_over_usb/replace` | A look pack is on the card | Write another one | It replaces the first | [Notes], [tests] |
| `card_over_usb/remove` | A file of ours is on the card | Remove it | That file goes, and no other | [Notes], [tests] |
| `card_over_usb/unknown-file` | Camera in MTP | Write a file that the camera does not know | The computer does not send it, and the camera would refuse it. The card is as it was | [Notes], [tests], [computer tests] |
| `card_over_usb/remove-photo` | Camera in MTP | Remove a photo of mine | The camera refuses | [Notes], [tests] |
| `card_over_usb/card-full` | The card is full | Write a file | The computer says that the card is missing, locked or full | [Computer tests] |
| `card_over_usb/no-card` | No card, or a locked one | Write a file | The computer says that the card is missing, locked or full | [Computer tests] |
| `card_over_usb/cable-out` | Writing | Pull the cable, plug it in, write again | The file is whole. Until then the card has only a part of it | [Computer tests] |
| `card_over_usb/camera-off` | Writing | Switch the camera off, or the battery gets empty | Unknown. The camera removes the old file first, so it is gone | [Notes] |
| `card_over_usb/session-runs` | Webcam or tethering | Write a file | Unknown | None |
| `card_over_usb/older-firmware` | A firmware without this feature | Write a file | The computer says so and writes nothing | [Computer tests] |

For a look pack that is not whole, see the [film simulations chart].

[film simulations chart]: film_simulations.md

[notes]: ../../../../experiments/2026-12-19-usb-card-write/NOTES.md

[tests]: ../test_card_over_usb.py

[computer tests]: ../../component/test_camcard.py
