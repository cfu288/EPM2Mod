# USB update

Your computer installs a new firmware over the cable, so you do not use the card or hold a button.

```mermaid
flowchart TD
    start["USB screen, MTP"]
    checked["Image in the camera's memory<br/>and checked"]
    write["Writing<br/>do not unplug"]
    done["New version runs"]
    stopped["Stopped<br/>nothing is written"]
    start -->|"Upload, check"| checked
    checked -->|"Screen lit, and y"| write
    write -->|"ON/OFF at the end"| done
    start -->|"Low battery, live view,<br/>cable out, damaged image"| stopped
    checked -->|"Any other answer"| stopped
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `usb_update/write` | The image is checked | y | The camera writes the firmware once, with its screen lit | [Guide] |
| `usb_update/check-fails` | Upload | The camera finds the image damaged | Nothing is written | [Command] |
| `usb_update/write-without-check` | The camera has not checked the image | A program asks for the write | The camera refuses | [Tests] |
| `usb_update/answer-no` | The image is checked | Any answer but y, or a dark screen | Nothing is written | [Guide] |
| `usb_update/cable-out-upload` | Upload | Pull the cable | Nothing is written | [Command] |
| `usb_update/power-lost-write` | Writing | The cable comes out, or the camera loses power | Unknown. The guide says not to do it | [Guide] |
| `usb_update/battery-low` | Battery under 80 % | Start the update | It stops before it does anything | [Command] |
| `usb_update/live-view` | The camera is in live view after a webcam session | Start the update | It stops before it does anything | [Guide] |
| `usb_update/wrong-version` | Written | The camera starts with another version | The command says so | [Command] |
| `usb_update/never-back` | Written | The camera does not come back | The command says how to get my settings back | [Tests] |
| `usb_update/backlit-lcd` | Written, or stopped | The update ends | Backlit LCD is as I had it | [To do] |
| `usb_update/program-dies-before` | Upload | The program on the computer dies | Nothing is written (from the code, not run) | [Command] |
| `usb_update/program-dies-write` | Writing | The program on the computer dies | Unknown | None |
| `usb_update/older-firmware` | A firmware without this feature | Start the update | The command puts the file on the card and says what to press on the camera | [Command] |
| `usb_update/settings-kept` | Written | The new version starts | Unknown | None |
| `usb_update/whole-update` | USB screen, MTP | The whole update on a real camera | The camera runs the new version | [Guide] |

[command]: ../../../../docs/dev/camera-shell.md#camera-flash

[guide]: ../../../../docs/dev/usb-update.md

[tests]: ../test_usb_update.py

[to do]: ../../../../TODO.md#experiments-after-the-release
