# Lowest S/S Setting

In P and A modes with ISO Auto, Lowest S/S Setting controls the slowest shutter speed the camera uses before raising ISO. A faster value keeps moving subjects sharp at the cost of more noise, while a slower value does the reverse.

## Setup

1. Go to **MENU → SETUP → Custom Menu → E → Lowest S/S Setting**.
2. Press **RIGHT** and choose a shutter speed with **UP/DOWN**.
3. Press **OK**.

<img src="../images/ui/lowest-ss-row.png" width="320" alt="Custom Menu E with the Lowest S/S Setting row">
<img src="../images/ui/lowest-ss-list.png" width="320" alt="Lowest S/S Setting set to 1/15">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

- **Auto (default).** The camera uses its stock shutter speed behavior.
- **Faster speeds for moving subjects** (for example 1/250 for children or indoor sports). The camera holds that shutter speed and raises ISO up to the High Limit in **ISO-Auto Set**. After that, the shutter speed slows down.
- **Slower speeds for still subjects** (for example 1/8 for interiors or dusk). The camera lowers the shutter speed first and then raises ISO. This reduces noise but moving subjects blur.

## Limits

- This setting works only in **P** and **A** modes with **ISO Auto** and no flash. In other modes, it has no effect.
- Available values are Auto and 60" to 1/4000 in 1/3 EV steps.
- The menu row text stays in English in every menu language.

For implementation details, see the [Lowest S/S Setting notes](../../experiments/2026-11-17-auto-iso-min-shutter/NOTES.md) (sections 11 and 12).
