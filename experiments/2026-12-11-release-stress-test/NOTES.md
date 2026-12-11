# Release stress test plan for v2026.12.11 (`myset-panel-14`)

Date: 2026-12-11. Target build: `myset-panel-14` (`v2026.12.11`, Disable IBIS sha256 `ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e`).

All available test bodies have disabled/broken stabilizers, so this plan targets the Disable IBIS variant only.

## Goal

Stress-test `v2026.12.11` with realistic adversarial flows a photographer can hit in normal use. This complements the happy-path release acceptance test in [docs/release-tests/myset-panel-14.md](../../docs/release-tests/myset-panel-14.md) without using artificial shell commands or destructive boot-loop tests.

## Prerequisites and safety

1. **Flash target build**: Camera must run `myset-panel-14` (Disable IBIS, `ee02e44f...`). Other builds (such as `usb-tools-2`) refuse release scripts.
2. **Stock recovery card**: Keep the stock E-PM2 v1.6 BIN file on a spare SD card.
3. **Save and restore your settings**: `stress-1.src` erases all four Myset banks (`Myset1`–`Myset4`) and changes **Fn Function**, **AF Mode**, and **Picture Mode**. Before starting Part 1, save your settings over USB with [before-flow.txt](../../tools/release-test/host/before-flow.txt); after Part 1 finishes, restore them with [restore.txt](../../tools/release-test/host/restore.txt). Re-save any personal Mysets afterward (`restore.txt` cannot restore Myset banks).
4. **Movie button precondition (freeze prevention)**: `stress-1.src` steps **◉ Function** (setting `48`) down 9 places from `REC` (`44`) to `Myset2`. Pressing **◉** when it is still mapped to movie recording outside live view can freeze the camera. [host/arm-stress-1.txt](host/arm-stress-1.txt) checks `Get_CameraInfo 48` == `44` over USB and refuses to arm if it is anything else. Do not arm `stress-1.src` manually without verifying setting `48` is `44`.
5. **Log verification rule**: In every check below, "zero firmware errors" means `epm2mod log decode <EPM2LOG.BIN> --json` contains zero `fw_error` events other than the two stock boot DMA codes (`0x19000C02`, `0x19000C03`), and zero gap markers (`gaps == 0`).

## Part 1 — Automated adversarial scripts (`stress-1.src` and `stress-2.src`)

Two camera scripts (~3 minutes of camera time total) test five negative and edge flows via the card runner:

- [stress-1.src](stress-1.src): Myset negative and partial-state flows (`UNSAVED`, `CONFLICT`, `PARTIAL`).
- [stress-2.src](stress-2.src): Preset MF mode guards and missing look-pack handling (`PMFMODES`, `MISSING`).

| Criterion | Script | Real user scenario | Programmatic assertion | Failure means |
|---|---|---|---|---|
| `PRE` | `stress-1.src`, `stress-2.src` | Starting state check | Live view (`0x5100`); `stress-1` also requires `48 == 44` (`REC`) | Wrong starting mode or `◉ Function` not on `REC` |
| `UNSAVED` | `stress-1.src` | Photographer binds **Fn** to an unsaved Myset (`Myset1` after Reset) and presses **Fn** | `myset_press` logs `press.myset == 1`, `press.outcome == refused_never_saved`; mode (`43`) and Picture Mode (`111`) unchanged | Missing saved-bit guard on button press |
| `CONFLICT` | `stress-1.src` | Photographer binds **Fn** to `Myset1` and **◉ (Rec)** to `Myset2`, enters `Myset1` via **Fn**, presses **◉**, then exits via **Fn** | `myset_press` logs `on` for `Myset1`, `refused_wrong_mode` for `Myset2` on **◉**, and `off` for `Myset1` on second **Fn**; `48` restored to `REC0` | Re-entry bug or corrupted prior-state latch |
| `PARTIAL` | `stress-1.src` | Photographer keeps **Mysets for iAUTO** On with 2 saved Mysets (`Myset2`, `Myset4`), loads `Myset4`, then resets all Mysets (0 saved) | 2-saved path logs `myset_panel place.rows == 2` with `place.mysets == 0x0A`, then `myset_mode mode.dial == 56` and `111 == 100`; 0-saved path logs `myset_mode mode.dial == 49` (stock **iAUTO**) and `mode.last == 49` on exit | Row-index or saved-bitmask mismatch in `myset-list`, or stock **iAUTO** fails to return |
| `PMFMODES` | `stress-2.src` | Photographer presses **Preset MF** (**Fn**) while already in **MF** and while in **Movie** mode | First **Fn** in MF logs `snap_drive target == 2000` and `get 25 == 1` (camera); second **Fn** leaves `291 == 1` and `0x5100`; **Fn** in Movie keeps `0x5300` and returns cleanly to `START` | Preset MF did not drive lens, or missing Movie mode guard |
| `MISSING` | `stress-2.src` | Photographer runs **Load Looks → Load** with no `EPM2LOOK.BIN` on the SD card | `get 449 == 1` and `card_task` logs `flags.mode == load` with `status == 0x7F033EC8` (`No file` in `myset-panel-14`) | `EPM2LOOK.BIN` was still on card, or missing file-open refusal path |

