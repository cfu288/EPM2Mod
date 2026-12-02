# Snap focus

Snap focus sets the lens to a distance you choose in advance, with one press of **Fn**, so the camera shoots at once
without waiting for AF. The camera's menus call it **Preset MF**. Snap focus is experimental: it is only as accurate as the distance
the lens reports, and it is tested on three lenses ([Tested lenses](#tested-lenses)).

## Setup

1. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function**, press **RIGHT**, press
   **DOWN** until **Preset MF** shows (it comes right after **Live Guide**), and press **OK**.
2. To change the distance, go to **MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance**, press **RIGHT**,
   choose a distance with **UP/DOWN**, and press **OK**. The default is **2m**.

<img src="../images/ui/preset-mf-fn-function.png" width="320" alt="The Fn Function picker at Preset MF with its help text">
<img src="../images/ui/preset-mf-distance-row.png" width="320" alt="Custom Menu A with the Preset MF distance row set to 2m">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

1. Press **Fn**. The camera switches to **MF**, the lens moves to the distance, and the top left of live view shows
   it: `PreMF 2m 1.7-2.5m` means the lens is at 2 m and everything from 1.7 m to 2.5 m is sharp.
2. Take the picture.
3. Press **Fn** again to go back to the AF mode you had before.

<img src="../images/ui/preset-mf-live-view.png" width="320" alt="Live view in MF with PreMF 2m 1.7-2.5m at the top left">

The distances are 1m, 1.5m, 2m, 2.5m, 3.5m, 5m, INF and Hyperfocal. Hyperfocal is the closest distance at which the
sharp zone reaches infinity, for the aperture and focal length in use. A sharp zone that reaches infinity ends with
`+`, for example `PreMF H 9.6m 4.8m+`.

## Tested lenses

| Lens | Setting | Sharpest at |
|---|---|---|
| M.Zuiko 17 mm f/2.8 | 2m | about 2 m (the sharp zone is deep, so hard to judge) |
| M.Zuiko 40-150 mm at 40 mm | 1m | 1.02 m |
| M.Zuiko 45 mm f/1.8 | 2m | 2.0 m |
| M.Zuiko 45 mm f/1.8 | 1m | about 0.76 m |

Lenses from other makers are not tested.

## Limits

- Only the **Fn** button has **Preset MF**.
- With a lens that cannot go to the distance, live view shows `PreMF: lens not supported`, and the camera goes back to
  AF.
- After you turn the camera on in MF, the first press of **Fn** goes to the preset distance, and the next press
  switches to AF.

For implementation details, see the [design notes](../../experiments/2026-11-28-snap-focus/design.md) (sections 5.10
and 5.11).
