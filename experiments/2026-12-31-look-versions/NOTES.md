# Revisions of film simulations, and which firmware gets which (2026-12-31)

Evidence labels: V (verified: read from the code or a file, or run in the emulator), I (inferred), and U (unknown).

## 1. What a photographer gets

1. When I make a look pack on the website, I say which firmware my camera has, and I see only film simulations that work on it. If I say nothing, the page assumes the newest firmware.
2. When I come back to the website, it still has the firmware version that I chose.
3. When I use the installer with my camera connected, it reads the firmware version by itself.
4. When only my SD card is in the computer, the installer reads the version from the update file that it left on the card. If there is none, it asks me, and the newest version is already selected.
5. When I choose the wrong version, my colors can be slightly different. My camera still works, and it keeps the film simulations it has if it cannot read the new file.
6. When a film simulation gets better, I get the better one if my firmware supports it, and the older one if it does not.
7. When I update my firmware, the installer starts from the film simulations on my SD card, with my own LUTs. I can also install only the firmware. No screen speaks of versions of film simulations.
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

### Installer

#### What is built

The installer keeps its five steps and its screens. The owner decided on 2026-12-31 that almost nobody connects the camera to install, and that the screens stay similar to the existing ones. The Film simulations step now starts from the look pack on the SD card:

| On the card | The step starts from | When the user drops something of it |
|---|---|---|
| No look pack | The 12 default film simulations | – |
| Our film simulations | The same ones, with the record that fits the firmware | – |
| Own LUTs | The same entries. The LUTs go along unchanged | The old file stays on the card as `EPM2LOOK-1.BIN` |
| A damaged pack, or one of a later format | The 12 defaults | The old file stays on the card as `EPM2LOOK-1.BIN` |

The table shows the step after each event. `flow.table.test.ts` runs it for each of the four cards.

| Event | Start | Firmware | Film simulations | Build | Build failed | Install |
|---|---|---|---|---|---|---|
| Card in | Same | Same | Same | Same | Same | Same |
| Card pulled, or another card | Same | Same | Same, "Put the SD card back", build buttons off | Same | Same, Try again off | Same |
| Next, Back | Firmware | Start or Film simulations | Firmware | – | Start, Firmware or Film simulations | – |
| Use these, Write, or Firmware only | – | – | Build | – | Build (Try again) | – |
| Job ends well | – | – | – | Install | – | – |
| Job fails | – | – | – | Build failed | – | – |
| Server refuses | – | – | – | Start, with the reason | – | – |
| Reload while the server writes | Build | Build | Build | Build | – | – |
| Reload after the job | – | – | – | – | – | Install, until Home |
| Home | Start | Start | Start | Locked | Start | Start |

Home clears Disable IBIS, the choice of firmware, and the list. It keeps the card. A connected camera changes no screen. When only film simulations are written, its version decides which records are used.

#### Considered, not built: a plan read from the camera

The rest of the installer part is the record of a larger design with three steps and a plan for each state of the camera. **None of it is built.** Table A stays useful, because it says what a camera holds. Proof labels: **C** seen on a camera, **E** run in the emulator, **I** inferred from code, **U** unknown.

#### Charts

What the app does:

```mermaid
stateDiagram-v2
    state "1. Connect: camera or SD card" as Connect
    state "2. Your plan" as Plan
    state "Change film simulations" as List
    state "Put the SD card back" as NoCard
    state "Writing" as Write
    state "Write failed" as Failed
    state "3. On the camera" as Steps
    state "Checked: done" as Done
    [*] --> Connect
    Connect --> Plan: camera read, or card or zip chosen
    Plan --> List: Change film simulations
    List --> Plan: Done or Cancel
    Plan --> NoCard: card pulled
    NoCard --> Plan: card back, plan kept
    Plan --> Write: main button
    Write --> Failed: error, or card pulled
    Failed --> Write: Try again, card is in
    Failed --> Plan: Back
    Write --> Steps: files written
    Steps --> Done: camera connected again and read
    Plan --> Done: nothing to do (state 9)
    Steps --> [*]: Close
    Done --> [*]: Close
```

