# RAW Data Edit records the film simulation it develops with: notes (2026-12-01)

Design and acceptance criteria: [design.md](design.md). Labels: V verified (bytes, emulator run), I inferred, U unknown.

## 1. Build

- Spec `data/specs/raw-edit-film-name.json`, generator `gen/raw-edit-name/` (`mkspec.py`, `rawname.s`). 69 B of code at
  0x7EBB2F00 (reclaim-space row 2, after ART BKT's free run start); hook 0x7E9420CD `cd4dfaf014` → `jmp RAWNAME`.
  FILMNAME 0x7EE53C11 and FN_PM 0x7EE53C26 are found by their bytes in the pinned build's specs (card-looks-8).
- A first assembly put the numeric call and jump targets into the instructions unrelocated (`call 0x7e941b1a` became a
  displacement of 0x7E941B1A). Every target is now a linker symbol (`--defsym`), and `mkspec.py` asserts the five
  targets and the hook's jump from objdump (V).
- Build `data/builds/raw-edit-film-name.json` = peaking-mf + this spec. sha256
  `6cee6cc82d16b514857c910ed222a45c63c035041199edb1486b8605ce2a8b33`.

## 2. Checks before the flash (all V)

| Check | Result |
|---|---|
| `uv run epm2mod make raw-edit-film-name` (free-space check) | PASS; FIRST CODE noted for the area (ART BKT's code in the same reclaimed area ran on the camera) |
| `emulator/hookcheck.py data/specs/raw-edit-film-name.json` | 4 transfers, 0 FAIL (segment 2 to segments 2 and 3) |
| `emulator/boot-test`, `emulator/update-path-test` on the image | PASS, PASS |
| `gen/run.sh --check`; `python -m unittest discover -s cli/tests`; `epm2mod generate --check` | as committed; 279 OK; up to date |

## 3. Emulator runs

Harness: `experiments/2026-11-20-raw-edit-art-bkt/scripts/artbkt.mjs` without `SYMS` (a plain RAW Data Edit with the
STANDIN stand-ins: the pictures are empty, the control flow, the EXIF block and the card write are the firmware's).
State: `emulator/mkstate IMAGE STATE p`; session 1 loads `EPM2LOOK.BIN` (ART1 Portra 400, ART2 Velvia; MENU → Custom
Menu → J → Load Looks → Load, the row reads Loaded); session 2 from that state: Shooting Menu 1 → Picture Mode → the row
(Natural, or 6 rows down: ART2 Velvia), OK; then Playback, OK → **RAW** → RAW Data Edit → **RAW Data Edit** → Current →
Yes → (Reset / No). The saved JPEG's EXIF block (APP1) is read with exiftool.

| Source RAW's ImageDescription | Picture Mode | Pinned build (peaking-mf) | This build | Template at the save |
|---|---|---|---|---|
| OLYMPUS DIGITAL CAMERA | ART2 Velvia (value 101) | OLYMPUS DIGITAL CAMERA | **Velvia** | Velvia |
| Portra 400 (the test RAW with its tag rewritten) | ART2 Velvia | Portra 400 | **Velvia** | Velvia |
| Portra 400 | Natural (value 2) | — | **OLYMPUS DIGITAL CAMERA** | OLYMPUS DIGITAL CAMERA |

- The developer's mode byte (+0x405F) was the Picture Mode value in each run (101, 2) (V).
- Every other EXIF tag of the edited JPEG equals the pinned build's (exiftool -a -u -G1, the whole block) (V): A6.
- The template held the selected Picture Mode's name at each save, so FILMNAME's restore works (V): A4 in the emulator.
- The first MENU screen (the top menu) draws blank in the emulator on both builds; the tabs and lists draw (V).

## 4. Acceptance criteria before the flash

| # | Status |
|---|---|
| A1 film entry → its name | pass (emulator) |
| A2 no film → Olympus's text, also from a RAW with a film name | pass (emulator) |
| A3 RAW of film X developed with film Y → Y | pass (emulator, source tag rewritten); camera |
| A4 photos after an edit keep the selected film's name | pass (emulator, template); camera |
| A5 JPEG edits unchanged | V desk (0x7E941747 does not pass the hook); camera |
| A6 other EXIF tags unchanged | pass (emulator) |
| A7 nothing else breaks | hookcheck, boot-test, update-path-test pass; camera smoke test |

## 5. Camera test

The test sheet is in the hand-over; the result goes into `docs/camera-log/2026-12-01-raw-edit-film-name.md`.
