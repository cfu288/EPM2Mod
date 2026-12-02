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

## 6. The candidate made again on light-box-dial (2026-12-02)

The pinned build is now light-box-dial, which has ART BKT (`raw-edit-art-bkt-3`). Its FIXDESC already gives a RAW Data
Edit → Current JPEG, and each ART BKT frame, the current film's name; Custom1 and Custom2 kept the RAW's text
(`../2026-11-24-artbkt-production/NOTES.md` §1). Build `data/builds/raw-edit-film-name-2.json` = light-box-dial's 26
specs + `raw-edit-film-name`, label 2026.12.02, sha256 `777205e16a8e97be3707b702215b30a536b030f0ab396ee02a94c6dc20c1dfca`.
`data/builds/raw-edit-film-name.json` (on peaking-mf, never flashed) stays as a record.

### 6.1 Overlap with ART BKT

| Item | Finding | Label |
|---|---|---|
| The spec on the new base | `gen/raw-edit-name/mkspec.py` writes `raw-edit-film-name.json` byte for byte as committed: card-looks-9 keeps FILMNAME at 0x7EE53C11 and FN_PM at 0x7EE53C26 | V |
| Bytes | No byte in common with any light-box-dial spec (the generator's check). ART BKT's code is 0x7EBB2AC4-0x7EBB2D18, RAWNAME 0x7EBB2F00-0x7EBB2F45; ART BKT's H3 is 0x7E9411AD, this hook 0x7E9420CD. All in segment 2 | V |
| Order | play_edit_raw_set_exif_default 0x7E94113F calls 0x7E941378 at 0x7E9411A8, which calls play_exif_get_default_raw 0x7E941BC6 (RAWNAME's hook) at 0x7E941389; FIXDESC (H3, 0x7E9411AD) runs after that call returns | V call graph (`build/map/calls.tsv`) |
| Double write | For command 146 (Current, and every ART BKT frame) RAWNAME writes the name for the developer's value (+0x405F), then FIXDESC writes the template's text, the name for the selected Picture Mode. Both are the same film: the developer's value is the selected Picture Mode (`developer: ... mode byte` in each run). FIXDESC's write is the last, so Current and ART BKT are as on light-box-dial. For Custom1 and Custom2 (147, 148) FIXDESC does nothing and RAWNAME's write stays | V emulator (6.2) |
| Change to the spec | None: the overlap is a second write of the same text, and the EXIF blocks of Current and ART BKT are byte-equal to light-box-dial's | V |

### 6.2 Emulator runs

Card of `emulator/artbkt-test` (PB130001.ORF with the ImageDescription marker "RAW IMAGE DESCRIPTION", look pack ART 1
Portra 400, ART 2 Velvia, Load Looks), P mode, Picture Mode Natural unless named. Custom1 and Custom2 settings: on the
list RAW Data Edit, the row → RIGHT opens the settings column; DOWN to the Picture Mode item, RIGHT through Natural,
Muted, Portrait, Monotone, Custom, ART 1 (the strip shows "Portra 400"), ART 2 ("Velvia"); then OK, Yes. The EXIF block
(APP1) is compared with exiftool (`-a -u -G1`, 385 tags).

| Run | light-box-dial | raw-edit-film-name-2 | Other tags |
|---|---|---|---|
| Current, Picture Mode ART 2 (value 101) | Velvia | Velvia | equal |
| Custom1, its Picture Mode ART 1 (100) | RAW IMAGE DESCRIPTION | **Portra 400** | equal |
| Custom2, its Picture Mode ART 2 (101) | RAW IMAGE DESCRIPTION | **Velvia** | equal |
| Custom1, its Picture Mode Natural (2) | RAW IMAGE DESCRIPTION | **OLYMPUS DIGITAL CAMERA** | equal |
| ART BKT, 12 entries (`emulator/artbkt-test`) | PASS: OLYMPUS DIGITAL CAMERA, Portra 400, Velvia | PASS: the same | whole EXIF block byte-equal |
| Custom1 with ART 1, Reset, then Current (Natural) | — | Portra 400, then OLYMPUS DIGITAL CAMERA (the template at the save: OLYMPUS DIGITAL CAMERA) | — |

The last run shows that after a Custom edit the name for photos is again the selected Picture Mode's (A4). The second
save of that run got the emulator's save error after the JPEG was written (a stand-in limit, section 8.3 of
`../2026-11-20-raw-edit-art-bkt/NOTES.md`).

### 6.3 Checks

| Check | Result |
|---|---|
| `uv run epm2mod make raw-edit-film-name-2` | free space PASS (FIRST CODE: 0x7EBB2F00 has not run code on a camera), boot-test PASS, update-path-test PASS |
| `emulator/hookcheck.py` on the spec and on the build | exit 0; build: 62 transfers, 0 not in the pinned build |
| `emulator/boot-test`, `emulator/update-path-test` on the image | exit 0, exit 0 |
| `uv run python emulator/artbkt-test data/builds/raw-edit-film-name-2.json` | PASS |
| `uv run epm2mod lint raw-edit-film-name-2` | 1 warning: first code |
| `gen/run.sh --check`; `epm2mod generate --check` | as committed; up to date |

Not shown in the emulator: the pictures (the stand-ins leave them empty), JPEG edits (A5), a RAW taken with a film
simulation on the camera.

## 7. Camera test and pin (2026-12-02)

`raw-edit-film-name-2` (`777205e1…`) on the working body, the hand-over's sheet: one RAW shot with ART 1, Picture Mode
ART 2 (Ektachrome). Current → Ektachrome, Custom1 with ART 3 → Pro 400H, Custom2 with ART 4 → Double-X, ART BKT →
Ektachrome first and one JPEG per film that is On with its own name, the next photo → Ektachrome. The Custom JPEGs look
like their films. V camera (camera log 2026-12-02-raw-edit-film-name-2). A1, A3, A4 and A7 (smoke) pass on the camera;
A2 (no film) and A6 are emulator only; A5 (JPEG edits) not tested. RAW alone is not offered with an ART Picture Mode,
so the RAW was shot RAW+JPEG. Pinned on 2026-12-02 with light-box-dial's no-stabilizer variant specs (variant made:
boot-test and update-path-test PASS, sha256 `2b5dc80b…`, not camera-tested). The generator's base is now the build's
other specs. The first candidate's description moved to `raw-edit-film-name.json` in this folder (a record; the load-order check refuses its peaking-mf specs against the pinned build).
