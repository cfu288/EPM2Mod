# Webcam

The webcam sends your camera's live view to a Mac over USB. Your own lenses then show in video apps and in OBS Studio. It outputs 1920 × 1080 video at 30 frames per second, and nothing is saved to the memory card.

<img src="../images/ui/webcam-start.png" width="480" alt="The Webcam screen: the picture, one line, Start, Settings and Help">

## Setup

1. Install EPM2Mod on the camera using the installer ([install steps](../../README.md#install)). If the Webcam screen says the camera needs the webcam firmware, select **Install the webcam firmware**. The installer writes it to the card, and its final screen returns you to the webcam. To check the camera's firmware version, go to **MENU → SETUP → wrench tab → Firmware**.
2. Drag EPM2Mod into your Applications folder and open it from there. Video apps only detect the camera when EPM2Mod runs from Applications.
3. Open EPM2Mod and select **Use as a webcam**, then **Add to video apps**. Your Mac will ask you once to allow the camera:
   - macOS 15 or later: select **Open System Settings**. Under **Login Items & Extensions**, select ⓘ on the **Camera Extensions** line, turn on **EPM2Mod**, enter your password or use Touch ID, and select **Done**.
   - macOS 13 and 14: select **Open System Settings**. Under **Security**, find "System software from application EPM2Mod was blocked" and select **Allow**.

   If you only use OBS, select **Use the stream address only** instead.

## Every day

1. Switch the camera off. Plug its USB cable directly into the Mac (not into a hub or dock). Then switch the camera on.
2. On the camera's USB screen, press up or down on the arrow pad to select **MTP**, then press **OK**.
3. Open EPM2Mod and select **Use as a webcam**. Then select **Start**. Then choose **EPM2Mod E-PM2** as the camera in your video app.
   - Zoom: select the arrow next to **Start Video**, then choose **EPM2Mod E-PM2**.
   - Meet: choose it from Meet's camera list.
   - FaceTime: choose it from the **Video** menu at the top of the screen.

   If EPM2Mod E-PM2 does not appear in the list, quit the video app and reopen it (for Meet, reload the tab).
4. When you finish, select **Stop**. The camera's screen and settings return, and you can unplug it.

For OBS, select **Start** and add the stream address from [Settings](#settings).

## Settings

Select **Settings** on the Webcam screen:

- **Picture size**: choose Full HD, HD, or Small if the picture stutters. Stop the webcam first to change this setting.
- **Use in video apps**: turn this off to remove EPM2Mod E-PM2 from your video apps. Then quit and reopen each app to clear the camera from its list.
- **Streaming apps**: the Stream address and the Browser address to copy. They stay the same each time.

To show the video in OBS, select **+** under **Sources**, choose **Media Source**, and select **OK**. Uncheck **Local File**, paste the Stream address into **Input**, and select **OK**. If OBS offers its Auto-Configuration Wizard, select **No**. If OBS still shows a black screen after 10 seconds, remove that source and add a **Browser** source instead. Use the Browser address as its **URL** and the picture size as its **Width** and **Height**.

## If something is wrong

| The screen says | Do this |
|---|---|
| The camera stopped answering | The cable disconnected or the battery ran out. Insert a charged battery if needed. Switch the camera off, plug the cable directly into the Mac, switch it on, and choose MTP; the picture returns automatically. If it does not return within a minute, select **Stop**, then **Start**. |
| No Olympus camera in USB mode MTP | The camera is not connected, or it is not in MTP mode. If the USB screen does not appear, set **MENU → Custom Menu → tab U → USB Mode → Auto**. If your menu has no Custom Menu, first set **MENU → Setup Menu → Menu Display → Custom Menu Display → On**. If you selected Storage by mistake, unplug the cable and plug it back in while the camera is off. |
| Battery low | The camera does not charge over USB. Charge the battery in the camera's charger, then select **Try again**. |
| The camera is warm | The webcam keeps running. Moving to a cooler room or a shaded spot helps. If the camera gets too hot, EPM2Mod stops the webcam before the camera shuts itself off. |
| This camera needs the webcam firmware | Select **Install the webcam firmware** and follow the installer. |
| Your Mac did not accept this copy of EPM2Mod | Close EPM2Mod, delete every EPM2Mod file in Downloads, download EPM2Mod again, and drag it to Applications, replacing the old copy. |

## Limits

- The webcam works only on a Mac.
- The camera does not charge over USB, so start long sessions with a full battery.
- The camera's screen stays dark while the webcam runs to save battery.
- The video carries no audio. Use your Mac's microphone in your video app.
- Taking a photo during a webcam session pauses the video for about 5 seconds while the camera saves it.
- Closing the Webcam tab does not stop the webcam. Reopen EPM2Mod and select **Use as a webcam**. Then select **Stop**.

For implementation details, see the [webcam notes](../../experiments/2026-12-13-webcam-rebuild/DESIGN.md) and the [screen's design](../../experiments/2026-12-15-webcam-controls/DESIGN.md).
