# Sharpness in RAW Data Edit

RAW Data Edit lets you develop a RAW file into a JPEG directly in the camera. Sharpness controls how crisp or soft that photo looks. It works with film simulations as well, so you can soften a film simulation that looks too crisp without using a computer. **Custom1** and **Custom2** each keep their own value, letting you compare a soft version and a crisp version of the same photo.

## Usage

1. Press the playback button and open a RAW photo.
2. Press **OK**, select **RAW Data Edit**, and press **OK** to open it.
3. Select **Custom1** or **Custom2**, then press **RIGHT** to open its settings.

   <img src="../images/ui/raw-edit-custom1.png" width="320" alt="RAW Data Edit with the cursor on Custom1">
4. To develop with a film simulation, press **DOWN** to move to the Picture Mode row, then press **RIGHT** until the film simulation's name appears.

   <img src="../images/ui/raw-edit-film.png" width="320" alt="The settings of Custom1 with the Picture Mode row on Portra 400">
5. Press **DOWN** until the **S** icon is highlighted and **Sharpness** appears, then press **RIGHT** for a crisper photo or **LEFT** for a softer one, from -2 to +2.

   <img src="../images/ui/raw-edit-sharpness.png" width="320" alt="The settings of Custom1 with the S icon highlighted and Sharpness at +1">
6. Press the movie button (**◉**) to update the preview and check the result.
7. Press **OK**, select **Yes**, and press **OK** to save a new JPEG while leaving the RAW file unchanged.
8. Select **No** and press **OK** to return to playback, or select **Reset** to develop the same RAW file again with different settings.

**Custom1** and **Custom2** keep their values when you turn the camera off. At 0, Sharpness makes no change.

## Limits

- Sharpness applies only to **Custom1** and **Custom2**. **Current**, **ART BKT**, and new photos do not use it.
- With a Picture Mode such as **Natural**, this value is added to the Sharpness set for that Picture Mode in **Shooting Menu 1**.
- A Myset does not store these values, and **Reset/Myset → Reset → Full** resets both to 0.

For implementation details, see the [sharpness notes](../../experiments/2026-12-30-raw-edit-sharpness/NOTES.md).
