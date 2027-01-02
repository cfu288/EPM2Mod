# Webcam

The webcam works on a Mac. It streams your camera's live view to the Mac over USB, letting you use your own lenses in video apps. It outputs 1920 × 1080 video at 30 frames per second and saves nothing to the memory card. Once set up, it runs from the menu bar, so you do not need to open EPM2Mod to use it.

<img src="../images/ui/webcam-menu.png" width="320" alt="The EPM2Mod menu in the menu bar: a small live picture, Webcam live, Camera about 31 °C, Webcam (Stop Webcam, Picture Size, Mirror, Copy Stream Address), Tethering (Start Tethering, Take Photo, Choose Folder, Files to Copy, Open Folder), Start at Login, Open EPM2Mod, Quit">

## Setup

You only need to set up the webcam and [tethering](tethered-shooting.md) once. The setup requires macOS 13 or later and EPM2Mod firmware on the camera.

1. Drag EPM2Mod into your Applications folder, then open it from there.
2. Select **Set up webcam and tethering**.
3. **Connect the camera:** turn the camera off, connect its USB cable to your Mac, and turn the camera back on. On the camera's USB screen, select **MTP** and press **OK**. Then select **Check the camera**.
   - If your Mac asks to let **EPM2Mod Camera Helper** access files on a removable volume, select **Allow**. EPM2Mod uses this helper to reach the camera over USB.
   - If the camera needs the webcam firmware, select **Install the firmware first** and follow the installer. The final screen returns you to setup. To check the camera's firmware version, go to **MENU → SETUP → wrench tab → Firmware**.
4. **Turn on the menu bar app:** select **Turn on the menu bar app**. A camera icon appears in the menu bar and reappears each time you log in.
5. **Allow the camera on this Mac:** select **Allow the camera**. Your Mac prompts you once to allow the camera:
   - macOS 15 or later: select **Open System Settings**. Under **Login Items & Extensions**, select ⓘ next to **Camera Extensions**, turn on **EPM2Mod**, enter your password or use Touch ID, and select **Done**.
   - macOS 13 and 14: select **Open System Settings**. Under **Security**, find "System software from application EPM2Mod was blocked" and select **Allow**.

## Every day

1. Turn the camera off, connect its USB cable to your Mac, and turn the camera back on.
2. On the camera's USB screen, press up or down on the arrow pad to select **MTP**, then press **OK**.
3. In your video app, select **EPM2Mod E-PM2** as the camera. The webcam starts automatically, and the picture takes about 10 seconds to appear. If you are tethering, select **Stop Tethering** in the menu bar first.
   - Zoom: select the arrow next to **Start Video**, then select **EPM2Mod E-PM2**.
   - Meet: select it from Meet's camera list.
   - FaceTime: select it from the **Video** menu at the top of the screen.

   If EPM2Mod E-PM2 does not appear in the list, quit and reopen the video app (for Meet, reload the tab). If it is in the list but the app shows no picture after 30 seconds, restart the Mac. An EPM2Mod update can cause this.
