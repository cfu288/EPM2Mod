# ART BKT in RAW Data Edit

ART BKT in RAW Data Edit develops one RAW photo in each film simulation you choose on the camera. You can compare looks side by side without a computer.

## Setup

Choose the film simulations once:

1. Go to **MENU → SETUP → Shooting Menu 2 → Bracketing → ART BKT**.
2. Press **RIGHT** and highlight **On** without pressing **OK**.
3. Press **RIGHT** again to open the **ART BKT** screen.

<img src="../images/ui/art-bkt-bracketing.png" width="320" alt="The Bracketing screen with On highlighted for ART BKT">

The **ART BKT** screen lists the 12 ART entries under your film simulation names followed by the Picture Modes. For each row you want, press **RIGHT** and select **On** or **Off**. Then press **OK**. Press **MENU** when you are done.

<img src="../images/ui/art-bkt-rows.png" width="320" alt="The ART BKT screen with Portra 400 and Velvia set to On">

## Usage

1. Set the Picture Mode you want as your reference (for example **Natural**).
2. Press the playback button and open a RAW photo.
3. Press **OK** and select **RAW Data Edit**. Press **OK** to open it. Select **ART BKT** and press **OK**.

   <img src="../images/ui/art-bkt-raw-edit.png" width="320" alt="RAW Data Edit with Current, Custom1, Custom2, ART BKT and No">
4. Select **Yes** and press **OK**. Wait until the camera asks **Reset** or **No**.
5. Select **No** and press **OK** to return to playback.

The camera saves one JPEG in the current Picture Mode and one for each enabled row in menu order. Each JPEG records its film simulation name in its EXIF Image Description so a photo viewer shows which is which.

## Limits

- ART BKT cannot apply **Dramatic Tone** or **Key Line** or **Watercolor**. If one of these filters is in an ART entry and its row is **On**, that JPEG looks like **Natural**.

For implementation details, see the [ART BKT notes](../../experiments/2026-11-24-artbkt-production/NOTES.md).