What the camera holds:

```mermaid
stateDiagram-v2
    direction LR
    state "Olympus firmware" as S0 {
        state "1a. No look pack in memory" as A
        state "1b. Look pack still in memory, not shown" as A2
    }
    state "Older EPM2Mod" as S1 {
        state "2. Nothing loaded" as B
        state "3, 4. Old film simulations" as C
        state "5. New film simulations" as D
    }
    state "Current EPM2Mod" as S2 {
        state "6. Nothing loaded" as E
        state "7, 8. Old film simulations" as F
        state "9. New film simulations" as G
    }
    A --> E: update
    A2 --> F: update, no Load Looks
    A2 --> G: update, no Load Looks
    B --> E: update
    C --> F: update
    D --> G: update
    B --> D: Load Looks
    C --> D: Load Looks
    E --> G: Load Looks
    F --> G: Load Looks
    G --> F: a later release has newer revisions
    E --> A: Olympus firmware
    F --> A2: Olympus firmware
    G --> A2: Olympus firmware
```

#### Table A. The camera

The ART menu follows one rule: **it shows the look pack in the camera's memory, or the Olympus filters if there is none. Only Load Looks changes that memory.** Each entry that a loaded pack leaves out shows its Olympus filter.

| State | How the user gets there | ART menu now | After the update only | After Load Looks | Main choice | Proof |
|---|---|---|---|---|---|---|
| 1a. Olympus firmware | Never had EPM2Mod | Olympus filters | Olympus filters | The new set | Firmware + 12 defaults | E |
| 1b. Olympus firmware, look pack in memory | Went back from EPM2Mod | Olympus filters | **The old set returns** | The new set | As 1a: the app cannot see it | E. Reset with Full does not clear it (E) |
| 2. Older EPM2Mod, nothing loaded | Installed, skipped Load Looks | Olympus filters | Olympus filters | The new set | Firmware + 12 defaults | E |
| 3. Older, old set | Loaded an earlier revision | The old set | The same set | The new set | Firmware + the same 12 in new versions | C for one update, E for 3 releases to 2 builds |
| 4. As 3, own LUTs | Loaded own LUTs | The old set, own LUTs | The same | New versions, own LUTs | As 3, own LUTs kept | E |
| 5. Older, new set | Loaded the newest revisions | The new set | The same set | – | Firmware only | E |
| 6. Current, nothing loaded | Updated from 1a or 2 | Olympus filters | – | The new set | 12 defaults | E |
| 7. Current, old set | Updated from 3, skipped Load Looks, or chose Firmware only | The old set | – | The new set | The same 12 in new versions | As 3 |
| 8. As 7, own LUTs | Updated from 4 | The old set, own LUTs | – | New versions, own LUTs | As 7, own LUTs kept | E |
| 9. Current, new set | Finished | The new set | – | – | Nothing to do | E |
| 10. Newer than the app | Used a newer installer | What was loaded | Not offered | Not offered | Get the newer installer | E for packs with an unknown revision |

**Properties that do not change the plan**

- Own LUTs in state 5 or 9: every catalog entry is at its newest revision, so nothing needs an update. The plan is that of 5 or 9.
- Mixed sets: an entry with an Olympus filter stays an Olympus filter.
- A revision that the app does not know counts as new. The app keeps it.
- An empty look pack in memory (the user loaded "all Olympus filters") is a choice. It gets the plan of 5 or 9, not the 12 defaults of 2 or 6. The app can tell them apart: state 2 has no pack in memory (I).

**The two kinds of state 5**

| Kind | On the older firmware | After the update | Proof |
|---|---|---|---|
| Written for the older firmware | Loads, looks as designed | State 7 if the new firmware has a newer revision, else 9 | E |
| Written for the new firmware, loaded before the update or after a failed one | Loads on all three releases. The memory of the 12 entries equals that of the same records without Natural's table, so the older firmware ignores the table | State 9 | E |

How far the greens of a film simulation that was fitted with the table are off without it is **U**: the test set the flag on records that were fitted without it.

