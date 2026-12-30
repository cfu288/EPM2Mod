# USB update

Your computer installs a new firmware over the cable, so you do not use the card or hold a button.

```mermaid
flowchart TD
    start["USB screen, MTP"]
    light["Screen lit<br/>the command reads<br/>that it is on"]
    upload["Image goes into<br/>the camera's memory,<br/>and the camera checks it"]
    write["Writing<br/>do not unplug"]
    done["New version runs"]
    stopped["Stopped<br/>nothing is written"]
    start -->|"Start the update"| light
    light -->|"The backlight is on"| upload
    upload -->|"The image is good"| write
    write -->|"ON/OFF at the end"| done
    start -->|"Low battery,<br/>live view, or no<br/>EPM2Mod label"| stopped
    light -->|"The screen<br/>is dark"| stopped
    upload -->|"Cable out, or<br/>damaged image"| stopped
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `usb_update/light` | USB screen, MTP, battery 80 % or more | Start the update | The camera's screen lights and stays lit, and the command reads that it is on. Nothing is uploaded yet | [Guide], [command tests] |
| `usb_update/screen-lit` | The command reads the backlight | It is on | The image goes into the camera's memory, and the camera checks it | [Command tests] |
| `usb_update/screen-dark` | The command reads the backlight | It is off | Nothing is uploaded and nothing is written | [Command tests] |
| `usb_update/write` | The camera checks the image | The image is good | The camera writes the firmware once, with its screen lit | [Command tests] |
| `usb_update/check-fails` | The camera checks the image | The image is damaged | Nothing is written | [Command tests] |
| `usb_update/write-without-check` | The camera has not checked the image | A program asks for the write | The camera refuses | [Tests] |
| `usb_update/cable-out-upload` | Upload | Pull the cable | Nothing is written | [Command tests] |
| `usb_update/power-lost-write` | Writing | The cable comes out, or the camera loses power | Unknown. The guide says not to do it | [Guide] |
| `usb_update/battery-low` | On battery power, under 80 % | Start the update | It stops before it does anything | [Command tests] |
| `usb_update/live-view` | The camera is in live view after a webcam session | Start the update | It stops before it does anything | [Guide], [command tests] |
| `usb_update/no-label` | A firmware without an EPM2Mod label, such as Olympus's | Start the update | It stops and says to update from the card | [Command tests] |
| `usb_update/wrong-version` | Written | The camera starts with another version | The command says so | [Command tests] |
| `usb_update/never-back` | Written | The camera does not come back | The command says how to get my Backlit LCD setting back | [Command tests] |
| `usb_update/backlit-lcd` | Written, and the same camera is back | The update ends | Backlit LCD is as I had it | [Command tests] |
| `usb_update/backlit-lcd-stopped` | Before the write, the camera still connected | The update stops | Backlit LCD is as I had it | [Command tests] |
| `usb_update/backlit-lcd-fails` | Written, and the same camera is back | Backlit LCD cannot be set back | The command says how to set it back | [Command tests] |
| `usb_update/other-camera` | Written | Another camera is connected in its place | That camera keeps its own Backlit LCD, and the command says how to set mine back | [Command tests] |
| `usb_update/program-dies-before` | Upload | The program on the computer dies | Nothing is written (from the code, not run) | [Command] |
| `usb_update/program-dies-write` | Writing | The program on the computer dies | Unknown | None |
| `usb_update/older-firmware` | An older EPM2Mod version that cannot write files to the card over USB | Start the update | The command switches the camera to Storage, puts the file on the card, and says what to press on the camera | [Command tests] |
| `usb_update/older-firmware-card` | An older EPM2Mod version that can write files to the card over USB | Start the update | The camera writes the file to its card, and the command says what to press on the camera | [Command tests] |
| `usb_update/settings-kept` | Written | The new version starts | Unknown | None |
| `usb_update/whole-update` | USB screen, MTP | The whole update on a real camera | The camera runs the new version (seen on the camera) | [Camera log], [tests] |

[command]: ../../../../docs/dev/commands-camera.md#camera-flash

[guide]: ../../../../docs/dev/usb-update.md

[tests]: ../test_usb_update.py

[command tests]: ../../component/test_camera_flash.py

[camera log]: ../../../../docs/camera-log/2026-12-25-webcam-17.md
