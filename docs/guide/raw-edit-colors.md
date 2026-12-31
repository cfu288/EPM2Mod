# Color, grain, and halation in RAW Data Edit

RAW Data Edit is an in-camera tool that develops a RAW file into a JPEG. Using these rows, you can adjust one color at a time, such as making a blue sky darker or greens paler. You can also add film grain or a red glow around bright lights. The edits apply on top of a film simulation. **Custom1** and **Custom2** each keep their own set, so you can compare two versions of the same photo.

## Usage

1. Press the playback button and open a RAW photo.
2. Press **OK**, select **RAW Data Edit**, then press **OK** again to open it.
3. Select **Custom1** or **Custom2**, then press **RIGHT** to open its settings.

   <img src="../images/ui/raw-edit-custom1.png" width="320" alt="RAW Data Edit with the cursor on Custom1">
4. To develop with a film simulation, press **DOWN** to move to the Picture Mode row, then press **RIGHT** until the film simulation's name appears.
5. Press **DOWN** until a color's name appears alongside **H**, **S**, and **L**. Then press **RIGHT** or **LEFT** to choose the color to adjust. **R** is red, **Or** orange, **Ye** yellow, **G** green, **A** aqua, **B** blue, **P** purple, and **M** magenta.

   <img src="../images/ui/raw-edit-color.png" width="320" alt="The settings of Custom1 with the letter B selected and the text Blue: H+3 S0 L-4">
6. Press **DOWN** to move to that color's **Hue**, **Saturation**, or **Luminance**, then press **RIGHT** or **LEFT** to set a value from -7 to +7. To adjust another color, press **UP** to return to the color row.

   <img src="../images/ui/raw-edit-luminance.png" width="320" alt="The settings of Custom1 with Blue Luminance at -4">
7. Press **DOWN** to move to **Grain** or **Halation**, then press **RIGHT** to set a value from 0 to 7.

   <img src="../images/ui/raw-edit-grain.png" width="320" alt="The settings of Custom1 with Grain at +2">
8. Press the movie button (**◉**) to update the preview and check the result.
9. Press **OK**, select **Yes**, then press **OK** to save a new JPEG while leaving the RAW file unchanged.
10. Select **No** and press **OK** to return to playback, or select **Reset** to develop the same RAW file again with different settings.

**Custom1** and **Custom2** keep their values when you turn the camera off.

## Compare with and without your edits

To compare your edited image with the unedited version, press **DOWN** to move to **All Edits On**, then press **LEFT**. Switching to **All Edits Off** sets every edit in the slot—including [Sharpness](raw-edit-sharpness.md) and overall Saturation—to 0. Press **RIGHT** to restore your values. If you change any value while All Edits is off, your edits reset and start again from 0.

<img src="../images/ui/raw-edit-all-edits.png" width="320" alt="The settings of Custom1 with All Edits On">

## What to expect in your photos

- **Colors:** Color adjustments have the strongest effect on saturated colors. A pale sky changes little, even at -7 or +7, and grays remain unchanged.
- **Grain:** The grain shows up clearly in even areas such as skies and walls, while the brightness of the photo stays the same. Only pure white turns slightly gray: at **Grain +5**, it goes from 254 to 249 on a scale of 255.
- **Halation:** Large bright areas stay white in the middle and gain a red glow around their edges. A small lamp gets only a weak glow.
- **Several colors at once:** When you adjust two or more colors together, changing one by a single step can slightly shift the others. This effect is most noticeable in green leaves.

## Limits

- Although the **Grain** and **Halation** scales show a side below 0, both start at 0. Pressing **LEFT** at 0 does nothing.
- Color edits have no effect in **i-Enhance** or **Dramatic Tone**, where the color row says **No effect in this mode**. Grain and Halation still work in both modes.
- These edits apply only to **Custom1** and **Custom2**. **Current**, **ART BKT**, and new photos do not use them.
- A Myset does not store these values, and **Reset/Myset → Reset → Full** resets all of them to 0.
- The names of these rows appear in English in every menu language.

For implementation details, see the [notes on color, grain, and halation](../../experiments/2026-12-30-raw-edit-colors/NOTES.md).