**Do old film simulations still look the same after an update?** Yes, for this release. For the 12 default film simulations and a set with an own LUT, the memory of the ART entries is the same on all three releases, `raw-edit-colors-4`, and `natural-regions-1` (E). What the firmware then writes to the color hardware is the same on all of them and `next-release-3`, for 12 entries in 6 synthetic jobs (E, `film_blocks.py`, one hash). No photo was compared. The text may say that they stay the same. It must not say that they may render wrong.

**Events**

| Event | What the ART menu does | Can the app know? | Proof |
|---|---|---|---|
| Update done | No change, except 1b | After a reconnect | C one update, E |
| Update skipped | No change | After a reconnect | I |
| Update fails partway | – | No | U |
| Load Looks | All 12 entries change | After a reconnect | C, E |
| Load Looks before the update, on EPM2Mod | The new set, and it stays through the update | After a reconnect | E |
| Load Looks before the update, on Olympus firmware | Not possible: that firmware has no Load Looks text | – | E |
| Load Looks with a damaged pack, a newer format, or no file | No change | No | E |
| Card removed after Load Looks | No change | – | E |
| Battery out right after "Loaded" | The new set stays | – | E |
| Battery out while it saves | – | No | U |
| Another camera | Its own state | Only after its own reading | I |
| A second update later | The set stays, and becomes old if there are newer revisions | After a reconnect | E |
| Back to an older EPM2Mod | The set stays, without Natural's table | After a reconnect with 2026.12.29 | E |
| Back to Olympus firmware | Olympus filters, the set stays in memory | No | E |

The emulator starts the other firmware with the saved settings. It does not run the update itself. One real update on a camera kept the look pack byte for byte.

**Which states can the app tell apart?**

| Camera firmware | Mac, USB mode MTP | Windows, Linux, USB mode Storage, card only, zip |
|---|---|---|
| Olympus | "No version". The same answer as 2026.11.30 and 2026.12.11 | Nothing |
| 2026.11.30, 2026.12.11 | "No version": **1a, 1b, 2, 3, 4, and 5 are one state** | Nothing |
| 2026.12.29 | 2, 3, 4, and 5 apart, and 10 for an older app | Nothing |
| The next release | 6, 7, 8, and 9 apart, and 10 for an older app | Nothing |

2026.12.29 has the read operation and the same memory address (I, from its specs). The look pack was read over USB on `raw-edit-colors-4` only (C). If the version is read but the look pack is not, 2 to 5 (or 6 to 9) are one state: the plan is then that of "can't read", with the version known.

**States 3, 4, 7, and 8 have no users today.** Every catalog film simulation has one revision, and its record is the same in all three public releases (V). The first film simulation that gets a second revision creates these states.

**Disable IBIS.** The Firmware screen and the version over USB are the same with and without it. A camera with a broken stabilizer would get the standard firmware from every "update" plan. The patched bytes can probably be read over USB (I, not tried). Until then the plan has to show this choice itself.

#### Table B. The app

A **reading** is `{version, look pack}` of one connection. The app reads when a camera appears. The step from Connect to Your plan takes a copy, and **the plan uses only that copy**. A later reading never changes the screen: it can only add one line with a **Read again** button. Pressing it makes a new plan.

