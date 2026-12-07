# ISO LOW

ISO LOW gives a photo one stop more exposure than ISO 200, as ISO 100 would. Use it for a cleaner picture with less
noise. In bright light it also lets you use a slower shutter speed or a wider aperture.

## Limits

- ISO LOW has 1.33 stops less highlight room in the RAW than ISO 200. Bright skies and lamps turn white sooner.
- ISO Auto never chooses ISO LOW. Set it yourself.
- Movies do not use ISO LOW. In movie mode the camera uses ISO Auto.
- Playback shows **ISO LOW**. **Rec View** right after a shot shows **ISO 100**.
- The photo's EXIF ISO reads 100.
- The EXIF GainControl tag matches the E-P5's and not the stock E-PM2's. At ISO 200 it reads Low gain up where the
  stock camera writes None.

## Setup

1. In live view press **OK**. Press **UP/DOWN** until the ISO strip shows. Press **LEFT/RIGHT** to **LOW** and press
   **OK**.

   <img src="../images/ui/iso-low-live-control.png" width="320" alt="The live control with LOW selected in the ISO strip">

2. Or go to **MENU → SETUP → Custom Menu → E. Exp/▣/ISO → ISO** and press **RIGHT**. Choose **LOW** with
   **UP/DOWN** and press **OK**.

   <img src="../images/ui/iso-low-menu-e.png" width="320" alt="Custom Menu E with the ISO list open at LOW">

If the menu has no Custom Menu tab (gears icon), enable it in **MENU → SETUP → Setup Menu (wrench tab) → Menu Display**.

## Usage

Live view shows **ISO LOW**. The camera meters one stop more light than at ISO 200. In A it doubles the shutter time,
for example 1/30 s where ISO 200 gives 1/60 s. The JPEG is as bright as at ISO 200. The camera keeps ISO LOW when you
turn it off.

For implementation details, see the [notes](../../experiments/2026-12-04-iso-low/NOTES.md) (sections 9 and 12) and
[ISO LOW on other Olympus bodies](../../experiments/2026-12-04-iso-low/BODIES.md).
