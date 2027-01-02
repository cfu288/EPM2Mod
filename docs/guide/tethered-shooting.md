# Tethered shooting

Tethered shooting works on a Mac. Each photo transfers over the USB cable straight into a folder on your Mac. To view each photo as it arrives, point your editor at that folder.

<img src="../images/ui/tethered-shooting.png" width="320" alt="The EPM2Mod menu in the menu bar while tethering: Tethering: 12 photos copied, Webcam (Start Webcam, Picture Size, Mirror, Copy Stream Address), Tethering (Stop Tethering, Take Photo, Choose Folder, Files to Copy, Open Folder), Start at Login, Open EPM2Mod, Quit">

## Setup

Tethering and the webcam share one setup. It requires macOS 13 or later and EPM2Mod firmware on the camera. To set it up, open EPM2Mod, select **Set up webcam and tethering**, and follow the steps in [Webcam setup](webcam.md#setup).

On an older macOS, use the command line: [`epm2mod camera tether`](../reference/cli.md#epm2mod-camera-tether).

## Every day

1. Turn the camera off, connect its USB cable to your Mac, and turn the camera back on. On the camera's USB screen, select **MTP** and press **OK**.
2. If the webcam is running, close your video app. Tethering and the webcam can't use the camera at the same time.
3. Select the camera icon in the menu bar. Under **Files to Copy**, choose **JPEG and RAW**, **JPEG Only**, or **RAW Only**.
4. Select **Start Tethering**. The first time, choose the folder for your photos. To see each photo in your editor as it arrives, pick the folder your editor watches.
5. When the first line of the menu says **Tethering: connected**, shoot with the camera's shutter button, or select **Take Photo**. Each photo appears in the folder about 4 seconds after you take it, and the first line counts the photos copied. You can compose on the camera's screen. If the screen is dark, press the shutter button halfway to light it.
6. To look at your photos on the camera, press the playback button. Press the shutter button halfway to continue shooting. See [Check your photos on the camera](#check-your-photos-on-the-camera).
7. When you are done, select **Stop Tethering**.

EPM2Mod copies only photos you take after selecting **Start Tethering**. Photos already on the card stay there.

The next time, tethering uses the same folder and files. To change them, stop tethering, then select **Choose Folder** or **Files to Copy**. To see the photos in Finder, select **Open Folder**.

## Check your photos on the camera

During tethered shooting, you can check focus or develop a RAW file on the camera without unplugging the cable.

1. Press the playback button to view your newest photo.
2. Press **LEFT** or **RIGHT** to browse your photos, and press **INFO** to change what the screen shows with each photo.
3. To develop a RAW photo, press **OK**, select **RAW Data Edit**, and press **OK**.

   <img src="../images/ui/playback-raw-menu.png" width="320" alt="The menu of a RAW photo in playback with the cursor on RAW Data Edit">
4. Press the shutter button halfway to return to live view. Your next photo transfers to your computer as usual.

## View photos in Capture One

Each new photo appears in Capture One by itself. This setup is tested with Capture One 14.4 on a Mac, with RAW files.

1. In Capture One, select **File → New Session**.
2. Enter a name for the session.
3. Select **OK**.
4. In the **Library** tool, select the session's **Capture** folder.
   Keep it selected while you shoot because Capture One watches only the selected folder.
5. Select **Camera → Hot Folder Enabled**.
   Do not use **Select Hot Folder**, which is only for catalogs.
6. In the EPM2Mod menu in the menu bar, select **Choose Folder** and choose that same **Capture** folder.
7. Select **Start Tethering**.

To open each new photo large, set **Camera → Auto Select New Capture → Immediately**.

## If something is wrong

While the camera is disconnected, a small window shows the time left to reconnect (5 minutes). If tethering stops because of a problem, a window says why.

| The menu says | Do this |
|---|---|
| Tethering: camera disconnected | Reconnect the cable within the time shown and select **MTP** on the camera. Tethering resumes automatically, and once the connection returns, EPM2Mod copies any photos you took while disconnected. |
| Tethering: waiting for the camera | Turn the camera off, connect the cable, turn the camera on, and select **MTP**. |
| The camera saves JPEG only, and you copy RAW only (or the reverse) | Change **MENU → Shooting Menu 1 → Image quality** on the camera, or select **Stop Tethering** and change **Files to Copy**. |
| Close the menu on the camera, then try again | Close the menu or the playback screen on the camera, then select **Take Photo** again. |
| The folder "NAME" is gone | Select **Start Tethering** and choose a folder. The photos that were not copied are still on the camera's card. |
| The disk with the folder "NAME" is full | Free some space or choose another folder, then select **Start Tethering**. The photos that were not copied are still on the camera's card. |
| The camera's firmware has no tethering | Select **Open EPM2Mod** and install the firmware. |
| For the webcam: Stop Tethering, reopen the video app | A video app asked for the camera while you were tethering. To use the webcam, select **Stop Tethering**, then reopen the video app. |

## Limits

- Tethered shooting works only on a Mac.
- The camera does not charge over USB, so start long sessions with a full battery.
- Your computer cannot delete photos from the card while the camera is showing a photo or a menu. Return to live view first.
- If you delete a photo on the camera, your computer can still list it until you restart the camera.

For implementation details, see the [tethering notes](../../experiments/2026-12-13-tether-rebuild/DESIGN.md), the [menu bar design](../../experiments/2026-12-31-mac-tethering/DESIGN.md), and the [playback design](../../gen/playback-cable/PLAN.md).
