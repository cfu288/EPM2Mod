# Screen over USB

With the cable in and USB mode MTP, the camera's screen goes dark by itself, so it uses less power and stays cooler.

"My time" is the Backlit LCD setting. With Hold, the screen stays lit.

```mermaid
flowchart TD
    lit["Lit<br/>no session, or tethering"]
    dark["Dark<br/>no session, or tethering"]
    webdark["Webcam: dark"]
    weblit["Webcam: lit"]
    update["Firmware update: lit"]
    lit -->|"My time passes"| dark
    dark -->|"A key, the Mac,<br/>or the cable out"| lit
    lit -->|"Webcam starts"| webdark
    dark -->|"Webcam starts"| webdark
    webdark -->|"A key, or the Mac"| weblit
    weblit -->|"My time passes,<br/>at most 60 s"| webdark
    webdark -->|"Webcam ends"| lit
    lit -->|"Update starts"| update
    dark -->|"Update starts"| update
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `screen_over_usb/time-passes` | Lit, no session | My time passes | The screen goes dark, and the backlight is off | [Firmware] |
| `screen_over_usb/hold` | Lit, no session, Backlit LCD on Hold | Wait | The screen stays lit | [Firmware] |
| `screen_over_usb/key` | Dark, no session | Press a key | The screen lights | [Firmware] |
| `screen_over_usb/webcam-starts` | Lit or dark | The webcam starts | The screen goes dark and stays dark, also after a photo | [Firmware] |
| `screen_over_usb/webcam-key` | Webcam, dark | Press a key | The screen lights for my time, at most 60 s, and goes dark again | [Firmware] |
| `screen_over_usb/webcam-movie-button` | Webcam, dark | The Mac starts the recording with the movie button | The screen stays dark | [Firmware] |
| `screen_over_usb/webcam-wake` | Webcam, dark | The Mac lights the screen | It goes dark again after my time | [Firmware] |
| `screen_over_usb/webcam-ends` | Webcam | The webcam ends | The screen lights | [Firmware] |
| `screen_over_usb/webcam-key-then-ends` | Webcam, lit after a key | The webcam ends | The screen stays lit | [Firmware] |
| `screen_over_usb/webcam-dies` | Webcam, dark | The program on the Mac dies | The screen stays dark until a key, the cable or the next session (from the code, not run) | [Firmware] |
| `screen_over_usb/tethering-starts` | Lit or dark | Tethering starts | The screen lights, and goes dark after my time | [Firmware] |
| `screen_over_usb/tethering-key` | Tethering, dark | Press a key | The screen lights | [Firmware] |
| `screen_over_usb/webcam-after-tethering` | Tethering | Tethering ends and the webcam starts, or the other way | Dark in the webcam session, lit when tethering starts | [Firmware] |
| `screen_over_usb/cable-out` | Dark | Pull the cable | The screen lights | [Firmware] |
| `screen_over_usb/update-starts` | Lit or dark | A firmware update starts | The screen is lit until the update ends | [Firmware] |
| `screen_over_usb/storage` | USB mode Storage | Wait | As Olympus has it | [Firmware] |
| `screen_over_usb/task-busy` | The camera cannot start the screen's task | Press a key | The camera tries again | [Firmware] |
| `screen_over_usb/task-taken` | The camera uses the task for something else | Wait | The screen is as Olympus has it | [Firmware] |
| `screen_over_usb/any-order` | Any | Keys, sessions, the cable and updates in any order | The camera does not freeze | [Tests] |
| `screen_over_usb/menu-open` | Webcam, dark | A menu opens on the camera | The screen lights | [Firmware] |
| `screen_over_usb/charge-only` | A USB charger or battery pack | Plug the cable in | Unknown | None |
| `screen_over_usb/sleep` | Dark, no session | The camera's Sleep time passes | Unknown | None |

[firmware]: ../../../../gen/usb-screen/scrn.s

[tests]: ../test_screen_over_usb.py
