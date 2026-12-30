# Putting the camera back

After a test session, your camera has your settings and your shooting mode again, and the files of the tests are off its card. `epm2mod camera restore` does
the same for the settings of a camera that a session left changed.

```mermaid
flowchart TD
    mine["The camera as I left it"]
    session["A test session<br/>my settings are in a file"]
    case["A case runs<br/>its settings, its files"]
    lost["The link is lost"]
    reset["Full reset<br/>the camera restarts<br/>my settings go back"]
    left["Not put back<br/>the session names<br/>what is left"]
    mine -->|"Start"| session
    session -->|"Next case"| case
    case -->|"The case ends"| session
    session -->|"End, or Ctrl-C"| mine
    case -->|"Ctrl-C"| mine
    case -->|"Something is<br/>not as it was"| reset
    reset -->|"All is back"| session
    reset -->|"Not all is back"| left
    case -->|"Cable out"| lost
    lost -->|"The same camera<br/>is back"| session
    lost -->|"No camera, or<br/>another one"| left
    left -->|"camera restore"| mine
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `put_back/session-end` | A session changed settings and the shooting mode | The session ends | My settings, my Mysets and my shooting mode are back | [Tests] |
| `put_back/usb-mode` | The camera was in USB mode Storage | The session ends | It is in that mode again. With USB Mode on Auto, the camera asks at the next plug-in | [Session tests] |
| `put_back/menu-place` | A session moved the cursor of the menu | The session ends | The menu opens where I left it | [Signal tests] |
| `put_back/file-of-a-test` | A test left its file on the card | The session ends | The file is gone | [Tests], [session tests] |
| `put_back/same-name` | My card has a photo with the name that the camera gives the next one, in another folder | A case takes that photo | Only the photo of the case goes. Mine stays | [Session tests] |
| `put_back/not-sure` | A test runs | I take a photo, or change the card | No new file is removed, the case fails and names them, and the next case runs. The session fails and names them at its end | [Session tests] |
| `put_back/webcam-movies` | A webcam test ran | The session ends | It names the empty movies that stay on the card until the webcam starts again after the next plug-in | [Session tests] |
| `put_back/ctrl-c` | A case runs | Ctrl-C, also twice | The same as at the session's end | [Session tests], [signal tests] |
| `put_back/link-lost` | A case changed settings | The link is lost, and the same camera comes back | The settings from before the session are back before the next case | [Session tests] |
| `put_back/other-camera` | The link is lost, or a program had it | Another camera comes back | Nothing is written on it, and the session stops | [Session tests] |
| `put_back/session-killed` | An earlier session was killed and left a setting, its script or the menu at another place | A new session starts | It stops, and names what is left and the command that puts the settings back. It only names new photos, because they may be mine | [Session tests] |
| `put_back/reset` | A case left the camera changed | Its end finds that | The case failed. The camera restarts, my settings go back, and the next case runs | [Session tests] |
| `put_back/fails` | A full reset ran | A setting, the shooting mode or the menu is still not as it was | No other case runs, the session names what is left, and its passes do not count | [Session tests] |
| `put_back/restore-command` | The camera has other settings than the snapshot | `epm2mod camera restore FILE` | The settings, the shooting mode and the Mysets of the snapshot are back, also after a power-off | [Restore tests] |

What the suite cannot know:

- Whose a new file is, when a photo of a test failed and exactly one other photo is new. It keeps a copy and names the photo.
- That the card is another one, when the first card was empty or the new one has all of its file names.
- That another camera is plugged in while a test's own webcam command starts.
- That a second session runs. Run one session at a time.
- Which image the camera runs. It knows the build's label and records the sha256 that you give.

[tests]: ../test_put_back.py

[session tests]: ../../component/test_put_back_faults.py

[signal tests]: ../../component/test_camera_env.py

[restore tests]: ../../integration/test_camera_restore.py
