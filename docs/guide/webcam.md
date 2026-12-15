# Webcam

The webcam streams your camera's live view to OBS Studio on a Mac over USB, so you can record or stream using your own lenses. It outputs 1920 × 1080 video at 30 frames per second, and nothing is saved to the memory card.

## Setup

1. Install EPM2Mod on the camera using the installer ([install steps](../../README.md#install)).
2. Install OBS Studio on your Mac (free at [obsproject.com](https://obsproject.com)).

## Usage

1. Open EPM2Mod on your Mac and select **Use the camera as a webcam**.
2. Turn the camera off. Connect its USB cable directly to the Mac, not through a hub or dock. Turn the camera on.
3. On the camera's USB screen, select **MTP** and press **OK**.
4. On the page, choose a picture size and select **Start**.
5. In OBS, select **+** under **Sources**, choose **Media Source**, and select **OK**. Uncheck **Local File**. Paste the Media Source address from the page into **Input** and select **OK**.
6. When you finish, select **Stop** on the page, then unplug the camera.

<img src="../images/ui/webcam-start.png" width="480" alt="The Webcam page: step 1 plugs the camera in, step 2 has the picture sizes and Start">

If the page says the camera needs different firmware, compare the date on the page with **MENU → SETUP → wrench tab → Firmware** on the camera.

## Limits

- The webcam works only on a Mac.
- The camera does not charge over USB, so start long sessions with a full battery.
- The camera's screen stays dark while the webcam is running. Selecting **Stop** turns the screen back on and restores the camera's settings.
- The video has no sound. Use the Mac's microphone in OBS.
- A photo taken during a webcam session pauses the picture for about 5 seconds. The camera ends the session's recording and saves the photo first.

For implementation details, see the [webcam notes](../../experiments/2026-12-13-webcam-rebuild/DESIGN.md).
