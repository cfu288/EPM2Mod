# Release stress test plan for v2026.12.11 (`myset-panel-14`)

Date: 2026-12-11. Target build: `myset-panel-14` (`v2026.12.11`, Disable IBIS sha256 `ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e` and standard sha256 `1ea258a6775d1ded2930be0fdb7a136b1e000e5ad27c8f617d8a912a78c48873`).

## Goal

Stress-test `v2026.12.11` with realistic adversarial flows a photographer can actually hit in normal use. This complements the happy-path release acceptance test in [docs/release-tests/myset-panel-14.md](../../docs/release-tests/myset-panel-14.md) without using artificial shell commands or destructive boot-loop tests.

Before starting:

1. Turn **Debug Log** On: **MENU → SETUP → Custom Menu → J → Debug Log → On**.
2. Keep the stock E-PM2 v1.6 BIN file on a spare SD card for recovery.
3. After each session, decode `EPM2LOG.BIN` with `uv run epm2mod log decode` and confirm zero firmware error events.

## Part 1 — Automated adversarial scripts (`stress-1.src` and `stress-2.src`)

Two camera scripts run five real-world negative and edge flows via the card runner:

- [stress-1.src](stress-1.src): Myset negative and partial-state flows (`UNSAVED`, `CONFLICT`, `PARTIAL`).
- [stress-2.src](stress-2.src): Preset MF mode guards and missing look-pack handling (`PMFMODES`, `MISSING`).

| Criterion | Script | Real user scenario | What it verifies | Failure means |
|---|---|---|---|---|
| `UNSAVED` | `stress-1.src` | Photographer binds **Fn** to an unsaved Myset (Myset1 after Reset) and presses **Fn** | Mode and Picture Mode stay unchanged; no `myset_press` activation | Missing saved-bit guard on button press |
| `CONFLICT` | `stress-1.src` | Photographer binds **Fn** to Myset1 and **◉ (Rec)** to Myset2, enters Myset1 via **Fn**, presses **◉**, then exits via **Fn** | Pressing **◉** while Myset1 is active does nothing; second **Fn** restores prior settings | Re-entry bug or corrupted prior-state latch |
| `PARTIAL` | `stress-1.src` | Photographer keeps **Mysets for iAUTO** On with only 2 saved Mysets (Myset2 and Myset4), loads Myset4 from the top menu, then resets all Mysets (0 saved) | Top menu shows 2 rows and loads Myset4; with 0 saved, stock **iAUTO** returns | Row-index or saved-bitmask mismatch in `myset-list` |
| `PMFMODES` | `stress-2.src` | Photographer presses **Preset MF** (**Fn**) while already in **MF** and while in **Movie** mode | Camera does not hang or corrupt focus mode and returns cleanly to live view | Missing mode guard in `snap-focus` |
| `MISSING` | `stress-2.src` | Photographer runs **Load Looks → Load** with no `EPM2LOOK.BIN` on the SD card | Camera refuses cleanly without freezing or crashing | Missing file-open error path in loader |

