# Screen over USB

When the camera is plugged into a computer, its screen dims after your Backlit LCD time, as it does when the camera is unplugged. This saves the battery, which does not charge over USB. It needs the EPM2Mod webcam firmware (Firmware screen 2027.02.25 or later).

## Set the time

Go to **MENU → SETUP → Custom Menu → D → Backlit LCD** and choose 8sec, 30sec or 1min.

<img src="../images/ui/backlit-lcd-list.png" width="320" alt="Custom Menu D with the Backlit LCD list: 8sec, 30sec, 1min, Hold">

## How it works

- **Connected in MTP:** the screen dims after your Backlit LCD time. Press a button to wake it.
- **After a webcam session:** the camera stays in live view, and its screen dims after the same time.
- **During a webcam session:** the webcam app controls the screen, and the timer stays off.
- **Connected in Storage:** nothing changes from the stock camera.
- **Backlit LCD set to Hold:** the screen never dims, plugged in or not.

With the menu bar app on a Mac, the screen goes dark during a webcam session. When no session holds the camera, it goes dark instead of dim. A button press lights it again. This part is not yet tested on the camera.

## Limits

- Only MTP mode dims the screen. In Storage mode it stays lit, as on the stock camera.
