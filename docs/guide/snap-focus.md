# Snap focus

Snap focus moves the lens to a preset distance with one press of **Fn** so you can shoot immediately without waiting for autofocus. The camera menus call this feature **Preset MF**. Focus accuracy depends on the lens ([Tested lenses](#tested-lenses)).

## Setup

1. Go to **MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function** and press **RIGHT**.
2. Press **DOWN** until **Preset MF** appears (right after **Live Guide**) and press **OK**.
3. To change the preset distance, go to **MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance** and press **RIGHT**. Select a distance with **UP/DOWN** and press **OK**. The default is **2m**.

<img src="../images/ui/preset-mf-fn-function.png" width="320" alt="The Fn Function picker at Preset MF with its help text">
<img src="../images/ui/preset-mf-distance-row.png" width="320" alt="Custom Menu A with the Preset MF distance row set to 2m">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

1. Press **Fn**. The camera switches to **MF** and moves the lens to the preset distance. The top left of live view shows the distance and sharp zone. For example, `PreMF 2m 1.7-2.5m` means focus at 2 m with sharpness from 1.7 m to 2.5 m.
2. Take the photo.
3. Press **Fn** again to return to your previous AF mode.

When you turn the camera off and on again, Preset MF stays on. In a Myset or in SCN, it is off, and it comes back when you return to the shooting mode where you turned it on. While [interval shooting](interval-shooting.md) waits for the next frame, pressing **Fn** doesn't change the focus mode.

<img src="../images/ui/preset-mf-live-view.png" width="320" alt="Live view in MF with PreMF 2m 1.7-2.5m at the top left">

Available distances are 1m, 1.5m, 2m, 2.5m, 3.5m, and 5m, followed by INF and Hyperfocal. Hyperfocal is the closest focus distance at which depth of field reaches infinity for the current aperture and focal length. A sharp zone that reaches infinity ends with `+` (for example `PreMF H 9.6m 4.8m+`).

## Tested lenses

| Lens | Setting | Sharpest at |
|---|---|---|
| M.Zuiko 17 mm f/2.8 | 2m | about 2 m (deep zone of sharpness) |
| M.Zuiko 40-150 mm at 40 mm | 1m | 1.02 m |
| M.Zuiko 45 mm f/1.8 | 2m | 2.0 m |
| M.Zuiko 45 mm f/1.8 | 1m | about 0.76 m |

Users also report that snap focus works with the following lenses:

- M.Zuiko 14-42 mm f/3.5-5.6 (first version)
- M.Zuiko 60 mm f/2.8 Macro

Users report that snap focus fails with these Panasonic Lumix lenses, so other Lumix lenses are likely to fail as well:

- 42.5 mm f/1.7
- 9 mm f/1.7
- 14-140 mm f/3.5-5.6
- 12-35 mm f/2.8

## Limits

- Only the **Fn** button supports **Preset MF**.

For implementation details, see the [snap focus design notes](../../experiments/2026-11-28-snap-focus/design.md) (sections 5.10 and 5.11).
