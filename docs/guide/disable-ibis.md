# Disable IBIS

Some E-PM2 cameras have a broken image stabilizer (IBIS). On those cameras, the IS icon blinks when you turn the camera on. Disable IBIS turns off image stabilization everywhere on the camera so it starts faster without the blinking icon.

## Setup

In the graphical installer:

1. On **Choose what to install**, select **EPM2Mod**.
2. Open **Other options** and select **Disable IBIS**.
3. Continue through the rest of the installation steps.

<img src="../images/installer/other-options-stabilizer.png" width="560" alt="The installer's EPM2Mod choice with Other options open and Disable IBIS selected">

On the command line, add `--disable-ibis`:

```sh
uv run epm2mod install --card /path/to/card --disable-ibis
```

## Usage

You do not need to enable anything on the camera. **MENU → SETUP → Shooting Menu 2 → Image Stabilizer** is grayed out. The stabilizer option in Live Control is also grayed out.

<img src="../images/ui/image-stabilizer-gray.png" width="320" alt="Shooting Menu 2 with Image Stabilizer grayed out">

## Limits

- The camera has no image stabilization for photos or movies.
- The camera still makes a short noise when you turn it on.
- On a camera with a working stabilizer, this build disables stabilization. To turn it back on, install EPM2Mod again without `--disable-ibis`.

For implementation details, see the [Disable IBIS notes](../../experiments/2026-11-27-no-ibis/NOTES.md).
