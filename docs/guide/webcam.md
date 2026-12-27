# Webcam

The webcam works on a Mac. It streams your camera's live view to the Mac over USB, letting you use your own lenses in video apps. It outputs 1920 × 1080 video at 30 frames per second and saves nothing to the memory card. Once set up, it runs from the menu bar, so you do not need to open EPM2Mod to use it.

<img src="../images/ui/webcam-menu.png" width="320" alt="The webcam's menu in the menu bar: a small live picture, Live, Camera about 31 °C, Stop, Picture Size, Mirror, Start at Login, Copy Stream Address, Open EPM2Mod…, Quit">

## Setup

You only need to set up the webcam once. It requires macOS 13 or later and EPM2Mod firmware on the camera.

1. Drag EPM2Mod into your Applications folder, then open it from there.
2. Select **Set up the webcam**.
3. **Connect the camera:** turn the camera off, connect its USB cable to your Mac, and turn the camera back on. On the camera's USB screen, select **MTP** and press **OK**. Then select **Check the camera**.
   - If the camera needs the webcam firmware, select **Install the firmware first** and follow the installer. The final screen returns you to setup. To check the camera's firmware version, go to **MENU → SETUP → wrench tab → Firmware**.
4. **Allow the camera on this Mac:** select **Allow the camera**. Your Mac will prompt you once to allow the camera:
   - macOS 15 or later: select **Open System Settings**. Under **Login Items & Extensions**, select ⓘ next to **Camera Extensions**, turn on **EPM2Mod**, enter your password or use Touch ID, and select **Done**.
   - macOS 13 and 14: select **Open System Settings**. Under **Security**, find "System software from application EPM2Mod was blocked" and select **Allow**.
5. **Turn on the menu bar app:** select **Turn on the menu bar app**. A camera icon appears in the menu bar and reappears each time you log in.

## Every day

1. Turn the camera off, connect its USB cable to your Mac, and turn the camera back on.
2. On the camera's USB screen, press up or down on the arrow pad to select **MTP**, then press **OK**.
3. In your video app, select **EPM2Mod E-PM2** as the camera. The webcam starts automatically.
   - Zoom: select the arrow next to **Start Video**, then select **EPM2Mod E-PM2**.
   - Meet: choose it from Meet's camera list.
   - FaceTime: choose it from the **Video** menu at the top of the screen.

   If EPM2Mod E-PM2 does not appear in the list, quit and reopen the video app (for Meet, reload the tab). If it is in the list but the app shows no picture after about 10 seconds, restart the Mac. An update of EPM2Mod can cause this.
4. When you close the video app, the webcam stops automatically after 10 seconds. The camera's screen and settings return, and you can unplug the cable.

While the camera is connected in MTP mode, its screen goes dark after your Backlit LCD time. To light it again, press the shutter button halfway. During a webcam session the screen stays dark, and a button press lights it for that time. You can set the time in **MENU → SETUP → gears tab → D → Backlit LCD**.

## The menu

Select the camera icon in the menu bar:

- **The picture**: while the webcam is live, a small live picture appears at the top of the menu. It is visible only while the menu is open, and opening the menu never starts the camera.
- **The first line** shows the webcam's status: **Live**, **Stopped**, **No camera connected**, or a short description of a problem. While the webcam is running, a gray line below it shows the camera's approximate temperature, updated about once a minute. The next gray line tells you what to do.
- **Start** and **Stop**: start the webcam without a video app (for OBS), or stop it while a video app remains open. After you stop it, the webcam starts again the next time you open a video app.
- **Picture Size**: choose Full HD, HD, or Small for the stream address, for example if the picture stutters in OBS. Zoom, Meet, and FaceTime always get Full HD. Stop the webcam before changing this setting.
- **Mirror**: flips the image left to right in every app, like a mirror. You can toggle it during a call.
- **Start at Login**: when checked, the icon reappears every time you log in.
- **Copy Stream Address**: copies the stream address for use in a streaming app.
- **Open EPM2Mod…**: opens EPM2Mod for firmware, film simulations, or help.
- **Quit**: removes the icon until you log in again. Video apps will not receive a picture while it is quit.

For OBS, select **Start** in the menu, then add a **Media Source** with **Local File** unchecked, and paste the stream address (`http://127.0.0.1:8484/stream.mjpg`) as its **Input**. If OBS shows a black screen after 10 seconds, add a **Browser** source with `http://127.0.0.1:8484/` as its **URL** instead.

## Remove the webcam

Open EPM2Mod and select **Remove the webcam** on the first screen. The menu bar icon disappears, and EPM2Mod E-PM2 is removed from your video apps once you quit and reopen each app.

## Remove EPM2Mod from your Mac

To remove EPM2Mod and every file it keeps on your Mac:

1. Open EPM2Mod and select **Remove the webcam** on the first screen. Then close the EPM2Mod tab in your browser.
2. Move EPM2Mod from Applications to the Trash.
3. In Finder, choose **Go → Go to Folder**, enter `~/Library/Application Support/EPM2Mod`, and move that folder to the Trash. It holds the files EPM2Mod downloaded and the webcam's reports.
4. Choose **Go → Go to Folder** again and enter `~/Library/LaunchAgents`. If it holds `org.epm2mod.ptp-agent.plist`, move that file to the Trash too, so the camera helper no longer starts when you log in.
5. Log out and log back in, so no part of EPM2Mod keeps running.

## If something is wrong

| The menu says | Do this |
|---|---|
| No camera connected | The camera is not connected, is not in MTP mode, or has a dead battery. Turn the camera off, plug in the cable, turn it back on, and choose MTP. If the USB screen does not appear, set **MENU → SETUP → gears tab → U → USB Mode → Auto**. If your menu has no Custom Menu, first set **MENU → SETUP → wrench tab → Menu Display → Custom Menu → On**. If you selected Storage by mistake, unplug the cable and plug it back in while the camera is off. |
| Camera battery is low | The camera does not charge over USB. Remove the battery, charge it in the camera's charger, reinsert it, and select **Start**. |
| Live: camera is warm | The webcam stays running. Select **Stop** to let the camera cool down. |
| Camera is too hot | EPM2Mod stopped the webcam before the camera could shut itself off. Let the camera cool down, then select **Start**. |
| Webcam firmware required | **Start** is unavailable. Select **Open EPM2Mod…**, choose **Set up the webcam**, and follow **Install the firmware first**. |
| Webcam address in use | Another program is using the webcam's address. Quit that program, then select **Start**. |

If your Mac rejected this copy of EPM2Mod during setup, get a new copy. Close EPM2Mod and move every EPM2Mod file in Downloads to the Trash. Then download EPM2Mod again and drag it to Applications to replace the old copy.

## Limits

- The webcam only works on a Mac running macOS 13 or later.
- The camera does not charge over USB, so start long sessions with a full battery.
- The video feed has no audio. Select your Mac's microphone in your video app.
- Taking a photo during a webcam session pauses the video for about 5 seconds while the camera saves the image.

For implementation details, see the [menu bar design](../../experiments/2026-12-16-menubar/DESIGN.md) and the [webcam notes](../../experiments/2026-12-13-webcam-rebuild/DESIGN.md).
