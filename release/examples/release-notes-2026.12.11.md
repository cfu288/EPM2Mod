# Release notes: a draft and the owner's rewrite (v2026.12.11)

Read this before you write release notes. The draft passed the writing checks. The owner rewrote it, and the release
published the rewrite. The checks rate the rewrite lower. They measure the form of each sentence. They do not judge
whether the notes tell a photographer what changed for them.

## What the rewrite does

- It opens with one sentence that says what the firmware is. The explanation of film simulations goes.
- It compares a feature with the stock camera, so the reader sees the gain. A Myset on Fn toggles. The stock camera
  made you hold the button.
- It states the limits that a user will meet. The top menu shows only saved Mysets, so with none saved nothing
  changes. Snap focus was tested only on Olympus lenses.
- It lists the film simulation name in ART BKT pictures under Fixes.
- It says what a change does for the user, not how the tool shows it. The look pack line says it is easier to see the
  default Olympus art filters and keep them.
- It drops detail that nobody asked for. An example is what a LUT file is.
- It adds a section for developers that the draft left out. It covers the USB commands, camera scripts and the
  grouped developer commands. Release notes list every change that a reader can use.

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

## The rewrite, as published

EPM2Mod is unofficial custom firmware for the Olympus PEN E-PM2. 

New in this release:

- [Mysets](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/mysets.md) let you switch to a saved set of shooting settings with one press. You can now bind the Fn button to toggle a Myset, and press Fn to toggle it back off. Stock firmware required you to hold it to keep it enabled.
- In the main menu screen you can replace iAUTO with up to 4 Mysets. Enable this in Custom Menu B. This should make it faster to switch in between them. The screen only shows "set" Mysets, so if you have zero set you won't notice any changes with this enabled.
- [Snap focus](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/snap-focus.md) moves the lens to a distance you set in advance when you press Fn. You can then shoot at once, with no wait for autofocus. Note this has only been tested on Olympus lenses and some lenses do not seem to be able to accurately focus to a distance as well as others.
- Nostalgic Neg., Classic Neg. and Bleach Bypass are new [film simulations](https://cfu288.github.io/EPM2Mod/films).
- When creating a look pack using the web tool or installer, it is now easier to see which Olympus art filters are default in each of the 12 slots and keep them instead of replacing them with our art filters.
- On the [Films page](https://cfu288.github.io/EPM2Mod/films) you can make a film simulation from a LUT file.

Fixes:
- We fixed a bug with [ART BKT](https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/film-looks.md#usage) where now the picture metadata now reflects the film sim used. 
- The row LV Close Up Mode in Custom Menu D had the name of a different setting, fixed.
- With Debug Log turned on, a USB connection to a computer could damage the SD card. This release fixes that.

For developers:
- The epm2mod command-line tool can read and send commands to the camera over USB, which is handy for automated testing and control. With the camera connected in Storage mode, epm2mod camera run reads its settings, shutter count, lens and battery. You can also use commands like `camera snapshot` and `camera diff` save every setting and show what changed between two snapshots. Note some things such as taking photos over USB are still not implemented.
- We've enabled developers to write custom camera scripts that run in camera automatically when enabled. Scripts can do many things such as "click" buttons, navigate menus, change settings, take pictures, and save screenshots. 
- The developer commands are grouped by namespace: build, repo, look, log, camera, script and release. 

Firmware: EPM2Mod 2026.12.11, sha256 `23f1e1a26b86f2312ed187e837a62ee4f22dca6617c53e07f2793c24b00fd688`. It is the camera-tested build (sha256 `1ea258a6775d1ded2930be0fdb7a136b1e000e5ad27c8f617d8a912a78c48873`) with the release's date on the Firmware screen.