| Event | Connect | Your plan, Change film simulations | Writing | Write failed | On the camera | Checked |
|---|---|---|---|---|---|---|
| Camera plugged in | Reads it, then Your plan | Read. If the plan came from a card: "A camera is connected" and Read again | Nothing: not read during a write | Nothing | Read and compared with the plan (below) | Read again |
| Camera unplugged | "Connect the camera, or choose an SD card" | Nothing. The plan stays | Nothing (card in a reader). A write over USB fails | Nothing | Nothing: expected | Nothing |
| Another camera, or another reading | The new one counts | "This is not the camera in your plan" and Read again. The main button is off until the user selects Read again or unplugs it | The job goes on | As Your plan | "This camera does not have the new firmware yet" | Its own reading replaces the text |
| Version read, look pack not | Plan "can't read", version known | Nothing | – | – | "Updated" only | – |
| Nothing read, or no version | Plan "can't read" | Nothing | – | – | The steps stay | – |
| Webcam or tethering holds the camera | "Stop the webcam first" | Nothing | – | – | The steps stay | – |
| Card pulled | It leaves the list | "Put the SD card back", main button off, plan and list kept | The job fails: Write failed | Try again is off | Nothing: expected | Nothing |
| Card back | Back in the list | The line goes away | – | Try again is on | Nothing | Nothing |
| Another card | In the list | "Choose this card?" It is never chosen silently | Nothing | As Your plan | Nothing | Nothing |
| Card full or not writable | – | – | Write failed, the reason | Stays | – | – |
| Job fails | – | – | Write failed | – | – | – |
| Job done | – | – | On the camera | – | – | – |
| Main button pressed twice | – | One job | No second job | One job | – | – |
| Page reloaded | Connect | Connect, reading taken again. An edited list is gone | Writing: the server has the job | Your plan, from a new reading | **On the camera: the server still has the job** (today: Start) | Connect |
| Server restarted or closed | "EPM2Mod has closed" | Same | Same. The card may be incomplete | Same | Same. The page keeps the steps readable | Same |
| Back | – | Connect. From the list: Your plan | Off | Your plan | Off: the files are written | – |
| Home | Everything resets | Everything resets | Off | Everything resets | Everything resets | Everything resets |

**Home resets everything but the cards plugged in:** reading, plan, list, Disable IBIS, zip, chosen card, job. Today `restart` keeps `reached`, `films`, and `noStabilizer`. `noStabilizer` is a fault: the next camera gets Disable IBIS because the first one did. `reached` goes away, and `films` goes into the plan.

**The camera is connected again after the update**

| Reading | Text | Next |
|---|---|---|
| New version, and the planned set | "Your camera is up to date." | Checked |
| New version, another set, a set was planned | "The firmware is updated. Load your film simulations next." | Only the Load Looks steps stay |
| New version, Firmware only planned | "Your camera is up to date." | Checked |
| Old version | "The camera still has EPM2Mod 2026.12.29. Do the update steps again." | The steps stay |
| No version | Nothing | The steps stay |

This is a small addition: one reducer event and these texts. It uses the same reading as Connect, and every new firmware can be read. It works only on a Mac with USB mode MTP, so the written checks stay for everybody else.

**What goes away**

| Today | Then |
|---|---|
| `FLOWS.films` in `flow.ts`. Reached through "Film simulations only" in the Firmware step, the only way on Windows, Linux, and any Mac without the webcam part, which show no first screen with tools | Removed. States 6 to 8 get this plan by themselves. "Can't read" gets it under Other options |
| `looksFlow.ts`, the Film simulations tool | Removed. The card on the first screen opens the same flow |
| The Firmware and Film simulations steps, `customizing`, `reached`, `keeps` | Your plan |
| `canMake`, which ignores the card | One rule: the plan needs a zip, or the chosen card plugged in |
| `refused`, which goes to Start and loses the place | Write failed, with Back to Your plan |

**A look pack from before on the card.** The app reads `EPM2LOOK.BIN` before it writes. If the plan writes a set, the plan says that it replaces the file. With Firmware only, the file stays, and On the camera says: "Your SD card has an older look pack. Load Looks would load that one." In "can't read", this file is also the best hint of what the user loaded, and it can hold own LUTs that exist nowhere else. Proposal: start the list from it, and name it as the source.

#### How the files get to the camera

The plan says **what** to deliver (firmware, set). A separate field says **how**, so another way can be added without new screens.

| Way | Firmware | Set | Needs | Public releases |
|---|---|---|---|---|
| SD card in a reader | Yes | Yes, then Load Looks | A card reader | All |
| Zip | Yes | Yes, then Load Looks | The user copies the files | All |
| SD card in the camera, over USB (`Camera.write_card`, in the CLI as `install --camera`) | Yes, then the update on the camera | Yes, then Load Looks | A Mac, MTP, `usb-card-write` | 2026.12.29 |
| Film simulations over USB (`Camera.load_looks`): **waits for the owner's decision** | – | Yes. No Load Looks by the user | As above, plus the camera in live view, a card in the camera, and 45 s at most | 2026.12.29 |

