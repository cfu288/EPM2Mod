# Screen over USB

When the camera is plugged into a computer, its screen dims after your Backlit LCD time, as it does when the camera is unplugged. This saves the battery, which does not charge over USB. It needs the EPM2Mod webcam firmware (Firmware screen 2027.02.25 or later).

## Set the time

Go to **MENU → SETUP → Custom Menu → D → Backlit LCD** and choose 8sec, 30sec or 1min.

<img src="../images/ui/backlit-lcd-list.png" width="320" alt="Custom Menu D with the Backlit LCD list: 8sec, 30sec, 1min, Hold">

## How it works

- **Connected in MTP:** the screen dims after your Backlit LCD time. Press a button to wake it.
- **After a webcam session:** the camera stays in live view, and its screen dims after the same time.
- **During a webcam session:** the timer stays off.
- **Connected in Storage:** nothing changes from the stock camera.
- **Backlit LCD set to Hold:** the screen never dims, plugged in or not.

From Firmware screen 2027.03.02 on, the camera switches the screen fully off by itself. It needs no app on the computer. In MTP the screen goes dark after your Backlit LCD time, and a button press lights it again. During a webcam session it stays dark, even when you press a button, and lights up when the session ends. To light it from the Mac, choose **Turn Camera Screen On** in the menu bar app. When you update the firmware over USB, the screen stays lit from the start of the update to its end. This part is not yet tested on the camera.

## Limits

- Only MTP mode dims the screen. In Storage mode it stays lit, as on the stock camera.
