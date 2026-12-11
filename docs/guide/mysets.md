# Mysets on Fn and the top menu

A Myset is a saved set of camera settings, and the camera has four. On the stock camera a button set to a Myset
works only while you hold it down. The top menu has no entry for a Myset.
The top menu is the screen that **MENU** opens in live view.

With EPM2Mod one press of **Fn** switches to a Myset and the next press switches back. You can also choose a Myset on
the top menu in place of iAUTO. The camera then also switches to the Myset's shooting mode. Use it to change between two
ways of shooting without going through the menus.

A Myset recalled from **Reset/Myset** keeps the shooting mode you are in, with or without EPM2Mod.

## Setup

1. Set the camera the way you want it. Go to **MENU → SETUP → Shooting Menu 1 → Reset/Myset** and press **OK**. Select
   **Myset1** and press **RIGHT**. Press **OK** on **Set**. The row reads **Set**.

   <img src="../images/ui/myset-saved.png" width="320" alt="Reset/Myset with Myset1 reading Set">

2. For the button, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function** and press
   **RIGHT**. Choose **Myset1** with **UP/DOWN** and press **OK**.

   <img src="../images/ui/myset-fn-function.png" width="320" alt="The Fn Function picker at Myset1 with its help text">

3. For the top menu, go to **MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO** and press **RIGHT**.
   Choose **On** and press **OK**. The top menu shows only the Mysets you have saved. Until you save one, iAUTO stays in
   its place and works as before.

   <img src="../images/ui/mysets-for-iauto-row.png" width="320" alt="B. Button/Dial with the cursor on Mysets for iAUTO and its help text">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

### With the Fn button

<!-- camera-tested on the build myset-button-4 (2026-12-07); the camera run of runner-2 did not press Fn -->

1. Press **Fn**. The camera switches to Myset1, and live view shows **My1** above the mode letter.
2. Press **Fn** again to go back to the settings you had before.

<img src="../images/ui/myset-live-view.png" width="320" alt="Live view in A with My1 above the mode letter">

The camera stays in the Myset when you turn it off. At the next start live view shows **My1**, and **Fn** goes back.

<!-- camera-tested in the release test, run 2 on iso-low-7 (2026-12-10): DROP, REC, FNF with the row Off, MOV -->
The Myset keeps its saved settings. A change that you make while a Myset is in use is gone the next time you switch
to that Myset. To change a Myset, save it again with **Reset/Myset**.

The movie button (**◉**) can also switch to a Myset. In **Button Function**, set **◉ Function** to a Myset the same
way as **Fn Function**.

When **Mysets for iAUTO** is **Off**, you can also leave a Myset another way. Set **Fn Function** to something other
than a Myset, for example **Live Guide**. The camera goes back to the shooting mode you had before.

### On the top menu

1. In live view press **MENU**. Press **RIGHT** three times, to where iAUTO was. The line at the top of the
   screen names the Myset, for example **Myset1**.
2. Press **DOWN** to step to the next saved Myset. The chosen Myset is blue.

   <img src="../images/ui/myset-top-menu-place.png" width="320" alt="The top menu with the cursor where iAUTO was: My1 in blue above My2, My3 and My4, and Myset1 at the top of the screen">

3. Press **OK**. The camera switches to the Myset and its shooting mode.
4. To go back, press **MENU** and then **OK**. The camera returns to the mode and settings you had before.

The saved Mysets show in place of iAUTO whenever the top menu opens. Each saved Myset has its own row. A Myset that you
have not saved is left out. You can also tap one on the screen to switch to it. The Myset in use has a light blue row.

<img src="../images/ui/myset-top-menu-list.png" width="320" alt="The top menu with My1 to My4 in place of iAUTO and My3 in a light blue row">

When **Fn Function** is set to the same Myset, one press of **Fn** also goes back.

From P/A/S/M it takes five presses to switch to the first Myset and two to go back.

### Settings you can configure with a Myset

A Myset holds these settings:

- Picture Mode and the ART entry
- white balance
- exposure compensation
- the AF target
- the highlight and shadow curve

A Myset chosen on the top menu also switches to the shooting mode it was saved in.
In EPM2Mod a Myset also holds these rows.

| Menu row | Feature |
|---|---|
| Custom Menu A → Peaking | [Focus peaking](focus-peaking.md) |
| Custom Menu A → Preset MF distance | [Snap focus](snap-focus.md) |
| Custom Menu E → Lowest S/S Setting | [Lowest shutter speed for ISO Auto](lowest-shutter-speed.md) |
| Custom Menu E → Spot Metering → Spot, Spot Hilight, Spot Shadow | [Spot metering at the AF point](spot-metering.md) |

## Limits

- While a Myset is saved and **Mysets for iAUTO** is **On**, the top menu does not offer iAUTO.
- **Fn** does nothing when its Myset was never saved.
- **Fn** does nothing in movie mode.
- A button set to a different Myset does nothing while a Myset is in use. To go back first, press the button of the
  Myset in use.

The notes on the implementation are on [the Myset button](../../experiments/2026-12-06-myset-button-4/NOTES.md),
[the settings a Myset holds](../../experiments/2026-12-06-myset-coverage/NOTES.md) and
[Mysets on the top menu](../../experiments/2026-12-07-myset-issue40/NOTES.md).