`load_looks` needs no root in the Mac app: it uses the same helper as the webcam (I). It returns the set from before, which can be the undo. For the app it needs a server job that owns the camera, a state "Camera leaves during the load", and a rule for a camera that is not in live view. On 2026.11.30 and 2026.12.11 it cannot work: they have no USB operations. After a firmware update from these, it works, because the new firmware has them.

**The flow needs a decision here.** The app writes only to a card in a reader. A user who connects the camera by USB in step 1 still has to take the card out for step 2, unless the app gets the third way.

#### Your plan, for each state

`N` counts entries. The button names what it writes.

```text
1, or can't read ─────────────────────────────────────────
 Your plan
 We can't read what your camera has now.
   Firmware            EPM2Mod 2027.01.05
   Film simulations    Our 12 defaults: Portra 400, Gold 200, ...
 Load Looks replaces all 12 entries of your ART menu.
 [ ] My camera's image stabilizer is broken (Disable IBIS)
 [Write to the SD card]    Change film simulations
 Other options: Firmware only · Film simulations only · Olympus firmware

2 ────────────────────────────────────────────────────────
 Your camera has EPM2Mod 2026.12.29 and no film simulations.
   Firmware            2026.12.29 → 2027.01.05
   Film simulations    Our 12 defaults: Portra 400, Gold 200, ...
 [Write to the SD card]    Change film simulations
 Other options: Firmware only · Disable IBIS · Olympus firmware

3 ────────────────────────────────────────────────────────
 Your camera has EPM2Mod 2026.12.29 and 12 film simulations.
   Firmware            2026.12.29 → 2027.01.05
   Film simulations    5 get a new version, 7 stay the same
 [Write to the SD card]    Change film simulations
 Other options: Firmware only · Disable IBIS · Olympus firmware

4 ────────────────────────────────────────────────────────
 As 3, with:
   Film simulations    5 get a new version, 4 stay the same
                       2 of your own LUTs and 1 Olympus filter stay

5 ────────────────────────────────────────────────────────
 Your camera has EPM2Mod 2026.12.29 and the newest film simulations.
   Firmware            2026.12.29 → 2027.01.05
   Film simulations    Stay as they are
 [Write to the SD card]    Change film simulations
 Other options: Disable IBIS · Olympus firmware

6 ────────────────────────────────────────────────────────
 Your camera has the newest EPM2Mod, 2027.01.05, and no film simulations.
   Film simulations    Our 12 defaults: Portra 400, Gold 200, ...
 [Write to the SD card]    Change film simulations
 Other options: Install 2027.01.05 again · Disable IBIS · Olympus firmware

7 ────────────────────────────────────────────────────────
 Your camera has the newest EPM2Mod, 2027.01.05.
   Film simulations    5 get a new version, 7 stay the same
 [Write to the SD card]    Change film simulations
 Other options: as 6

8 ────────────────────────────────────────────────────────
 As 7, with the film simulations line of 4.

9 ────────────────────────────────────────────────────────
 Your camera is up to date: EPM2Mod 2027.01.05 and the newest film simulations.
 [Close]    Change film simulations
 Other options: as 6

10 ───────────────────────────────────────────────────────
 Your camera has EPM2Mod 2027.02.01. This installer is older: 2027.01.05.
 [Get the newest installer]
 Other options: Olympus firmware

Card pulled, any state ───────────────────────────────────
 Put the SD card back to continue.           (main button off)

Another camera, any state ────────────────────────────────
 This is not the camera in your plan.  [Read again]
```

#### Table C. Sentences about the camera

