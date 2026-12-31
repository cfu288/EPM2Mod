# Revisions of film simulations, and which firmware gets which (2026-12-31)

Evidence labels: V (verified: read from the code or a file, or run in the emulator), I (inferred), and U (unknown).

## 1. What a photographer gets

1. When I make a look pack on the website, I say which firmware my camera has, and I see only film simulations that work on it. If I say nothing, the page assumes the newest firmware.
2. When I come back to the website, it still has the firmware version that I chose.
3. When I use the installer with my camera connected, it reads the firmware version by itself.
4. When only my SD card is in the computer, the installer reads the version from the update file that it left on the card. If there is none, it asks me, and the newest version is already selected.
5. When I choose the wrong version, my colors can be slightly different. My camera still works, and it keeps the film simulations it has if it cannot read the new file.
6. When a film simulation gets better, I get the better one if my firmware supports it, and the older one if it does not.
7. When I update my firmware, the installer can leave my film simulations alone, and then tells me how to get their newest versions.
8. When I made a film simulation from my own LUT, it works for every version that I can select. I do not have to make it again.
9. When my camera has Olympus's firmware or a very old EPM2Mod, the tool tells me to install the firmware first.

## 2. The rule for compatibility

**A look level, not a date.** A release gets its date when it is published, so a film simulation that needs the next firmware cannot name that date in advance. Test builds have invented dates in the future, so a comparison of dates gives them features that they do not have. Each film simulation therefore needs a *look level*, a number that counts what the camera reads from a look pack:

| Look level | What the camera reads | Firmware |
|---|---|---|
| 1 | Format version 1 up to byte 160, and the tone curves | EPM2Mod 2026.11.30, 2026.12.11, 2026.12.29 |
| 2 | Byte 161 too, Natural's color table | A build with the spec `natural-regions` (none is released) |

Users never see the level. They see the date that the camera's Firmware screen shows.

- **Catalog.** `fits` lists the fit files of a film simulation, oldest first. The position in the list is the revision number, and a new fit goes at the end. The level comes from the record itself (byte 161), so nobody has to state it.
- **Choice.** A tool takes the newest revision whose level the firmware has. With no such revision, it does not offer the film simulation.
- **Firmware list.** Nobody writes it, and it is not in Git. `records.released` makes it from the tags of the final releases: each date, with the level that the specs of the pinned build at that tag give. The builds of the website and of the installer page read it, and stop when the clone has no release tags. The installer's folder has no tags, so `release package` puts the list in its manifest. The installer also knows its own build, whose level it gets from the build's specs.
- **Dates that are not in the list.** The table below gives the level, and why it is safe.