### Where the expected values come from

Each value is labeled verified (camera or firmware), emulator (measured in the boot lab on `myset-panel-14`, not yet on the camera), or inferred.

| Value | Used in | Source | Status |
|---|---|---|---|
| `card_task status 0x7F033EC8` = No file | `MISSING` | `script check` of `stress-2.src`, no look pack on the lab card | emulator |
| `card_task status 0x7F033ED8` = Bad file | Part 2, section 3 | `script check` with `--looks` set to a pack truncated to 100 bytes, a pack with format version 2, and a pack with its last byte flipped (bad CRC-32): all three logged this status and `449 == 1`; a valid pack logged `0x7EE411E8` and `store_ok == 1` (2026-12-11) | emulator |
| `myset_mode mode.dial == 49` = iAUTO | `PARTIAL` | `script check` of `stress-1.src`: OK on the iAUTO place with no saved Myset | emulator |
| `myset_panel place.rows == 2`, `place.mysets == 0x0A` | `PARTIAL` | `script check` of `stress-1.src` (a check with `rows == 3` fails) | emulator |
| `myset_start mode.dial == 53` after a start in Myset1, and no `myset_mode` | Part 2, section 1 | the lab's power-off and restart after a run that entered Myset1 with **Fn**: the restart logged one `myset_start` (dial 53, last 0) and no `myset_mode` or `myset_press`. The camera kept Myset1 across a power cycle on `myset-button-4` (docs/camera-log/2026-12-06-myset-button-4.md) | emulator |
| `snap_drive target == 2000` for 2m | `PMFMODES` | `script check` of `stress-2.src` | emulator |
| Spot Hilight exposes more than Spot Shadow | Part 2, section 6 | E-PM2 instruction manual (`manual_epm2_ENU.pdf`, metering section, PDF page 53): "Spot metering - highlight: Increases spot metering exposure"; "Spot metering - shadow: Lowers spot metering exposure" | verified (manual) |
| `ImageDescription` `OLYMPUS DIGITAL CAMERA` for a stock art filter | Part 2, section 3 | Olympus's default text; not read from a photo of this build | inferred |

### Running and checking Part 1

1. **Emulator check and stage**:

   ```sh
   uv run epm2mod script check experiments/2026-12-11-release-stress-test/stress-1.src --build myset-panel-14 --disable-ibis
   uv run epm2mod script check experiments/2026-12-11-release-stress-test/stress-2.src --build myset-panel-14 --disable-ibis
   uv run epm2mod script stage experiments/2026-12-11-release-stress-test/stress-1.src /path/to/stage-1 --build myset-panel-14 --disable-ibis
   uv run epm2mod script stage experiments/2026-12-11-release-stress-test/stress-2.src /path/to/stage-2 --build myset-panel-14 --disable-ibis
   ```

2. **Save settings before run 1** (camera connected in **Storage**, disk unmounted):

   ```sh
   uv run epm2mod camera run tools/release-test/host/before-flow.txt > /path/to/session/before-flow.log
   ```

3. **Run `stress-1`**:
   - Mount card, copy `/path/to/stage-1/EPM2CMD.BIN` to card root, delete any old `EPM2LOG.BIN`, record `card-before.txt`, unmount.
   - Arm over USB: `uv run epm2mod camera run experiments/2026-12-11-release-stress-test/host/arm-stress-1.txt > /path/to/session/stress1/arm.log`
   - Unplug USB, power **ON**, wait for three focus moves (end of run), power **OFF**.
   - Reconnect in **Storage** (unmounted): `uv run epm2mod camera run tools/release-test/host/after.txt > /path/to/session/stress1/after.log`
   - Mount card, copy `EPM2LOG.BIN` to `/path/to/session/stress1/`, record `card-after.txt`, unmount.

