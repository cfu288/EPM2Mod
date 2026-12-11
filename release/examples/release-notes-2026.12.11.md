# Release notes: a draft and the owner's version (v2026.12.11)

Read this before you write release notes. The draft passed the writing checks. The owner rewrote it in two rounds,
and the second round is the example to follow. The checks measure the form of each sentence. They do not judge
whether the notes tell a photographer what changed for them.

## What the owner's version does

- It opens with one sentence that says what the firmware is.
- It sorts the changes into New in this release, Fixes, and For developers. The draft had no developer section.
- Each item starts with the feature's name in bold. Then it says what the reader does and what they gain.
- It compares a feature with the stock camera. A Myset on Fn toggles, where the stock camera made you hold the
  button.
- It states the limits that a user will meet. Unsaved Mysets stay hidden. Snap focus was tested on three Olympus
  lenses. Taking photos over USB is not supported.
- It drops detail that nobody asked for. An example is what a LUT file is.
- When you publish, link each feature to its guide. This copy leaves the links out.

## The draft

EPM2Mod is unofficial firmware for the Olympus PEN E-PM2. It replaces the art filters in the ART menu with film simulations, which give your pictures the colors of a film stock.

New in this release:

- [Mysets](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/mysets.md) let you switch to a saved set of shooting settings with one press. Set the Fn button to a Myset, and press Fn to switch to it. The next press switches back.
- Turn on the row Mysets for iAUTO in Custom Menu B to show your saved Mysets on the top menu, where iAUTO was. One tap on a Myset switches to it.
- [Snap focus](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/snap-focus.md) moves the lens to a distance you set in advance when you press Fn. You can then shoot at once, with no wait for autofocus.
- With [ART BKT](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/film-looks.md#usage), the camera saves one picture for each film simulation you select. Each picture now records the name of its film simulation. Pictures from RAW Data Edit record it too. You can see the name in the picture's Image Description in a photo editor.
- Nostalgic Neg., Classic Neg. and Bleach Bypass are new [film simulations](https://cfu288.github.io/EPM2Mod/films).
- When you choose film simulations in the installer, it shows which ART entry has each Olympus art filter. You can keep any of the 12 art filters.
- On the [Films page](https://cfu288.github.io/EPM2Mod/films) you can make a film simulation from a LUT file, the color file that video and photo editors use.

Fixes:

- The row LV Close Up Mode in Custom Menu D had the name of a different setting. It has its own name and help again.
- With Debug Log turned on, a USB connection to a computer could damage the SD card. This release fixes that.

## The owner's version

EPM2Mod is unofficial custom firmware for the Olympus PEN E-PM2.

**New in this release**

- **Mysets on Fn.** Assign a Myset to Fn to toggle it on with one press and off with the next (stock firmware required holding the button).
- **Mysets on the top menu.** Replace iAUTO on the top menu with up to four saved Mysets for faster switching. Enable Mysets for iAUTO in Custom Menu B. Unsaved Mysets stay hidden.
- **Snap focus.** Press Fn to drive the lens to a preset focus distance and shoot without waiting for autofocus. Tested on three Olympus M.Zuiko lenses; distance accuracy depends on the lens.
- **New film simulations.** Added Nostalgic Neg., Classic Neg., and Bleach Bypass.
- **Easier slot selection.** The website tool and installer show the default Olympus art filter for each of the 12 slots so you can keep stock filters alongside film simulations.
- **Bring your own LUT.** Fit a custom film simulation from a .cube LUT file on the Film Simulations page.

**Fixes**

- **ART BKT metadata.** Each JPEG now records the name of its film simulation in EXIF Image Description.
- **LV Close Up Mode label.** Fixed the LV Close Up Mode row in Custom Menu D, which previously showed the wrong setting name.
- **USB card safety with Debug Log.** Fixed SD card corruption after connecting the camera to a computer over USB with Debug Log turned on.

**For developers**

- **USB camera shell.** With the camera connected in USB Storage mode, `epm2mod camera run` reads settings, shutter count, lens identity, and battery state. `epm2mod camera snapshot` and `epm2mod camera diff` save and compare all camera settings. Taking photos over USB is not supported.
- **On-camera scripts.** Run automated test scripts from the SD card to press buttons, navigate menus, change settings, take photos, and dump screen memory.
- **Grouped CLI commands.** Developer commands are organized under build, repo, look, log, camera, script, and release.