Run both in the emulator first (see `run_script` in [docs/dev/recipes.md](../../docs/dev/recipes.md#run_script)):

```sh
uv run epm2mod script check experiments/2026-12-11-release-stress-test/stress-1.src --build myset-panel-14 --disable-ibis
uv run epm2mod script check experiments/2026-12-11-release-stress-test/stress-2.src --build myset-panel-14 --disable-ibis
uv run epm2mod script stage experiments/2026-12-11-release-stress-test/stress-1.src /path/to/stage-1 --build myset-panel-14 --disable-ibis
uv run epm2mod script stage experiments/2026-12-11-release-stress-test/stress-2.src /path/to/stage-2 --build myset-panel-14 --disable-ibis
```

Delete `EPM2LOOK.BIN` from the test card before running `stress-2.src` so `MISSING` exercises the no-file path.

## Part 2 — Hands-on camera flows

The card runner cannot power-cycle the camera, swap lenses, turn the focus ring, or switch languages mid-test. Run these flows by hand (~10–15 minutes) and decode `EPM2LOG.BIN` afterward.

### 1. Power cycles, cold starts, and sleep/wake

- **Active Myset across power-off.** Save Myset1 (A mode, ART1 Portra 400, Peaking Red, Spot Metering On, Lowest S/S 1/125). Press **Fn** to enter Myset1 → take 1 photo → turn camera **OFF** → wait 10 s → turn **ON**.
  - *Expected*: Camera boots into Myset1 (`My1` shown) with all saved settings active. Pressing **Fn** exits back to pre-Myset mode and settings.
  - *Other result*: Drops out of Myset1 or loses pre-Myset restore values.
- **Cold boot after battery pull.** With ART1 (a loaded film simulation) selected and **Peaking Red** On in MF, remove the battery for **2 minutes**, reinsert it, and switch **ON** while **half-pressing the shutter** immediately.
  - *Expected*: Boots cleanly to live view with Portra 400 and peaking lines; `EPM2LOG.BIN` shows `seg_loaded` before `film_stage` and zero firmware errors.
  - *Other result*: Restart or 10-second delay indicates a segment load-order race.
- **Sleep and wake.** Set **MENU → SETUP → Custom Menu → J → Sleep → 1 min**. Enter Myset1 with the **Level Gauge** visible, wait for sleep, half-press shutter to wake, and take 1 photo.
  - *Expected*: Wakes cleanly in Myset1 with level gauge active.

### 2. Rapid burst + manual focus ring + peaking

- **Setup**: Set Drive to **Sequential H**, Quality to **RAW+JPEG**, AF Mode to **S-AF+MF**, Peaking to **Red**, Picture Mode to **Portra 400** (ART1).
- **Steps**: Shoot a 5-frame burst. While the card-write icon is still blinking, **turn the focus ring** immediately to trigger peaking/MF Assist, then half-press and shoot another frame.
- **Expected**: No freeze or restart; every JPEG and RAW saves cleanly with `Portra 400` in EXIF ImageDescription.
- **Other result**: Restart on focus-ring turn indicates a peaking heap save-guard regression.

### 3. Snap focus (`Preset MF`) with real lenses and manual overrides

- **Manual focus override.** Assign **Fn** to **Preset MF** (`MENU → SETUP → Custom Menu → B → Button Function → Fn Function → Preset MF`). Press **Fn** (2 m) → turn the focus ring to infinity → take 1 photo → press **Fn** again.
  - *Expected*: Exits cleanly back to prior AF mode and focuses normally on the next half-press.
- **No lens or manual lens.** Detach the lens (or mount an unchipped manual lens) and press **Fn** twice.
  - *Expected*: Shows `PreMF: no lens` (or fails gracefully) without hanging or leaving focus mode stuck.
- **Non-Olympus AF lens (if available).** Mount a Panasonic MFT lens and press **Fn** at 2 m. Record whether the lens drives to 2 m or refuses cleanly.

### 4. Look pack error handling and language switching

- **Truncated look pack.** Write a 100-byte truncated `EPM2LOOK.BIN` to the SD card root and run **MENU → SETUP → Custom Menu → J → Load Looks → Load → OK**.
  - *Expected*: Camera rejects the file; existing loaded film simulations stay intact; no freeze.
- **Restore all 12 Olympus art filters.** Write an `--olympus-filters` look pack and run **Load Looks → Load → OK**. Verify **MENU → ART** shows stock Olympus names (Pop Art … Watercolor) and a photo in ART1 records stock Olympus EXIF. Reload your normal look pack afterward.
- **Language switch.** With film simulations loaded, switch language (**MENU → SETUP → Setup Menu (wrench tab) → 言語** → Deutsch or 日本語 → back to English). Check Picture Mode, ART menu, and Custom Menu rows (`Peaking`, `Lowest S/S Setting`, `Spot Metering`, `Mysets for iAUTO`, `Load Looks`).
  - *Expected*: Film simulation names and added rows render cleanly without garbled text or crash.

### 5. Playback, Light Box, and RAW Data Edit

- **Light Box + zoom + return to shooting.** Enable **MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box → On**. In playback, press **INFO** until two photos appear, turn the control dial to zoom, pan with the arrow pad, press **OK** to move the right photo to the left, then half-press shutter to return to live view and take 1 photo.
- **ART BKT with stock + film simulations.** Enable ART BKT on one loaded film simulation and one restored Olympus art filter. Develop a RAW via Playback → **OK** → **RAW Data Edit** → **OK** → **ART BKT** → **OK** → **Yes** → **OK**. Select **No** at the Reset prompt, then shoot 1 live-view photo.
  - *Expected*: Film simulation JPEG records its film simulation name; stock filter JPEG records stock EXIF; next live-view photo uses the selected Picture Mode (not the last bracket entry).

### 6. Full camera Reset and standard (IBIS-enabled) variant

- **Full Reset.** With Mysets saved and EPM2Mod features enabled, run **MENU → SETUP → Shooting Menu 1 → Reset/Myset → Reset → Full** (or **Basic**), then power-cycle.
  - *Expected*: Camera boots cleanly and features can be re-enabled without stale state.
- **Standard IBIS-enabled variant (if a body with working IBIS is available).** Flash the standard `myset-panel-14` image (`1ea258a6...`), confirm IBIS stabilizes with no blinking IS icon, and run a quick smoke pass (Myset toggle, Preset MF, Peaking, Load Looks, 1 photo).
