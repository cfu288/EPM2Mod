# Mysets on Fn and the top menu

A Myset is a saved group of camera settings. The E-PM2 provides four Myset slots. On stock firmware, a button assigned to a Myset works only while you hold it down. The top menu (the screen **MENU** opens in live view) has no Myset entry.

With EPM2Mod, one press of **Fn** switches to a Myset and the next press switches back. You can also select a Myset on the top menu in place of iAUTO. Selecting a Myset on the top menu also switches to its saved shooting mode. Use this to switch between two shooting setups without navigating menus.

## Setup

1. Configure the camera with the settings you want to save.
2. Go to **MENU → SETUP → Shooting Menu 1 → Reset/Myset** and press **OK**.
3. Select **Myset1** and press **RIGHT**. Select **Set** and press **OK**. The row now reads **Set**.

   <img src="../images/ui/myset-saved.png" width="320" alt="Reset/Myset with Myset1 reading Set">

4. To assign a Myset to **Fn**, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function** and press **RIGHT**. Select **Myset1** with **UP/DOWN** and press **OK**.

   <img src="../images/ui/myset-fn-function.png" width="320" alt="The Fn Function picker at Myset1 with its help text">

5. To show Mysets on the top menu, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO** and press **RIGHT**. Select **On** and press **OK**. The top menu shows only Mysets you have saved. Until you save at least one Myset, iAUTO remains in its original position.

   <img src="../images/ui/mysets-for-iauto-row.png" width="320" alt="B. Button/Dial with the cursor on Mysets for iAUTO and its help text">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

### With the Fn button

<!-- camera-tested on the build myset-button-4 (2026-12-07); the camera run of runner-2 did not press Fn -->

1. Press **Fn**. The camera switches to Myset1 and live view shows **My1** above the mode letter.
2. Press **Fn** again to return to your previous settings.

<img src="../images/ui/myset-live-view.png" width="320" alt="Live view in A with My1 above the mode letter">

The camera stays in the Myset when you turn it off. When you turn the camera on again, live view still shows **My1**. Press **Fn** to go back.

<!-- camera-tested in the release test, run 2 on iso-low-7 (2026-12-10): DROP, REC, FNF with the row Off, MOV -->
The camera does not save changes you make while a Myset is in use. The next time you activate that Myset, it loads its saved settings. To update a Myset, save it again in **Reset/Myset**.

You can also assign a Myset to the movie button (**◉**). In **Button Function**, set **◉ Function** to a Myset the same way as **Fn Function**.

If you assign **Fn Function** to something other than a Myset while **Mysets for iAUTO** is **Off**, the camera exits the Myset and returns to your previous shooting mode.

### Step through your Mysets with Fn

**Myset Cycle** is an **Fn Function** option that cycles through all of your saved Mysets, letting you switch between every setup with one button and no menus.

1. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function** and press **RIGHT**. Select **Myset Cycle** and press **OK**.

   <img src="../images/ui/myset-cycle-fn-function.png" width="320" alt="The Fn Function picker at Myset Cycle with its help text">

2. In live view, press **Fn** to activate your first saved Myset. Live view shows its name, such as **My1**.
3. Press **Fn** again to move to the next saved Myset. Unsaved Mysets are skipped automatically.
4. After the last saved Myset, press **Fn** one more time to return to your previous mode and settings.

To exit a Myset early without stepping through the rest of the cycle, press **MENU** and then **OK**.

### On the top menu

1. In live view, press **MENU**.
2. Press **RIGHT** three times to move to where iAUTO was. The line at the top of the screen names the highlighted Myset (for example **Myset1**).
3. Press **DOWN** to move to the next saved Myset. The highlighted Myset appears in blue.

   <img src="../images/ui/myset-top-menu-place.png" width="320" alt="The top menu with the cursor where iAUTO was: My1 in blue above My2, My3 and My4, and Myset1 at the top of the screen">

4. Press **OK**. The camera switches to the Myset and its saved shooting mode.
5. To exit the Myset, press **MENU** and then **OK**. The camera returns to your previous mode and settings.

Saved Mysets appear in place of iAUTO whenever you open the top menu. Each saved Myset has its own row and unsaved Mysets are hidden. You can also tap a Myset row on the touchscreen to activate it. The active Myset has a light blue row.

<img src="../images/ui/myset-top-menu-list.png" width="320" alt="The top menu with My1 to My4 in place of iAUTO and My3 in a light blue row">

If **Fn Function** is set to the active Myset, one press of **Fn** also exits it.

From P, A, S, or M mode, switching to the first Myset takes five button presses and exiting takes two.

### Settings saved in a Myset

A Myset stores these settings:

- Picture Mode and ART entry
- White balance
- Exposure compensation
- AF target
- Highlight and shadow curve

With EPM2Mod, a Myset also stores these custom rows:

| Menu row | Feature |
|---|---|
| Custom Menu A → Peaking | [Focus peaking](focus-peaking.md) |
| Custom Menu A → Preset MF distance | [Snap focus](snap-focus.md) |
| Custom Menu E → Lowest S/S Setting | [Lowest shutter speed for ISO Auto](lowest-shutter-speed.md) |
| Custom Menu E → Spot Metering → Spot, Spot Hilight, Spot Shadow | [Spot metering at the AF point](spot-metering.md) |

## Limits

- While at least one Myset is saved and **Mysets for iAUTO** is **On**, iAUTO does not appear on the top menu.
- Recalling a Myset from **Reset/Myset** does not change your current shooting mode.
- **Fn** does nothing if the assigned Myset has not been saved.
- **Fn** does nothing in movie mode or while recording a movie.
- **Myset Cycle** starts only from P, A, S, or M mode, or from a Myset.
- **Fn** does nothing while the camera saves a photo. Wait until the card write indicator in the top left of the screen goes off, then press **Fn**.
- A button assigned to a different Myset does nothing while another Myset is active. Press the active Myset button first to exit.

For implementation details, see the notes on [the Myset button](../../experiments/2026-12-06-myset-button-4/NOTES.md) and [Myset settings coverage](../../experiments/2026-12-06-myset-coverage/NOTES.md) and [Mysets on the top menu](../../experiments/2026-12-07-myset-issue40/NOTES.md).
