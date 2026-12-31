# Mysets by Lens

A Myset is a saved group of camera settings. Mysets by Lens links a lens to a Myset so the camera switches to the right settings whenever you attach that lens. For example, a 17mm lens can load your street settings, and a 45mm lens can load your portrait settings.

## Setup

1. Attach the lens and save your settings in a Myset as described in [Mysets](mysets.md#setup).
2. Go to **MENU → SETUP → Shooting Menu 1 → Reset/Myset** and press **OK**. Select that Myset and press **RIGHT**.
3. Select **Link Lens** and press **OK**. The Myset row now shows the lens, such as **Set 17mm**, and **Mysets by Lens** switches to **On**.

   <img src="../images/ui/myset-link-lens.png" width="320" alt="The Myset1 page at Link Lens with its help text">
   <img src="../images/ui/myset-lens-list.png" width="320" alt="Reset/Myset with Myset1 reading Set 17mm and Mysets by Lens On">

4. Repeat these steps for each lens you want to link.

## Usage

1. Set the camera to P, A, S, or M.
2. Attach a linked lens. The camera switches to its Myset, and live view shows the Myset name, such as **My1**. This also works when you change lenses while the camera is off or asleep.
3. To exit the Myset, press **MENU** and then **OK**.

An unlinked lens changes nothing: the camera keeps its current settings.

To remove a link, open the Myset page again, select **Unlink Lens**, and press **OK**. To stop switching while keeping your links, set **Mysets by Lens** to **Off** in **Reset/Myset**.

## Limits

- You can link a lens to only one Myset. Linking it to another Myset removes the first link.
- Resetting a Myset also removes its link, whereas saving new settings to it with **Set** keeps the link.

For implementation details, see the [Mysets by Lens notes](../../experiments/2026-12-26-lens-myset/NOTES.md).
