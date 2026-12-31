# Tethered shooting

Tethered shooting works on a Mac. Each photo transfers over the USB cable straight into a folder on your Mac. To view each photo as it arrives, point your editor at that folder.

<img src="../images/ui/tethered-shooting.png" width="320" alt="The Tethered shooting screen: Shooting, Connected to the camera, the folder, Copying: RAW only, 2 photos received, Take a photo, Stop tethering">

## Setup

Tethered shooting requires the webcam firmware on the camera. To install it, open EPM2Mod, select **Set up the webcam**, and follow step 3 of [Webcam setup](webcam.md#setup). While that camera is connected, **Tethered shooting** appears on EPM2Mod's first screen and in its menu.

## Every day

1. Turn the camera off, connect its USB cable to your Mac, and turn the camera back on. On the camera's USB screen, select **MTP** and press **OK**.
2. Open EPM2Mod and select **Tethered shooting**.
3. Select **Choose…** and pick a destination folder for the photos. To see each photo in your editor as it arrives, pick the folder your editor watches.
4. Under **Files to copy**, choose **JPEG and RAW**, **JPEG only**, or **RAW only**, then select **Start**.
5. Shoot with the camera's shutter button, or select **Take a photo**. Each photo appears in the folder about 4 seconds after you take it. You can compose on the camera's screen. If the screen is dark, press the shutter button halfway to light it.
6. To look at your photos on the camera, press the playback button. Press the shutter button halfway to continue shooting. See [Playback over USB](playback-over-usb.md).
7. When you are done, select **Stop tethering**.

EPM2Mod copies only photos you take after selecting **Start**. Photos already on the card stay there.

## View photos in Capture One

Each new photo appears in Capture One by itself. This setup is tested with Capture One 14.4 on a Mac, with RAW files.

1. In Capture One, select **File → New Session**.
2. Enter a name for the session.
3. Select **OK**.
4. In the **Library** tool, select the session's **Capture** folder.
   Keep it selected while you shoot because Capture One watches only the selected folder.
5. Select **Camera → Hot Folder Enabled**.
   Do not use **Select Hot Folder**, which is only for catalogs.
6. In EPM2Mod, choose that same **Capture** folder for the photo folder.
7. Select **Start**.

To open each new photo large, set **Camera → Auto Select New Capture → Immediately**.

## If something is wrong

| The screen says | Do this |
|---|---|
| Camera disconnected. | Reconnect the cable within the time shown and select **MTP** on the camera. Tethering resumes automatically, and once the connection returns, EPM2Mod copies any photos you took while disconnected. |
| Waiting for the camera. | Turn the camera off, connect the cable, turn the camera on, and select **MTP**. |
| Connected, but no files match your filter. | The camera is set to save only the file type you chose not to copy. Change **MENU → Shooting Menu 1 → Image quality** on the camera, or select **Stop tethering** and then **Change settings**. |

## Limits

- Tethered shooting works only on a Mac.
- The camera does not charge over USB, so start long sessions with a full battery.

For implementation details, see the [tethering notes](../../experiments/2026-12-13-tether-rebuild/DESIGN.md) and the [app menu design](../../experiments/2026-12-17-app-menu/DESIGN.md).
