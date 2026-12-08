# Mysets

A Myset is a saved set of camera settings, and the camera has four. With EPM2Mod one press of **Fn** switches to a
Myset and the next press switches back. You can also choose a Myset on the mode screen, where it comes with its own
shooting mode. Use it to change between two ways of shooting without going through the menus.

On the stock camera a button set to a Myset works only while you hold it down, and a Myset recalled from the menu
keeps the shooting mode you are in.

## Setup

1. Set the camera the way you want it. Go to **MENU → SETUP → Shooting Menu 1 → Reset/Myset** and press **OK**. Select
   **Myset1**, press **RIGHT**, and press **OK** on **Set**. The row reads **Set**.

   <img src="../images/ui/myset-saved.png" width="320" alt="Reset/Myset with Myset1 reading Set">

2. For the button, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function**, press
   **RIGHT**, choose **Myset1** with **UP/DOWN**, and press **OK**.

   <img src="../images/ui/myset-fn-function.png" width="320" alt="The Fn Function picker at Myset1 with its help text">

3. For the mode screen, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Mysets for iAUTO**,
   press **RIGHT**, choose **On**, and press **OK**. <!-- pending runner-2 run: C1 -->

   <img src="../images/ui/mysets-for-iauto-row.png" width="320" alt="Button Function with Mysets for iAUTO set to On">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

### With the Fn button

1. Press **Fn**. The camera switches to Myset1, and live view shows **My1** above the mode letter.
2. Press **Fn** again to go back to the settings you had before.

<img src="../images/ui/myset-live-view.png" width="320" alt="Live view in A with My1 above the mode letter">

### On the mode screen

1. In live view press **MENU**. Press **RIGHT** three times, to the place where iAUTO was. The text line names the
   Myset, for example **Myset1**. <!-- pending runner-2 run: C1, C11 -->
2. Press **DOWN** to step to the next saved Myset. <!-- pending runner-2 run: C2 -->
3. Press **OK**. The camera switches to the Myset and its shooting mode. <!-- pending runner-2 run: C1, C4 -->
4. To go back, press **MENU** and then **OK**. The camera returns to the mode and settings you had before.
   <!-- pending runner-2 run: C8 -->

From P, A, S or M it takes five presses to switch to the first Myset and two to go back.
<!-- pending runner-2 run: C3 -->

### Settings a Myset holds

A stock Myset already holds the shooting mode, Picture Mode and the ART entry, white balance, exposure compensation,
the AF target and the highlight and shadow curve. <!-- pending runner-2 run: C4, C5, C6, C7 -->
In EPM2Mod it also holds these rows.

| Menu row | Feature |
|---|---|
| Custom Menu A → Peaking | [Focus peaking](focus-peaking.md) |
| Custom Menu A → Preset MF distance | [Snap focus](snap-focus.md) |
| Custom Menu E → Lowest S/S Setting | [Lowest shutter speed for ISO Auto](lowest-shutter-speed.md) |
| Custom Menu E → Spot Metering → Spot, Spot Hilight, Spot Shadow | [Spot metering at the AF point](spot-metering.md) |

## Limits

- With **Mysets for iAUTO** set to **On**, the mode screen does not offer iAUTO. <!-- pending runner-2 run: C1 -->
- **Fn** does nothing when its Myset was never saved.

For implementation details, see the notes on [the Myset button](../../experiments/2026-12-06-myset-button-4/NOTES.md),
[the settings a Myset holds](../../experiments/2026-12-06-myset-coverage/NOTES.md) and
[Mysets on the mode screen](../../experiments/2026-12-07-myset-issue40/NOTES.md).
