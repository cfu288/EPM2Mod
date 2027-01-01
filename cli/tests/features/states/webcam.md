# Webcam

The camera's live view is a webcam on a Mac over the USB cable, so you can use your own lenses in video apps. It starts
when a video app opens it, and stops after the app closes.

```mermaid
flowchart TD
    none["No camera connected"]
    ready["Stopped<br/>camera on its USB screen"]
    live["Live"]
    wait["Waiting for the camera<br/>the menu says<br/>No camera connected"]
    photo["Paused<br/>the camera saves a photo"]
    held["Held<br/>stopped, video app still open"]
    problem["A problem in the menu<br/>battery, firmware, address"]
    none -->|"Cable in, MTP"| ready
    ready -->|"Video app opens,<br/>or Start Webcam"| live
    live -->|"10 s after the<br/>video app closes"| ready
    live -->|"Photo"| photo
    photo -->|"About 5 s"| live
    live -->|"Stop Webcam, or<br/>too hot"| held
    held -->|"Start Webcam"| live
    live ---->|"Cable out, or<br/>camera off"| wait
    wait -->|"Camera<br/>is back"| live
    wait -->|"Stop Webcam, or 10 s after<br/>the video app closes"| none
    ready -->|"The camera cannot start"| problem
    problem -->|"Fixed, then Start Webcam"| live
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `webcam/offered` | A released version, on a Mac | Open EPM2Mod | It offers the webcam | [Guide] |
| `webcam/video-app-opens` | Stopped, camera in MTP | A video app opens the webcam | The picture comes by itself | [Guide] |
| `webcam/start-from-shot-screen` | The camera shows the review of a photo | Start Webcam | The Mac presses the key that leaves it, and the webcam starts | [Start tests] |
| `webcam/start-while-focusing` | The camera focuses | Start Webcam | The Mac releases the shutter key, and the webcam starts (from the code, not run) | [Code] |
| `webcam/picture` | Live, Full HD chosen in Picture Size | Wait | Full HD at 30 frames a second, without a gap over half a second and with little delay | [Guide], [tests] |
| `webcam/long-session` | Live | An hour and more passes | The picture goes on until the camera's heat stays level | [Tests] |
| `webcam/smaller-size` | Stopped, HD or Small chosen in Picture Size | Start Webcam | The picture has that size | [Guide], [app tests] |
| `webcam/every-frame` | Live | Wait | The Mac gets each frame once and whole | [Rebuild notes], [tests] |
| `webcam/card-untouched` | Live | Wait | Nothing goes to the card | [Guide], [tests] |
| `webcam/empty-movie-removed` | A session left an empty movie file on the card, and the camera was connected again since | Start Webcam | The empty file leaves the card. A movie of mine with that name stays | [Start tests] |
| `webcam/app-closes` | Live | The last video app closes | The webcam stops after 10 s, and the camera's settings come back | [Guide] |
| `webcam/app-switch` | Live | Change to another video app within 10 s | The picture goes on | [App tests] |
| `webcam/stop` | Live | Stop Webcam | The camera ends its recording and gets its settings back | [Guide] |
| `webcam/stop-with-app-open` | Live, a video app open | Stop Webcam | It stays stopped until the video app is opened again or I select Start | [Guide], [menu bar design] |
| `webcam/stop-while-starting` | Starting | Stop Webcam | The start is given up | [Menu bar design] |
| `webcam/photo` | Live | Take a photo | The picture stops and comes back by itself. How long that takes is measured (about 5 s), and no test judges it | [Guide], [tests] |
| `webcam/photo-lands` | Live, a folder for the photos | Take a photo from the Mac | The photo is in my folder, whole and once | [Tests] |
| `webcam/cable-out` | Live | Pull the cable, then plug it in again | The webcam waits, and the picture comes back by itself | [App tests] |
| `webcam/cable-out-menu` | Live | Pull the cable | The menu says No camera connected | [Menu checks] |
| `webcam/camera-off` | Live | Switch the camera off and on | The picture comes back by itself | [Tests] |
| `webcam/app-closes-while-waiting` | The webcam waits for the camera | The last video app closes, or Stop Webcam | The webcam stops, after 10 s for the video app (from the code, not run) | [Webcam code] |
| `webcam/no-camera` | No camera connected | Open a video app | No picture. The menu says what to do | [Guide], [app tests] |
| `webcam/storage-mode` | Camera in Storage | Open a video app | The menu says No camera connected | [Guide] |
| `webcam/wrong-firmware` | Camera without the webcam firmware | Start Webcam | The menu asks for the webcam firmware, and nothing on the camera changes | [Guide], [start tests] |
| `webcam/no-card` | No card in the camera, or one that the camera cannot use | Start Webcam | The webcam says so and does not start | [Start tests] |
| `webcam/card-full` | The card is full or locked | Start Webcam | When the camera reports the card as not ready, the webcam says so and presses no button (from the code, not run). What the camera reports for a full card is unknown | [Code] |
| `webcam/battery-low-start` | Low battery | Start Webcam | The menu says so, and the webcam does not start | [Guide], [start tests] |
| `webcam/battery-empty` | Live | The battery gets empty | The camera switches off, and the menu says No camera connected (from the code, not run) | [Menu bar design] |
| `webcam/warm` | Live | The camera gets warm | The menu says so, and the picture goes on | [Guide] |
| `webcam/too-hot` | Live | The camera gets too hot | The webcam ends the session before the camera switches itself off | [Guide] |
| `webcam/no-live-view` | The camera shows a screen that is not for shooting, such as a menu | Start Webcam | The webcam says so and presses no button | [Start tests] |
| `webcam/no-recording` | The camera does not start to record | Start Webcam | The webcam says what to change on the camera | [Start tests] |
| `webcam/movie-button-function` | The movie button has another function | Start Webcam, then Stop Webcam | The webcam works, and the button's function is as before | [Tests] |
| `webcam/motion-jpeg` | Movie quality Motion JPEG | Start Webcam, then Stop Webcam | The webcam works, and the quality is as before | [Tests] |
| `webcam/myset-on` | A Myset is on in the camera | Start Webcam, then Stop Webcam | Unknown | None |
| `webcam/interval-waits` | Time Lapse Settings On in the camera | Start Webcam | Unknown | None |
| `webcam/no-movie-scene` | Camera in Panorama, 3D Photo or e-Portrait | Start Webcam | The webcam says to choose P (from the code, not run) | [Code] |
| `webcam/art-scn-mode` | Camera in ART, iAUTO or another scene | Start Webcam, then Stop Webcam | Unknown | None |
| `webcam/normal-movie` | Camera connected, webcam stopped | Record a movie with the movie button | The movie is saved whole on the card | [Tests] |
| `webcam/program-dies` | Live | The program on the Mac dies | My settings come back at its next start. They never go to another camera | [Start tests] |
| `webcam/quit` | Live | Quit in the menu | No video app has a picture until the menu bar app runs again | [Guide] |
| `webcam/mac-sleeps` | Live | The Mac sleeps, then wakes | Unknown. Not tested | [Menu bar design] |
| `webcam/address-in-use` | Another program has the webcam's address | Start Webcam | The menu says so | [Guide] |
| `webcam/size-in-session` | Live | Picture Size | It cannot be changed until the webcam stops | [Guide] |
| `webcam/mirror` | Live | Mirror | The picture is flipped at once | [Guide] |

For a video app that opens while you tether, see the [tethering chart].

[code]: ../../../src/epm2mod/cammovie.py

[guide]: ../../../../docs/guide/webcam.md

[menu checks]: ../../../../release/mac/camera-extension/checks/menubar/main.swift

[menu bar design]: ../../../../experiments/2026-12-16-menubar/DESIGN.md

[rebuild notes]: ../../../../experiments/2026-12-13-webcam-rebuild/DESIGN.md

[tests]: ../test_webcam.py

[tethering chart]: tethering.md

[start tests]: ../../component/test_cammovie.py

[app tests]: ../../integration/test_webcam_app.py

[webcam code]: ../../../src/epm2mod/camwebcam.py
