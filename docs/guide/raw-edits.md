# Edits in RAW Data Edit

RAW Data Edit is the camera's built-in tool for developing a RAW file into a JPEG. These edits let you finish a photo in the camera without a computer, even on top of a film simulation. You can make the photo crisper or softer, and boost or tone down all colors. You can also adjust one color at a time, for example to darken a blue sky. For a film look, add grain or a soft glow around bright lights. You can also crop to a wide panoramic format or add a date like a film camera burns into a photo. **Custom1** and **Custom2** each keep their own edits, so you can compare two versions of the same photo.

## Usage

1. Press the playback button and open a RAW photo.
2. Press **OK**, select **RAW Data Edit**, and press **OK** to open it.
3. Select **Custom1** or **Custom2**, then press **RIGHT** to open its settings.

   <img src="../images/ui/raw-edit-custom1.png" width="320" alt="RAW Data Edit with the cursor on Custom1">
4. To develop with a film simulation, press **DOWN** to move to the Picture Mode row, then press **RIGHT** until the film simulation's name appears.

   <img src="../images/ui/raw-edit-film.png" width="320" alt="The settings of Custom1 with the Picture Mode row on Portra 400">
5. Press **DOWN** to move to the edit you want, then press **RIGHT** or **LEFT** to set its value. The table below lists all available edits.

   <img src="../images/ui/raw-edit-sharpness.png" width="320" alt="The settings of Custom1 with the S icon highlighted and Sharpness at +1">
6. Press the movie button (**◉**) to update the preview and check the result.
7. Press **OK**, select **Yes**, and press **OK** to save a new JPEG while leaving the original RAW file unchanged.
8. Select **No** and press **OK** to return to playback, or select **Reset** to develop the same RAW file again with different settings.

**Custom1** and **Custom2** keep their values when you turn the camera off. An edit set to 0 makes no change.

## The edits

| Edit | Values | What it does |
|---|---|---|
| **Aspect** | 4:3, 16:9, 3:2, 1:1, 3:4, 21:9, 65:24 | Crops the JPEG to a standard or wide panoramic shape. |
| **Sharpness** | -2 to +2 | Makes the photo softer or crisper. |
| **Saturation** | -2 to +2 | Makes all colors weaker or stronger. |
| **Hue**, **Saturation**, and **Luminance** of one color | -7 to +7 | Shifts one color, makes it weaker or stronger, or makes it darker or brighter. |
| **Grain** | 0 to 7 | Adds film grain. |
| **Mist** | Off, Low, High | Spreads light softly around bright areas, like a mist filter on the lens. Shadows get lighter, and contrast drops. |
| **Date Stamp** | Off, On | Adds the shot date to the lower right corner. |

### Change one color

1. Press **DOWN** until the name of a color appears with **H**, **S**, and **L**. Press **RIGHT** or **LEFT** to pick the color. **R** is red, **Or** orange, **Ye** yellow, **G** green, **A** aqua, **B** blue, **P** purple, and **M** magenta.

   <img src="../images/ui/raw-edit-color.png" width="320" alt="The settings of Custom1 with the letter B selected and the text Blue: H+3 S0 L-4">
2. Press **DOWN** to move to that color's **Hue**, **Saturation**, or **Luminance**, then press **RIGHT** or **LEFT** to set its value.

   <img src="../images/ui/raw-edit-luminance.png" width="320" alt="The settings of Custom1 with Blue Luminance at -4">
3. To adjust another color, press **UP** to return to the color row.

### Crop to a wide format

1. With the settings of **Custom1** or **Custom2** open, press **DOWN** until the image size appears, such as **4608x3456**.
2. Press **RIGHT** until **21:9** or **65:24** is selected. The camera shows **4608x1976** for **21:9** and **4608x1704** for **65:24**.

   <img src="../images/ui/raw-edit-aspect.png" width="320" alt="The settings of Custom1 with 65:24 selected and the size 4608x1704">

Both wide formats keep the full width of the photo and cut equal strips from the top and bottom. **65:24** matches the shape of a panoramic frame on 35 mm film. The RAW file keeps the whole photo, so you can choose another shape later.

### Add the date

1. With the settings of **Custom1** or **Custom2** open, press **DOWN** past **Mist** until **Date Stamp Off** appears.
2. Press **RIGHT** to select **Date Stamp On**.

   <img src="../images/ui/raw-edit-date.png" width="320" alt="The settings of Custom1 with Date Stamp On">

The camera adds the date of the shot, not today's date, in the lower right corner as glowing orange digits such as 11 9 26. The order of year, month, and day follows the camera's clock setting. If you also crop the photo, the date stays in the corner of the JPEG.

### Compare with and without your edits

To preview the photo without your edits, press **DOWN** to move to **All Edits On**, press **LEFT**, and then press the movie button (**◉**). **All Edits Off** sets every edit in the slot to 0 and switches **Date Stamp** off, while leaving **Aspect** as it is. Press **RIGHT** to bring your values back. If you change any value while **All Edits Off** is selected, the camera first brings all your previous values back and then changes that one.

<img src="../images/ui/raw-edit-all-edits.png" width="320" alt="The settings of Custom1 with All Edits On">

## What to expect in your photos

- **One color:** The effect is strongest on saturated colors. A pale sky changes less than a deep blue sky, and neutral grays do not change at all.
- **Grain:** Film grain is most visible in even areas such as skies and walls. Pure white becomes slightly gray: at **Grain +5**, it drops from 254 to 249 on a 255 scale.
- **Mist:** **High** is matched to photos taken through a real 1/4 strength mist filter. **Low** is half as strong, and its change is small. The glow takes the color of the light. A longer focal length widens the glow. If your lens does not report its focal length, the glow is as wide as for a short lens. The glow shows most in night photos.
- **Date Stamp:** The camera adds the date as light, like a film camera does. It stands out on dark areas, becomes harder to see on bright areas, and disappears on pure white. In an upright photo, the date runs along the long side, so it appears sideways.

## Progress messages

While RAW Data Edit works, EPM2Mod shows its own messages in place of "Busy". You see "Baking" with a loaf of bread while the camera makes the preview. You see "Out for delivery" with a bicycle that carries bread while it saves the JPEG. Your photo and the time it takes stay the same.

To show "Busy" again, go to **MENU → SETUP → Custom Menu → J. Utility → Baking Message → Off**.

## Limits

- These edits apply only to **Custom1** and **Custom2**. **Current**, **ART BKT**, and newly captured photos do not use them.
- The single-color rows have no effect in **i-Enhance** and **Dramatic Tone**, where the camera shows **No effect in this mode**.
- **Grain** starts at 0, even though its scale shows a side below 0.
- With a Picture Mode such as **Natural**, Sharpness is added on top of the Sharpness value set for that Picture Mode in **Shooting Menu 1**.
- You cannot use three options in the **JPEG Edit** menu on a 65:24 JPEG. When you select the crop icon or **Aspect**, the camera shows "The Image Cannot Be Edited". The resize icon opens, but all three sizes are gray and you can only choose **No**. Instead, develop the RAW photo again with another **Aspect**.
- A Myset does not save these values, and **Reset/Myset → Reset → Full** resets all of them to 0.
- The names of the new rows appear in English regardless of the menu language.

For implementation details, see the notes on [sharpness](../../experiments/2026-12-30-raw-edit-sharpness/NOTES.md), [saturation](../../experiments/2026-12-30-raw-edit-saturation/NOTES.md), [color and grain](../../experiments/2026-12-30-raw-edit-colors/NOTES.md), and [the wide formats, the date, and Mist](../../experiments/2026-12-31-raw-edit-aspect-date/NOTES.md).
