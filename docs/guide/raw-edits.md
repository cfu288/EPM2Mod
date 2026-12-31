# Edits in RAW Data Edit

RAW Data Edit is the camera's built-in tool for developing a RAW file into a JPEG. These edits let you finish a photo in the camera without a computer, even on top of a film simulation. You can make the photo crisper or softer, and boost or tone down all colors. You can also adjust one color at a time, for example to darken a blue sky. For a film look, add grain or a red glow around bright lights. **Custom1** and **Custom2** each keep their own edits, so you can compare two versions of the same photo.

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
| **Sharpness** | -2 to +2 | Makes the photo softer or crisper. |
| **Saturation** | -2 to +2 | Makes all colors weaker or stronger. |
| **Hue**, **Saturation**, and **Luminance** of one color | -7 to +7 | Shifts one color, makes it weaker or stronger, or makes it darker or brighter. |
| **Grain** | 0 to 7 | Adds film grain. |
| **Halation** | 0 to 7 | Adds a red glow around bright areas. |

### Change one color

1. Press **DOWN** until the name of a color appears with **H**, **S**, and **L**. Press **RIGHT** or **LEFT** to pick the color. **R** is red, **Or** orange, **Ye** yellow, **G** green, **A** aqua, **B** blue, **P** purple, and **M** magenta.

   <img src="../images/ui/raw-edit-color.png" width="320" alt="The settings of Custom1 with the letter B selected and the text Blue: H+3 S0 L-4">
2. Press **DOWN** to move to that color's **Hue**, **Saturation**, or **Luminance**, then press **RIGHT** or **LEFT** to set its value.

   <img src="../images/ui/raw-edit-luminance.png" width="320" alt="The settings of Custom1 with Blue Luminance at -4">
3. To adjust another color, press **UP** to return to the color row.

### Compare with and without your edits

To preview the photo without your edits, press **DOWN** to move to **All Edits On**, press **LEFT**, and then press the movie button (**◉**). **All Edits Off** sets every edit in the slot to 0. Press **RIGHT** to bring your values back. If you change any value while All Edits is off, the other edits stay at 0 and your previous values are lost.

<img src="../images/ui/raw-edit-all-edits.png" width="320" alt="The settings of Custom1 with All Edits On">

## What to expect in your photos

- **One color:** The effect is strongest on saturated colors. A pale sky changes less than a deep blue sky, and neutral grays do not change at all.
- **Grain:** Film grain is most visible in even areas such as skies and walls. Pure white becomes slightly gray: at **Grain +5**, it drops from 254 to 249 on a 255 scale.
- **Halation:** A large bright area stays white in the center and develops a red glow around its edge.

## Limits

- These edits apply only to **Custom1** and **Custom2**. **Current**, **ART BKT**, and newly captured photos do not use them.
- The single-color rows have no effect in **i-Enhance** and **Dramatic Tone**, where the camera shows **No effect in this mode**.
- **Grain** and **Halation** start at 0, even though their scales show a side below 0.
- With a Picture Mode such as **Natural**, Sharpness is added on top of the Sharpness value set for that Picture Mode in **Shooting Menu 1**.
- A Myset does not save these values, and **Reset/Myset → Reset → Full** resets all of them to 0.
- The names of the new rows appear in English regardless of the menu language.

For implementation details, see the notes on [sharpness](../../experiments/2026-12-30-raw-edit-sharpness/NOTES.md), [saturation](../../experiments/2026-12-30-raw-edit-saturation/NOTES.md), and [color, grain, and halation](../../experiments/2026-12-30-raw-edit-colors/NOTES.md).
