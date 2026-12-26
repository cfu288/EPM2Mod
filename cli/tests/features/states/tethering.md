# Tethering

Each photo goes over the USB cable into a folder on your Mac as you take it, so you can look at it on a large screen.

```mermaid
flowchart TD
    setup["Set-up<br/>folder and file types"]
    wait["Waiting for the camera"]
    run["Connected<br/>new photos land in the folder"]
    lost["Camera disconnected<br/>300 s to come back"]
    ended["Ended<br/>my settings are back"]
    setup -->|"Start"| wait
    wait -->|"Camera in MTP"| run
    run -->|"Cable out, or<br/>camera off"| lost
    lost -->|"Cable in, MTP"| run
    lost -->|"Time is up"| ended
    run -->|"Stop tethering,<br/>or the camera is too hot"| ended
    wait -->|"Stop tethering"| ended
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `tethering/offered` | A released version | Open EPM2Mod | It offers tethered shooting | [Guide] |
| `tethering/waiting` | Set-up | Start with no camera | It waits for the camera and says what to do | [Guide] |
| `tethering/stop-while-waiting` | Waiting for the camera | Stop tethering | It ends | [Tests] |
| `tethering/photo` | Connected | Take a photo with the shutter button | It lands in my folder, whole and once | [Guide] |
| `tethering/photo-from-mac` | Connected | Take a photo in the app | It lands in my folder | [Guide] |
| `tethering/old-photos` | Photos on the card | Start | They are not copied | [Guide] |
| `tethering/file-type` | Connected, RAW only | Take a photo as RAW and JPEG | Only the RAW lands | [Guide] |
| `tethering/no-matching-file` | Connected, RAW only | Take a photo as JPEG | Nothing lands, and the app says why | [Guide] |
| `tethering/same-name` | A file of that name is in the folder | Take a photo | The file in the folder stays, and the photo gets another name | [Tests] |
| `tethering/part-of-a-file` | Connected | A photo does not arrive whole | It does not land in the folder | [Tests] |
| `tethering/burst` | Connected | Take many photos in a row | The app asks for new photos only when the card is idle | [Design] |
| `tethering/menu-open` | Connected | Open a menu or playback on the camera, then take a photo in the app | No photo, as the camera is not in live view | [Tests] |
| `tethering/movie` | Connected | Record a movie with the movie button | Unknown | None |
| `tethering/art-bkt` | Connected, ART BKT On | Take a photo | Unknown | None |
| `tethering/myset` | Connected | Press Fn with a Myset | Unknown | None |
| `tethering/cable-out` | Connected | Pull the cable, take a photo, plug the cable in | The photo lands once | [Guide] |
| `tethering/other-camera` | Camera disconnected | Plug in another camera | It is not taken for the first one | [Tests] |
| `tethering/never-back` | Camera disconnected | 300 s pass | Tethering ends and says so | [Guide] |
| `tethering/stop` | Connected | Stop tethering | My image quality and Debug Log setting come back | [Tests] |
| `tethering/program-dies` | Connected | The program on the Mac dies | My settings come back at its next start, also when that is the webcam | [Tests] |
| `tethering/page-reload` | Connected | Reload the page | It shows the run that is still going | [Page tests] |
| `tethering/too-hot` | Connected | The camera gets too hot | Tethering ends before the camera switches itself off | [Tests] |
| `tethering/card-full` | Connected | The card is full | Unknown | None |
| `tethering/folder-gone` | Connected | The Mac's disk is full, or the folder is gone | Unknown | None |
| `tethering/battery-empty` | Connected | The battery gets empty | As with the cable out (from the code, not run) | [Design] |
| `tethering/mac-sleeps` | Connected | The Mac sleeps, then wakes | Unknown | None |
| `tethering/video-app` | Connected | A video app opens the webcam | Tethering keeps the camera, and the webcam does not start | [Tests] |

[design]: ../../../../experiments/2026-12-13-tether-rebuild/DESIGN.md

[guide]: ../../../../docs/guide/tethered-shooting.md

[page tests]: ../../../../web/apps/local/src/tetherFlow.test.ts

[tests]: ../test_tethering.py