| Sentence | True because of | Keep? |
|---|---|---|
| "Load Looks replaces all 12 entries of your ART menu." | A, Load Looks (E) | Yes |
| "Your camera has EPM2Mod *date*" | The reading (C) | Yes |
| "... and no film simulations" | The reading: no pack in memory (I for 2026.12.29) | Yes, after one camera reading of 2026.12.29 |
| "N get a new version" | The reading and the catalog | Yes |
| "Stay as they are" (state 5) | A, update only (C once, E) | Yes |
| "Your camera is up to date" | The reading | Only after a reading |
| "Your SD card has an older look pack. Load Looks would load that one." | A, Load Looks loads the card's file (E) | Yes |
| "If you skip this step, your ART menu stays as it is" | False in state 1b | **No.** Use: "Your film simulations change only when you load them." |
| "Your camera's film simulations stay as they are" (today) | False in 1b, unclear when nothing was loaded | No, except in state 5 after a reading |
| "The ART menu after Load Looks" (today, a title) | A | Yes |
| "Install the EPM2Mod firmware and film simulations" (today, Firmware step) | False: it installs only the firmware | No |
| "A first install adds these film simulations" (today) | False | No |
| "Your camera already has EPM2Mod" (today, from a live fact) | Not proven after an unplug | No |
| Old film simulations "may no longer render correctly" | Disproved for this release (E) | No |
| "To reset the settings that EPM2Mod added" (restore step) | Does not clear the look pack (E) | Yes, but it must not claim to remove the film simulations |

#### Where the coordinator's charts and this design differ

1. `entry.mmd`, box "can't read": it holds more than state 1. On the two oldest releases and everywhere but a Mac, it holds all users.
2. `camera.mmd` has no 1b. An update from Olympus firmware can bring an old set back without Load Looks.
3. `entry.mmd` has no place for an own LUT with nothing to update, or for "all Olympus filters" by choice. Both follow 5 and 9.
4. `app.mmd` ends at the steps. A page reload there goes to Start today, although the server still has the job.
5. The list of Other options lacked Film simulations only. Without it, a user with the current EPM2Mod on Windows or Linux has to install the firmware again to change one film simulation.
6. Test builds carry a later date than the releases (`next-release-3` is 2027.04.01). A camera with a test build is state 10 for a released installer.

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
| `install` without `--film` | No look pack. The output names the command that writes film simulations |
| `inspect` on any pack | Names each film simulation. Only `--json` gives its revision. A pack with a newer format version is reported as one that this tool cannot read |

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

### What the ART menu shows in each state

`scripts/world_states.py` ran on 2026-12-31 from Olympus firmware and the three public releases to `raw-edit-colors-4` and `natural-regions-1`: 114 checks, all passed (V, in the emulator). It reads the 12 names of the ART menu as the app would, with a pack on the card before and after Load Looks, after each update, after the way back, and after a start with the battery taken out. `scripts/reset_probe.py` shows that Reset with Full leaves the stored look pack in place. `scripts/film_blocks.py` gives one hash for what six builds write to the color hardware: `5a6434363991369f` on all of them.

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
| Step 3 fails | An update changes the stored pack. Table A in section 4 is wrong |

Steps 1 to 4 passed on a camera with `raw-edit-colors-4` on 2026-12-31, and a real update from `next-release-3` kept the stored pack byte for byte (reported by the coordinator).

## 7. What novice reviewers found

In each round, a new agent with the persona of a photographer got only the screenshots and the tasks.

1. Round 1: nothing said that a new look pack replaces the user's own film simulations, the message about a film simulation that a version cannot use was far from the download button, and the way to newer film simulations was not clear. All three were changed.
2. Round 2: the list looked as if it showed what is in the camera. Its title is now "The new ART menu", and the installer says that it does not show the camera's film simulations.
3. Round 3: nothing important. Minor points stay open: the version list starts at the newest version, Add fills the first empty ART entry and not the highlighted one, and two Portra 800 names are cut off on a phone. The last two are older than this change.
4. Round 4, after the installer asks about EPM2Mod: the question did not say what to look for on the camera's Firmware screen, one action had two names, and "They replace all 12 entries" was unclear. All three were changed.

A check of the release builds also showed that a camera without a version is no proof of a first install. The installer therefore keeps the film simulations only when the camera gave its version, and asks in every other case.