| The camera shows | Look level | Why this is safe |
|---|---|---|
| A date before 2026.11.30 | 0: the tool refuses | Those builds kept film simulations in other ways, and most cannot load a look pack |
| A date between two releases (a test build) | That of the release before the date | A test build may read less than that release. The camera then ignores byte 161, and the colors differ slightly |
| A date after the newest release that the tool knows | That of the newest release or of the installer's own build | Releases only add. A later test build that reads less shows slightly different colors, as above |
| A test build with an invented date in the future, such as 2027.04.02 | As the row above | Same. If the build reads more than the tool thinks, it gets the older revision, which every firmware shows |
| No date (Olympus's firmware) | None: the selected version counts | Load Looks is not in its menu, so the file on the card does nothing |

In each row the worst case is slightly different colors. A pack that would do more harm than that has a higher format version, and the camera answers **Bad file**.
- **Own LUTs.** The fitter already fits each LUT without and with the table. The browser saves the best of both kinds, so one saved film simulation serves both levels. Its revision is 0, which means "not from the catalog". Records made before this change have 0 too.

### The look pack

- **Revision:** byte 162 of a color record, 1 to 255, or 0 for none.
- **No "made for firmware" field.** The camera would ignore it, and a tool can read each record's level from byte 161. Nothing would use the field.
- **When the format version must go up:** when an older camera, which ignores the reserved bytes, would do something other than show slightly different colors. Examples are a new record size, a new meaning of an existing byte, and a table that must not be read as the old one. Then the older camera answers **Bad file** and keeps what it has. A reserved byte that only refines the colors keeps version 1.

### Do the released loaders ignore the byte?

V, read from the committed specs: the loaders `card-looks-9` (2026.11.30), `card-looks-10` (2026.12.11), and `card-looks-11` (2026.12.29) have the same list of 30 copies from a record. The copies cover bytes 20 to 63, 64 to 160, and the curves from 164. `natural-regions` copies 64 to 161. The check before the copy reads the header, byte 0 (slot), and byte 1 (kind). The CRC covers byte 162, and the tools compute it over the written bytes. Section 5 has the emulator's result.

## 3. What tells the firmware version

| Source | What it gives | |
|---|---|---|
| The camera in USB mode MTP | The date, read from the running firmware. On macOS in the installer. A firmware without that operation (Olympus's, and the releases 2026.11.30 and 2026.12.11, whose builds have no `usb-tools`) gives nothing | V |
| `DCOLYMP/E1019999.BIN` on the card | The date inside the update file that the installer wrote. The install guide says you can leave the file on the card. It says what was last copied to this card. The camera has it only if the update was run, so the tools preselect it, say where it comes from, and never call it detected | V for the date in the file, U whether the camera runs it |
| EXIF of a photo | `Software` is `Version 1.6` for every build (V, checked on a photo from an EPM2Mod camera). `Image Description` has a film simulation's name, which gives no version | No use |
| `EPM2LOG.BIN` | An id of the log's dictionary, and only when Debug Log is On, which it is not for users | No use |
| `EPM2LOOK.BIN` | Says nothing about the firmware | No use |

A camera that gives no version gets the oldest one, 2026.11.30: every release reads a look pack for it. The order is: the camera, then what the user selected, then the card's update file, then the newest version. A new reading from a camera replaces an earlier choice, because it is a fact. A later choice by the user replaces a reading, because the next camera may not be connected.

## 4. Every event

"Version" is the selected firmware version, and "menu" is the 12 chosen ART entries.

### Website, Film Simulations page

| Event | Nothing chosen yet | Version chosen | Menu edited | A LUT is being fitted, or its result shows |
|---|---|---|---|---|
| Page opens | Newest version | The version from the last visit | The menu starts again from the likes, as today | The fit is gone, as today |
| Reload, or leave and come Back | Newest version | Same version | Same version. The menu starts again | Same version. Saved film simulations stay, an unsaved result is gone |
| User selects another version | It is used and remembered | Same | The menu keeps its rows, each with the revision for that version. A row whose film simulation that version cannot use shows its Olympus art filter, and the page names it. Selecting the first version brings it back | The fit goes on. The result shows the estimate for the selected version |
| Remembered version is no longer in the list | – | Newest version | Newest version | Newest version |
| Camera has a newer version than the page knows | The user selects the newest in the list. The pack works, because levels only add | Same | Same | Same |
| Camera has a version between two in the list | The page says to select the closest older one | Same | Same | Same |
| Camera is older than every version in the list, or has Olympus's firmware | The page says that Load Looks needs EPM2Mod and links to Install | Same | Same | Same |
| User selects a version that is too new for the camera | – | The pack loads, colors can be slightly different | Same | Same |
| Saved LUT from before this change | Offered for every version, it needs level 1 | Same | Same | – |
| Saved LUT that uses the table | Offered for every version, it has a record for each level | Same | Its row stays in the menu when the version changes | – |
| Browser storage is blocked | Newest version | The choice lasts until the page closes | Same | Same |
| Second tab selects another version | This tab keeps its own until a reload | Same | Same | Same |
| Two cameras | Select the other version and download again | Same | Same | – |
| Camera plugged in or out, card in or out | Nothing: the website cannot see them | Same | Same | Same |

### Installer, Film simulations

The version is shown while you choose the film simulations and while you choose the card.

| Event | Choose | Card | Write | Load on the camera |
|---|---|---|---|---|
| Camera connected, its version is read | It becomes the version | Same | The running job keeps its version. The next one uses the new | Same as Write |
| Camera's version is older than every release | Only the version, the message that it is too old, and **Update EPM2Mod**, which opens the firmware installer. No list | Write is off | The running job ends | Nothing |
| The card's update file is older than every release, and no camera was read | As the row above, and the version can be changed, because the camera can have another one | Write is off | The running job ends | Nothing |
| Camera gives no version (Olympus's firmware, 2026.11.30, or 2026.12.11) | Says so, and to install EPM2Mod if Load Looks is missing. The oldest version is selected, unless the user selected one, and the user can change it | Same | Nothing | Nothing |
| Camera's version is newer than the installer knows | It is used with the level of the newest version the installer knows | Same | Same | Nothing |
| Camera unplugged | The version stays: the card usually comes out of that camera next | Same | The job goes on | Nothing |
| Second camera with another version connected | Its version replaces the first one | Same | The next job uses it | Nothing |
| Card with an update file put in, no camera read, nothing selected | Its version is preselected. The text says that it comes from the card's update file, and how to check it on the camera | Same | – | Nothing |
| Card without an update file, no camera | The newest version is selected, and the user can change it | Same | – | Nothing |
| Card taken out | Back to the newest version if the version came from the card | Write is off | The job fails and says so, as today | Nothing |
| Another card selected | – | Its version, if no camera was read and the user selected nothing | – | – |
| User selects another version | As on the website | Not offered here: Back goes to Choose | – | – |
| Firmware written to a card in the same session | The earlier camera reading and the earlier choice are dropped: the camera will have another version after the update. The card's update file gives the new one | Same | – | – |
| Camera connected again after its update | Its new version is read | Same | Same | Same |
| Page reloaded | The camera and the card are read again. The menu starts again, as today | Same as Choose | The page shows the running job, as today | Starts at Choose |
| Back | – | To Choose, with menu and version kept | After a failure, to Card | – |
| Home, then the tool again | Menu and version kept | Same | Not possible while it writes | Menu and version kept |
| Look pack from an older tool, or for a newer firmware, is on the card | It is replaced when the user writes | Same | Same | – |
| A chosen film simulation is not for the version | Its row shows the Olympus art filter, and the page names it | Same | The server refuses a request that names it and writes nothing | – |
| Server stopped | "EPM2Mod has closed", as today | Same | Same | Same |

### Installer, firmware

| Event | Film simulations step | Install step |
|---|---|---|
| A connected camera reported a version, so EPM2Mod runs on it | **Keep the camera's film simulations** is the main button, beside Customize. No word about first installs | – |
| No camera is connected, or it cannot be read | "Does your camera already have EPM2Mod?" with two equal answers: "Yes, keep its film simulations" and "No, this is the first install", which writes the default ones. Customize stays | – |
| The connected camera gives no version | The same question. Olympus's firmware and two releases that can hold a user's own look pack answer alike (see below) | – |
| A camera with a version is connected while the question shows | The first row's screen replaces it | – |
| The camera is unplugged after it reported a version | The first row's screen stays | – |
| User keeps what is on the camera | No look pack is written, and a look pack on the card is not touched | Says that they stay, and how to get their newest versions later. This text waits for the camera test (section 6) |
| User takes the default ones or chooses others | A look pack for the installer's own build. The camera's version does not matter, because it changes with this install | Load Looks is a step, as today |
| Olympus's firmware is restored | No film simulations | As today |
| Only film simulations | As the Film simulations tool, with the same version reducer. If the firmware is too old, **Update EPM2Mod** goes back to step 2 with EPM2Mod selected | As today |

**Can the tool recognize Olympus's firmware over USB?** Not apart from 2026.11.30 and 2026.12.11 (I, read from the specs of both builds, not run on a camera). None of their patches changes a USB operation, the device information, or the version number 1.6, so the camera answers as with Olympus's firmware. The installer therefore asks.

### Command line, `films set` and `look pack`

| Event | Answer |
|---|---|
| `--firmware DATE` given | That version. No camera is asked |
| Camera connected in MTP | Its version |
| Camera connected, but its link is busy or it leaves while it is read | The card's update file, then the newest version. The output says which version was used and why |
| No camera, `--card` with an update file | The version in the file. The output says that it comes from the card's update file and names `--firmware` |
| No camera and no update file, or `-o FILE` | The newest version, and the output says so and names `--firmware` |
| Camera or `--firmware` older than every release | Refused with exit status 4. Nothing is written |
| Camera gives no version | The oldest version, and the output says why and names `--firmware` |
| Version that is not in the list | As in section 2 |
| Film simulation not for the version | Refused with exit status 4. The message names it and the firmware it needs. Nothing is written |
| Two cameras | Give `--firmware` for the one that is not connected |
| `install --film` | The level of the build that is installed. No detection |
| `install` without `--film` | No look pack. The output says how to get the newest versions of the film simulations |
| `inspect` on any pack | Shows the revision of each record that has one. A pack with a newer format version is reported as one that this tool cannot read |

## 5. What the emulator showed

`scripts/pack_versions.py` ran on 2026-12-31 on five builds: `light-box-dial` (2026.11.30), `myset-panel-14` (2026.12.11), `webcam-19` (2026.12.29), `next-release-3`, and `natural-regions-1`. Each look pack was loaded through Custom Menu, J. Utility, Load Looks, and the camera was then started again without the card. The script compares the memory of the 12 ART entries. Every check passed (V, in the emulator):

| Check | Level 1 builds (4) | `natural-regions-1` |
|---|---|---|
| A pack without revisions loads | Yes | Yes |
| The same pack with revisions 1, 2, 200, and 255 | The same memory | The same memory |
| The same pack with byte 161 on | The same memory | Only the flag of each entry differs |
| Format version 2 | Not loaded, and the old film simulations stay | The same |
| Update from each build to each later one, with no card | The names and the memory of the ART entries stay | – |

The first run of the script compared the memory without the start in between, and two rows differed. An ART entry that the new pack leaves out keeps old bytes in memory until the next start. The entry shows its Olympus filter, so nothing uses these bytes (I).

The emulator does not install the update: it starts the later build with the flash settings that the earlier one left. That the update itself does not touch these settings is inferred from the camera logs, where settings survived updates.

## 6. Camera test plan

The camera part joins the camera run of the RAW edits build, which already flashes from one build to another. It adds about 5 minutes and no flash. Two cases need a camera:

| Case | Why the emulator cannot show it |
|---|---|
| A real update keeps the stored look pack | The emulator starts the new build with the old settings. It does not run the update, which writes the flash |
| `films set` reads the version over USB, and a pack with revisions loads | The emulator has no USB link to a computer |

The other cases need no camera. The emulator shows that a revision leaves the memory of the ART entries the same, and that byte 161 changes nothing on level 1 builds. The camera run of `natural-regions-1` covers the color table in photos.

Needs: USB mode MTP and a settings snapshot. Run from this checkout with `PYTHONPATH=cli/src`. `S` is `experiments/2026-12-31-look-versions/scripts/camera_packs.py`. Steps 1 and 2 come before the flash of the RAW edits build, and steps 3 and 4 after it.

1. Run `uv run epm2mod films set -o PACK --film ART1=velvia-50 --film ART3=tri-x`. Expect `look pack for EPM2Mod` with the date on the camera's Firmware screen, and `read from the camera`. (1 minute)
2. Run `uv run python S load PACK BEFORE.bin`, then `uv run python S stored STORED.json`. Expect Velvia 50 in ART 1, Tri-X in ART 3, and Olympus names in the other entries. (2 minutes)
3. After the flash, and before anything loads a look pack, run `uv run python S stored STORED.json` again. Expect `ok   the same film simulations`. (1 minute)
4. Run `uv run python S load BEFORE.bin UNUSED.bin`. (1 minute)

| Result | Meaning |
|---|---|
| Step 1 names another version, or `newest` | The version is not read from the camera. The installer then asks or preselects, as without a camera |
| Step 2 fails | A pack with revisions does not load on a camera. Do not release revisions |
| Step 3 fails | An update changes the stored pack. The last commit of this branch and the button Keep are wrong |

If step 3 passes, merge the last commit of the branch: the installer's last screen and the guide then say that an update keeps the film simulations.

## 7. What novice reviewers found

In each round, a new agent with the persona of a photographer got only the screenshots and the tasks.

1. Round 1: nothing said that a new look pack replaces the user's own film simulations, the message about a film simulation that a version cannot use was far from the download button, and the way to newer film simulations was not clear. All three were changed.
2. Round 2: the list looked as if it showed what is in the camera. Its title is now "The new ART menu", and the installer says that it does not show the camera's film simulations.
3. Round 3: nothing important. Minor points stay open: the version list starts at the newest version, Add fills the first empty ART entry and not the highlighted one, and two Portra 800 names are cut off on a phone. The last two are older than this change.
4. Round 4, after the installer asks about EPM2Mod: the question did not say what to look for on the camera's Firmware screen, one action had two names, and "They replace all 12 entries" was unclear. All three were changed.

A check of the release builds also showed that a camera without a version is no proof of a first install. The installer therefore keeps the film simulations only when the camera gave its version, and asks in every other case.
