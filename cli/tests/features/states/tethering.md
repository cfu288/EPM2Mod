# Tethering

Each photo goes over the USB cable into a folder on your Mac as you take it, so you can look at it on a large screen.

```mermaid
flowchart TD
    setup["Set-up<br/>folder and file types"]
    wait["Waiting for the camera"]
    run["Connected<br/>new photos land in the folder"]
    lost["Camera disconnected<br/>300 s to come back"]
    ended["Ended"]
    setup -->|"Start"| wait
    wait -->|"Camera in MTP"| run
    run -->|"Cable out, or<br/>camera off"| lost
    lost -->|"Cable in, MTP"| run
    lost -->|"Time is up, Stop tethering,<br/>or the link fails<br/>again and again"| ended
    run -->|"Stop tethering, too hot,<br/>cable out while the Mac<br/>takes a photo"| ended
    wait -->|"Stop tethering"| ended
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `tethering/offered` | On a Mac, a camera with the webcam firmware in MTP, webcam not running | Open EPM2Mod | It offers tethered shooting | [Guide] |
| `tethering/not-offered` | On a Mac, no such camera, or the webcam is running | Open EPM2Mod | It does not offer tethered shooting | [Code], [mode tests] |
| `tethering/waiting` | Set-up | Start with no camera | It waits for the camera and says what to do | [Guide], [tests] |
| `tethering/stop-while-waiting` | Waiting for the camera | Stop tethering | It ends | [Tests] |
| `tethering/photo` | Connected | Take a photo with the shutter button | It lands in my folder, whole and once | [Guide], [camera test] |
| `tethering/photo-from-mac` | Connected, camera in live view | Take a photo in the app | It lands in my folder | [Guide], [tests] |
| `tethering/old-photos` | Photos on the card | Start | They are not copied | [Guide], [tests] |
| `tethering/file-type` | Connected, RAW only | Take a photo as RAW and JPEG | Only the RAW lands | [Guide], [tests] |
| `tethering/no-matching-file` | Connected, RAW only | Take a photo as JPEG | Nothing lands, and the app says why | [Guide] |
| `tethering/same-name` | Another file of that name is in the folder | Take a photo | The file in the folder stays, and the photo gets another name | [Tests] |
| `tethering/same-photo` | The same photo is in the folder already | The photo comes again | The folder has it once, and no second file (from the code, not run) | [Code] |
| `tethering/part-of-a-file` | Connected | A photo does not arrive whole | It does not land in the folder | [Tests] |
| `tethering/burst` | Connected | Take many photos in a row | The app asks for new photos only when the card is idle | [Design], [tests] |
| `tethering/menu-open` | Connected | Open a menu or playback on the camera, then take a photo in the app | No photo, as the camera is not in live view. Tethering goes on | [Tests] |
| `tethering/movie` | Connected | Record a movie with the movie button | Unknown | None |
| `tethering/art-bkt` | Connected, ART BKT On | Take a photo | Unknown | None |
| `tethering/myset` | Connected | Press Fn with a Myset | Unknown | None |
| `tethering/on-off` | Connected | Press ON/OFF on the camera | The camera stays on and still takes photos | [Firmware], [camera test] |
| `tethering/cable-out` | Connected, no photo from the Mac under way | Pull the cable, take a photo, plug the cable in | The photo lands once | [Guide], [tests] |
| `tethering/cable-out-in-shot` | The Mac takes a photo | The cable comes out | Tethering ends and says to check the card. The Mac does not take the photo again | [Tests] |
| `tethering/stop-while-away` | Camera disconnected | Stop tethering | It ends | [Tests] |
| `tethering/other-camera` | Camera disconnected | Plug in another camera | It is not taken for the first one | [Tests] |
| `tethering/never-back` | Camera disconnected | 300 s pass | Tethering ends and says so | [Tests] |
| `tethering/link-fails-often` | Connected | The link fails more than five times in a row | Tethering ends and says so | [Tests] |
| `tethering/stop` | Connected | Stop tethering | Tethering ends. EPM2Mod changed neither the image quality nor Debug Log | [Code] |
| `tethering/stop-command` | `camera tether` with RAW and JPEG or Debug Log chosen for the run | Stop tethering | My image quality and Debug Log setting come back | [Tests] |
| `tethering/program-dies` | `camera tether` with RAW and JPEG or Debug Log chosen for the run | The program on the Mac dies | My settings come back at its next start, also when that is the webcam | [Tests], [webcam tests] |
| `tethering/page-reload` | Connected | Reload the page | It shows the run that is still going | [Page tests] |
| `tethering/too-hot` | Connected | The camera gets too hot | Tethering ends before the camera switches itself off | [Tests] |
| `tethering/card-full` | Connected | The card is full | Unknown | None |
| `tethering/folder-gone` | Connected | The Mac cannot write the photo, as when its disk is full | Tethering ends, and names the photo that is only on the card | [Tests] |
| `tethering/battery-empty` | Connected | The battery gets empty | As with the cable out (from the code, not run) | [Design] |
| `tethering/mac-sleeps` | Connected | The Mac sleeps, then wakes | Unknown | None |
| `tethering/video-app` | Connected | A video app opens the webcam | Tethering keeps the camera, and the webcam does not start | [App tests] |

[firmware]: ../../../../gen/usb-onoff/onoff.s

[design]: ../../../../experiments/2026-12-13-tether-rebuild/DESIGN.md

[guide]: ../../../../docs/guide/tethered-shooting.md

[page tests]: ../../../../web/apps/local/src/tetherFlow.test.ts

[tests]: ../../component/test_camtether.py

[camera test]: ../test_tethering.py

[app tests]: ../../integration/test_webcam_app.py

[webcam tests]: ../../component/test_cammovie.py

[mode tests]: ../../../../web/apps/local/src/mode.test.ts

[code]: ../../../src/epm2mod/camtether.py