4. **Run `stress-2`**:
   - Mount card, copy `EPM2LOOK.BIN` from the card root to `/path/to/session/EPM2LOOK.BIN`, then **delete `EPM2LOOK.BIN`** from the card root (so `MISSING` exercises the no-file path), copy `/path/to/stage-2/EPM2CMD.BIN` to card root, delete old `EPM2LOG.BIN`, record `card-before.txt`, unmount.
   - Arm over USB: `uv run epm2mod camera run experiments/2026-12-11-release-stress-test/host/arm-stress-2.txt > /path/to/session/stress2/arm.log`
   - Unplug USB, power **ON**, wait for three focus moves, power **OFF**.
   - Reconnect in **Storage** (unmounted): `uv run epm2mod camera run tools/release-test/host/after.txt > /path/to/session/stress2/after.log`
   - Mount card, copy `EPM2LOG.BIN` to `/path/to/session/stress2/`, record `card-after.txt`, unmount.

5. **Restore settings after run 2** (camera connected in **Storage**, disk unmounted):

   ```sh
   uv run epm2mod camera run tools/release-test/host/restore.txt > /path/to/session/restore.log
   ```

6. **Power cycle (owner's hands)**: unplug the cable, switch the camera **OFF**, then **ON**, wait for live view, switch it **OFF** again, and plug the cable back in. Power-off rewrites the flash columns 3 and 4 of the settings table from the restored values ([tools/release-test/README.md](../../tools/release-test/README.md)).

7. **Read the settings after the power cycle** (camera connected in **Storage**, disk unmounted, a new USB session):

   ```sh
   uv run epm2mod camera run tools/release-test/host/final-read.txt > /path/to/session/final-read.log
   ```

   `check.py --flow` compares `before-flow.log` with `final-read.log` when that file exists, so the flash columns count.

8. **Put the look pack back**: mount the card, copy `/path/to/session/EPM2LOOK.BIN` to the card root, and unmount. Check that `sha256sum` of the card's `EPM2LOOK.BIN` equals that of the session copy.

9. **Verify verdicts and invariance checks**:

   ```sh
   uv run epm2mod script read /path/to/session/stress1/EPM2LOG.BIN experiments/2026-12-11-release-stress-test/stress-1.src --build myset-panel-14 --disable-ibis
   uv run epm2mod script read /path/to/session/stress2/EPM2LOG.BIN experiments/2026-12-11-release-stress-test/stress-2.src --build myset-panel-14 --disable-ibis
   uv run python experiments/2026-12-11-release-stress-test/check.py --run stress1 /path/to/session/stress1
   uv run python experiments/2026-12-11-release-stress-test/check.py --run stress2 /path/to/session/stress2
   uv run python experiments/2026-12-11-release-stress-test/check.py --flow /path/to/session
   ```

   Every line must print `PASS` and exit with status `0`.

## Part 2 — Hands-on camera flows (60–90 minutes)

The card runner cannot power-cycle the camera, swap lenses, lock an SD card, or interrupt a write mid-stream. Turn **Debug Log** On before starting (**MENU → SETUP → Custom Menu → J → Debug Log → On**), delete `EPM2LOG.BIN` between sections, and check each section's pass/fail criteria with `epm2mod log decode` and `exiftool`.

### 1. Power cycles, cold starts, and sleep/wake

- **Active Myset across power-off**:
  - Save `Myset1` (A mode, ART1 Portra 400, Peaking Red, Spot Metering On, Lowest S/S 1/125). Press **Fn** to enter `Myset1` → take 1 photo → power **OFF** → wait 10 s → power **ON** → take 1 photo → press **Fn** to exit → take 1 photo.
  - *Pass criteria*: `EPM2LOG.BIN` has 2 sessions; session 2 has `boot`, then `myset_start` with `mode.dial == 53` and no `myset_mode` before the **Fn** press, then `myset_press` `outcome == off`; zero non-stock `fw_error`; photos 1 and 2 have `exiftool -s3 -ImageDescription` == `Portra 400`, photo 3 does not.
- **Cold boot after battery pull**:
  - With ART1 (`Portra 400`) selected and **Peaking Red** On in MF, remove the battery for 2 minutes, reinsert, and switch **ON** while half-pressing the shutter immediately.
  - *Pass criteria*: `EPM2LOG.BIN` records `seg_loaded` before `film_applied` (`store_ok == 1`), `gui_state` reaches `0x5100` within 5 s of `boot`, zero non-stock `fw_error`.
- **Sleep and wake**:
  - Set **MENU → SETUP → Custom Menu → D → Sleep → 1 min**. Enter `Myset1` with **Level Gauge** visible, wait until screen sleeps, half-press shutter to wake, take 1 photo.
  - *Pass criteria*: `exiftool -s3 -ImageDescription` == `Portra 400`; `EPM2LOG.BIN` records `iso_frame` for the shot and zero non-stock `fw_error`. Restore **Sleep** afterward.

### 2. Rapid burst, focus ring, and rapid Fn presses

- **Burst + focus ring + peaking**:
  - Set Drive to **Sequential H**, Quality to **RAW+JPEG**, AF Mode to **S-AF+MF**, Peaking to **Red**, Picture Mode to **Portra 400** (ART1).
  - Shoot a 5-frame burst. While the card-write icon is blinking, turn the focus ring to trigger peaking, then half-press and shoot 1 more frame (6 frames total).
  - *Pass criteria*: 6 `.JPG` and 6 `.ORF` files added to `DCIM/`; all 6 JPEGs have `exiftool -s3 -ImageDescription` == `Portra 400`; `EPM2LOG.BIN` has 1 `boot` (no restart) and zero non-stock `fw_error`.
- **Rapid Fn presses (Myset toggle and Preset MF)**:
  - With **Fn** bound to `Myset1`, press **Fn** 6 times in ~2 seconds. Then rebind **Fn** to **Preset MF** (**MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function → Preset MF**) and press **Fn** 6 times in ~2 seconds.
  - *Pass criteria*: `EPM2LOG.BIN` shows matching `myset_press` `on`/`off` transitions (final state back to starting mode), `snap_drive` events without hang, 1 `boot`, zero non-stock `fw_error`.

### 3. Look pack error handling and mid-load interruption

- **Bad-version, bad-checksum, and truncated look pack**:
  - Stage three invalid `EPM2LOOK.BIN` files one at a time: (a) truncated to 100 bytes, (b) valid file with header version byte incremented by 1, (c) valid file with last byte flipped (bad CRC). For each, run **MENU → SETUP → Custom Menu → J → Load Looks → Load → OK**, then take 1 photo in ART1.
  - *Pass criteria*: For each file, `EPM2LOG.BIN` logs `card_task` with `flags.mode == load` and `status == 0x7F033ED8` (`Bad file`), zero non-stock `fw_error`, and `exiftool -s3 -ImageDescription` on the ART1 photo still matches the previously loaded film simulation.
- **Power loss or card removal during Load Looks** (use a disposable test SD card; keep stock BIN on a spare card):
  - Copy a valid `EPM2LOOK.BIN` to the test card root. Run **Load Looks → Load → OK** and immediately switch power **OFF** (or eject the card) ~0.5 s later while `Loading` is shown. Wait 5 s, reinsert card, power **ON**, take 1 photo in ART1, then run **Load Looks → Load → OK** to completion and take 1 more photo in ART1.
  - *Pass criteria*: Camera boots to `0x5100` without hanging (zero non-stock `fw_error`), first photo has either the previous or new valid EXIF `ImageDescription` (never garbage bytes), and the clean reload logs `card_task` with `flags.mode == load` and `flags.store_ok == 1`.
- **Restore Olympus art filters and language switch**:
  - Write an `--olympus-filters` look pack and run **Load Looks → Load → OK**. Take 1 photo in ART1 (`exiftool -s3 -ImageDescription` must equal `OLYMPUS DIGITAL CAMERA`, an inferred value). Reload your normal look pack afterward.
  - Switch language: **MENU → SETUP → Setup Menu (wrench tab) → W** (the second row; it shows only the language icon, which the manual calls W, "Changing the display language") **→ Deutsch → OK**, then the same row back to **English**. Confirm `EPM2LOG.BIN` logs `card_task` with `flags.mode == texts` and zero non-stock `fw_error`.

### 4. Interval shooting (Time Lapse) under interruption and low space/battery

- **Mid-run interruption**:
  - Enable **MENU → SETUP → Shooting Menu 2 → Time Lapse Settings → On** (10 frames, 1 s interval). Start the sequence and interrupt after 3–4 frames (press **MENU** or half-press shutter).
  - *Pass criteria*: Number of new JPEGs in `DCIM/` equals the number of `iso_frame` events in `EPM2LOG.BIN`; every JPEG parses cleanly with `exiftool`; camera returns to `0x5100` with zero non-stock `fw_error`.
- **Low card space / low battery mid-run**:
  - Fill a small test SD card so space remains for ~3 frames (or run on a nearly depleted battery). Start a 10-frame Time Lapse sequence and let it hit card-full or low-battery shutdown.
  - *Pass criteria*: All written frames before exhaustion open cleanly (`exiftool` exits 0 with no truncated-file warnings); camera does not freeze; after swapping to a card with free space / charged battery, camera boots cleanly to `0x5100` with zero non-stock `fw_error`.

### 5. Full or write-protected (locked) SD card

- **Write-protected (locked) card during ART BKT, burst, and Debug Log On**:
  - With **Debug Log** On and **ART BKT** On (2 entries), slide the SD card's physical write-protect lock switch to **LOCK**, insert the card, power **ON**, and press the shutter (single shot and Sequential H burst).
  - *Pass criteria*: Camera displays the card-locked warning without freezing or restarting, returns to live view (`0x5100`) when menus/shutter are released, and after unlocking the card and power-cycling, a normal ART BKT shot writes all expected JPEGs with zero non-stock `fw_error`.
- **Full card during ART BKT and burst**:
  - Fill a test SD card until only ~2 MB remains (less than a full ART BKT set or burst). Take an ART BKT shot and a Sequential H burst with Debug Log On.
  - *Pass criteria*: Camera stops cleanly with card-full warning without freezing; existing files on the card keep identical `sha256sum`; deleting the filler file restores normal shooting.

### 6. Lowest S/S Setting, Spot Metering, Preset MF lenses, Playback, and Full Reset

- **Lowest S/S Setting + Spot Metering**:
  - In **A** mode with ISO Auto, set **MENU → SETUP → Custom Menu → E → Lowest S/S Setting → 1/125**. Shoot 1 frame in indoor lamp light, where ISO Auto needs more than ISO 200 at 1/125 but stays below the High Limit of **ISO-Auto Set**.
  - Then set **MENU → SETUP → Custom Menu → E → Spot Metering → Spot Hilight → On** and **Spot Shadow → On**. Press **OK**, select the metering item in the right column, and choose **Spot Hilight**. Shoot 1 frame of a fixed target. Choose **Spot Shadow** the same way and shoot the same target from the same place.
  - *Pass criteria*: for the Lowest S/S frame, when its `exiftool -s3 -ISO` is below the High Limit, `exiftool -s3 -ExposureTime` is `1/125` or faster. When its ISO equals the High Limit, the frame proves nothing: shoot again in brighter light. The Spot Hilight frame has a lower `exiftool -s3 -LightValue` than the Spot Shadow frame (more exposure: the manual says highlight increases spot exposure and shadow lowers it; see the table of expected values). Zero non-stock `fw_error`.
- **Preset MF with manual override and unchipped / non-Olympus lenses**:
  - With **Fn** on **Preset MF** (2 m): press **Fn** → turn focus ring to infinity → take 1 photo → press **Fn** again → half-press shutter to AF. Detach lens (or mount unchipped manual lens) and press **Fn** twice. If a Panasonic MFT AF lens is available, repeat at 2 m.
  - *Pass criteria*: `EPM2LOG.BIN` logs `snap_drive` (`target == 2000`) with lens mounted, `obj_dst == -1` with no lens, camera returns to prior AF mode after second **Fn**, zero non-stock `fw_error`.
- **Light Box + RAW Data Edit ART BKT**:
  - Enable **MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box → On**. In playback, press **INFO** for two-up view, zoom, pan, press **OK** to swap, half-press to return to live view, shoot 1 photo.
  - Develop a RAW via Playback → **OK** → **RAW Data Edit** → **OK** → **ART BKT** → **OK** → **Yes** → **OK** → select **No** at Reset prompt → shoot 1 live-view photo.
  - *Pass criteria*: Developed JPEGs carry the exact configured film simulation `ImageDescription`; following live-view photo carries the active Picture Mode's `ImageDescription` (not the last bracket entry); zero non-stock `fw_error`.
- **Full Reset**:
  - Run **MENU → SETUP → Shooting Menu 1 → Reset/Myset → Reset → Full → OK → Yes → OK**, then power-cycle.
  - *Pass criteria*: Camera boots cleanly to `0x5100`, **Debug Log** and EPM2Mod features re-enable cleanly, zero non-stock `fw_error`.