4. When you close the video app, the webcam stops automatically after 10 seconds. The camera shows live view again with your own settings. You can then press the playback button to look at your photos on the camera and leave the cable in. See [Check your photos on the camera](tethered-shooting.md#check-your-photos-on-the-camera).

If the camera's screen is dark, press the shutter button halfway to light it.

## The menu

Select the camera icon in the menu bar:

- **The picture**: while the webcam is live, a small live picture appears at the top of the menu. It is visible only while the menu is open, and opening the menu never starts the camera.
- **The first line** shows the status: **Webcam live**, **Webcam live: camera is warm**, **Camera connected** (webcam not running), **No camera connected**, the state of tethering, or a short description of a problem. While the webcam is running, a gray line below it shows the camera's approximate temperature, updated about once a minute. When something needs fixing, another gray line tells you what to do.
- **Webcam**:
  - **Start Webcam** and **Stop Webcam**: start the webcam without a video app (for OBS), or stop it while a video app remains open. After you stop it, the webcam starts again the next time you open a video app.
  - **Picture Size**: choose Full HD, HD, or Small for the stream address, for example, if the picture stutters in OBS. Zoom, Meet, and FaceTime always get Full HD. Before changing this setting, stop the webcam.
  - **Mirror**: flips the image left to right in every app, like a mirror. You can toggle it during a call.
  - **Copy Stream Address**: copies the stream address for use in a streaming app.
- **Tethering**: copies each photo you take to your Mac. See [Tethered shooting](tethered-shooting.md).
- **Start at Login**: when checked, the icon reappears every time you log in.
- **Open EPM2Mod**: opens EPM2Mod for firmware, film simulations, or help.
- **Quit**: removes the icon until you log in again. Video apps do not receive a picture while the menu bar app is quit.

For OBS, select **Start Webcam** in the menu, then add a **Media Source** with **Local File** unchecked, and paste the stream address (`http://127.0.0.1:8484/stream.mjpg`) as its **Input**. If OBS shows a black screen after 10 seconds, add a **Browser** source with `http://127.0.0.1:8484/` as its **URL** instead.

## Remove the webcam and tethering

Open EPM2Mod and select **Remove webcam and tethering** on the first screen. The menu bar icon disappears, and EPM2Mod E-PM2 disappears from your video apps once you quit and reopen each app.

## Remove EPM2Mod from your Mac

To remove EPM2Mod and every file it keeps on your Mac:

1. Open EPM2Mod and select **Remove webcam and tethering** on the first screen. Then close the EPM2Mod tab in your browser.
2. Move EPM2Mod from Applications to the Trash.
3. In Finder, choose **Go → Go to Folder**, enter `~/Library/Application Support/EPM2Mod`, and move that folder to the Trash. It holds the files EPM2Mod downloaded and the webcam's reports.
4. Choose **Go → Go to Folder** again and enter `~/Library/LaunchAgents`. If it holds `org.epm2mod.ptp-agent.plist`, move that file to the Trash too, so the camera helper does not start when you log in.
5. Log out and log back in, so no part of EPM2Mod keeps running.

## If something is wrong

| The menu says | Do this |
|---|---|
| No camera connected | The camera is not connected, is not in MTP mode, or has a dead battery. Turn the camera off, plug in the cable, turn it back on, and choose MTP. If the USB screen does not appear, set **MENU → SETUP → gears tab → U → USB Mode → Auto**. If your menu has no Custom Menu, first set **MENU → SETUP → wrench tab → Menu Display → Custom Menu → On**. If you selected Storage by mistake, unplug the cable and plug it back in while the camera is off. |
| Your Mac hides the camera from EPM2Mod | Open **System Settings → Privacy & Security → Files & Folders** and turn on **Removable Volumes** for **EPM2Mod Camera Helper**. If it is not in the list, turn the camera off, plug the cable in again, turn the camera on, and choose MTP. When your Mac asks about a removable volume, select **Allow**. |
| Camera battery is low | The camera does not charge over USB. Remove the battery, charge it in the camera's charger, reinsert it, and select **Start Webcam**. |
| Webcam live: camera is warm | The webcam stays running. To let the camera cool down, select **Stop Webcam**. |
| Camera is too hot | EPM2Mod stopped the webcam before the camera could shut itself off. Let the camera cool down, then select **Start Webcam**. |
| Webcam firmware required | **Start Webcam** is unavailable. Select **Open EPM2Mod**, choose **Set up webcam and tethering**, and follow **Install the firmware first**. |
| Webcam address in use | Another program is using the webcam's address. Quit that program, then select **Start Webcam**. |

If your Mac rejected this copy of EPM2Mod during setup, get a new copy. Close EPM2Mod and move every EPM2Mod file in Downloads to the Trash. Then download EPM2Mod again and drag it to Applications to replace the old copy.

## Limits

- The webcam only works on a Mac running macOS 13 or later.
- The webcam and tethering can't use the camera at the same time.
- The camera does not charge over USB, so start long sessions with a full battery.
- The video feed has no audio. Select your Mac's microphone in your video app.
- Taking a photo during a webcam session pauses the video for about 5 seconds while the camera saves the image.

For implementation details, see the [menu bar design](../../experiments/2026-12-16-menubar/DESIGN.md) and the [webcam notes](../../experiments/2026-12-13-webcam-rebuild/DESIGN.md).
