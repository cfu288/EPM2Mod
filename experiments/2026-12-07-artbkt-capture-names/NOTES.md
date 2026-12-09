# ART BKT while shooting: each JPEG records its own film simulation's name (2026-12-07)

GitHub issue #50: with ART BKT while shooting (Shooting Menu 2 → Bracketing → ART BKT, one shutter press writes one
JPEG per entry that is On), every JPEG records the same film name in EXIF ImageDescription. RAW Data Edit → ART BKT
names each JPEG correctly (camera, 2026-12-07: 130 JPEGs in `build/fw-test/fuji-films/`).

Labels: V verified (firmware bytes, emulator or harness run), I inferred, U unknown.

## 1. Acceptance criteria (written before the build)

"Film entry" = an ART entry to which the loaded look pack gives a film simulation.

| # | Criterion (what the photographer sees) | Check |
|---|---|---|
| C1 | Each JPEG of one ART BKT shutter press records the name of the film simulation it was developed with: the first JPEG the current Picture Mode's, then each film entry that is On its own | harness (§3); camera |
| C2 | A JPEG of the press developed with an Olympus art filter (or a Picture Mode row such as Natural) records Olympus's text "OLYMPUS DIGITAL CAMERA", as a single photo with it does, also when the current Picture Mode is a film | harness; camera |
| C3 | A single photo, RAW Data Edit (Current, Custom1, Custom2, ART BKT) and RAW files behave as today | desk (the code runs only in the bracket frame copy); emulator `artbkt-test`, EXIF blocks compared; camera |
| C4 | The ORF of an ART BKT press records what it records today: the current Picture Mode's name (the take's text from the template copy at the press, which frame 0 keeps) | I (§2); camera |
| C5 | Nothing else changes: menus (crawl), start-up, the update path; the byte diff is limited to this fix | crawl, boot-test, update-path-test, hookcheck, spec ops (§4) |
| C6 | With Debug Log On, the log has one record pair per bracket frame: the frame's index, its Picture Mode value, its ART entry and the text written | harness; camera |

## 2. Cause

| Item | Finding | Label |
|---|---|---|
| Template copy | Take setup 0x7E5A634B calls 0x7E7085B7 at 0x7E5A6352, which copies the whole EXIF template 0x605BA918 (17784 B) into the take, ImageDescription at +0x5A8 included. FILMNAME (T_GUI) keeps the template's text at the selected Picture Mode's name. The same take setup then calls the ART BKT composer 0x7E5A7591 (the frame list at take+17154) | V call graph `build/map/calls.tsv`, Ghidra C |
| Per frame | REC IMAGE bracket_update 0x7E7100D7 (message 0x100D) calls the frame copy 0x7E71099C at 0x7E710167 for frames 1 and on; message 0x200B (0x7E71A315) copies the take (0x7E710A2E) and calls it at 0x7E710A60. 0x7E71099C finds the frame by its value and copies its 18 bytes into the take: the Picture Mode value to +16479 (0x405F) and nine other fields. It does not touch +0x5A8 | V disassembly |
| So | Every JPEG of the press carries the text of the press: the selected Picture Mode's name. With a film selected that is "the first film's name" of the report; with Natural it is Olympus's text on every frame | V harness (§3, pinned build column) |
| RAW Data Edit | Its ART BKT loop sets the Picture Mode per frame (PMSET calls FILMNAME), and FIXDESC and RAWNAME copy the frame's name into the edit's work area +0x5A8 (0x7E9411AD, 0x7E9420CD). It does not use 0x7E71099C | V (`../2026-11-24-artbkt-production/NOTES.md` §1, `../2026-12-01-raw-edit-film-name/design.md`) |
| ORF | Frame 0 is never passed to 0x7E71099C, so the take keeps the template's text until frame 1. That the ORF of a RAW+JPEG press is written in frame 0's pass of the loop 0x7E712955, before frame 1's copy, is read from the loop's order, not shown | I |
| Photos that show the bug | None. No test folder under `build/fw-test/` or `.local/` holds an ART BKT press made with a build that names films: the only capture bracket, `build/fw-test/stock-films-bkt/` (2026-11-18, 13 JPEGs), predates the names; the other same-second groups are RAW Data Edit runs | V exiftool survey of 977 JPEGs |

## 3. Fix: spec `artbkt-names` (generator `gen/artbkt-names/`)

- Hook 0x7E710A13 (9 B, the found path of 0x7E71099C: the frame's last field and `bra` to the `retf`) → `jmp BKNAME`
  and 4 nops. BKNAME makes the two moves, runs FILMNAME's lookup on the take's new value (+0x405F): the 19-byte slot
  table, the store flag and the store records, read by the generator from FILMNAME's code in the base build. It
  writes the name over 31 spaces and a NUL, or Olympus's text, into the take's +0x5A8 with the stock text copy
  0x7E70B0F6, as FILMNAME does; logs `bkt_name` and `bkt_name_text`; and returns with `ret [d2,a2],8` (not `retf`:
  its own calls changed mdr). It writes nothing into the template, so the GUI's FILMNAME and BKNAME never share a
  buffer.
- Place, by what a mistake costs. The hooked function is in segment 1, so its routine must be early-loaded: a jump to
  segments 2 or 3 is a new early-to-late transfer, which `emulator/hookcheck.py` refuses (`docs/dev/load-order.md`
  §2). For the same reason BKNAME does not call FILMNAME (segment 3). Segment 1's proven free run 0x7E69ED32 has
  89 B; BKNAME needs 219 B. It goes into the exp shell's help printer 0x7E69E299 (237 B, `exp movie aeprm` without an
  argument), whose one call, at 0x7E69C4A7 in the exp shell 0x7E69C056, becomes 5 nops (V: `build/map/calls.tsv`; no
  pointer to it in `build/map/ptrs.tsv`; no branch target inside, the generator's check). The shell is not used on a
  camera (I, as `../2026-12-04-iso-low/NOTES.md` §9.4). A mistake in BKNAME stops an ART BKT press; it does not run
  at start or on the update path, so a card update recovers it.
- One late-loaded read: the store flag 0xBECB0FBE (segment 2 data). BKNAME runs only on a bracket frame, whose list
  the composer built in the same press, and the composer's hooks already enter late-loaded code (load-order §5, risk
  "10 hooks of the ART BKT frame composer"). So the read is safe by the same inference (I).
- Events 1283 `bkt_name` (frame.index, frame.value, frame.entry 0-11 or 255, frame.named; text = bytes 0-3) and 1284
  `bkt_name_text` (bytes 4-11). Dictionary `data/logdict/events-74b462f0a246a54f.json` (iso-low-4's and these two);
  its build id goes into the flush task's block header (2 × 4 B, as iso-low-play did).
- Size: 219 B of code, 5 B at the shell's call, 9 B hook, 8 B build id: 4 ops after iso-low-4's 31 specs. Build
  `data/builds/artbkt-names.json`, label 2026.12.25.

## 4. Checks (2026-12-07)

| Check | Result |
|---|---|
| `uv run epm2mod make artbkt-names` | free space PASS, boot-test PASS, update-path-test PASS; sha256 `31bbf9f8d17b605fa4d886944cb4c8e5b516d0cb2df46b0082e2d6691fb328eb` |
| `uv run epm2mod make artbkt-names --disable-ibis` | free space PASS, boot-test PASS (4 declared differences), update-path-test PASS; sha256 `89d8204320c73d8d4e70dbb9781ade352260c5f177fcbfc9c5ab5f70329740f5` |
| `uv run python emulator/hookcheck.py data/builds/artbkt-names.json` | exit 0: 62 transfers, 0 not in the pinned build |
| `uv run epm2mod lint artbkt-names` | 0 warnings |
| `scripts/harness.py` (function harness, both builds) | PASS, table below |
| `uv run python emulator/artbkt-test` on artbkt-names and iso-low-4 | PASS, PASS; the three saved JPEG heads byte-equal between the builds |
| `uv run python -m unittest discover -s cli/tests` | 367 OK, 6 skipped |
| `uv run epm2mod generate --check`; `gen/run.sh --check` | up to date; every generated spec as committed |
| Menu crawl `p-card-shallow`, iso-low-4 against artbkt-names | §4.1 |

Harness (`uv run python experiments/2026-12-07-artbkt-capture-names/scripts/harness.py`): a take whose text is the
selected Picture Mode's ("Velvia"), a frame list 101, 100, 102, 111, 115, 118, 120, 2, a store with ART 1 Portra 400,
ART 2 Velvia, ART 5 Superia 400, ART 11 Gold 200, ART 12 Nostalgic Neg. 1; 0x7E71099C called per value as
bracket_update calls it; FILMNAME run in the same image with prm_get giving the value. With the store flag set:

| Value (entry) | iso-low-4 | artbkt-names | FILMNAME for the value |
|---|---|---|---|
| 101 (ART 2) | Velvia | Velvia | Velvia |
| 100 (ART 1) | Velvia | Portra 400 | Portra 400 |
| 102 (ART 3, Olympus) | Velvia | OLYMPUS DIGITAL CAMERA | OLYMPUS DIGITAL CAMERA |
| 111 (ART 5) | Velvia | Superia 400 | Superia 400 |
| 115 (ART 11) | Velvia | Gold 200 | Gold 200 |
| 118 (ART 12) | Velvia | Nostalgic Neg. 1 | Nostalgic Neg. 1 |
| 120 (Watercolor), 2 (Natural) | Velvia | OLYMPUS DIGITAL CAMERA | OLYMPUS DIGITAL CAMERA |

With the flag clear, every frame gets Olympus's text, as FILMNAME. All 32 bytes equal FILMNAME's; the Picture Mode
byte and the 700 bytes of frame fields equal the pinned build's; d2, d3, a2, a3 and sp come back; each frame logs one
`bkt_name` and one `bkt_name_text` with its index, value, entry and the first 12 bytes written; `epm2mod log` decodes
them with the new dictionary (V harness).

### 4.1 Menu crawl and the sheet's paths

`emulator/boot/crawl-all.sh p-card-shallow build/iso-low-4.BIN build/artbkt-names.BIN`, then `crawldiff.py`: 465 of
466 screens equal; the other is the Firmware screen (EPM2Mod 2026.12.21 against 2026.12.25). Firmware errors and
crawl notes are the same on both (V emulator).

The sheet's paths, run with `emulator/emu-run build/artbkt-names.BIN play.mjs` on the P state with the staged look
pack on the card (V emulator): Custom Menu → J. Utility → DOWN ×5 (Eye-Fi is skipped) → Load Looks → RIGHT → DOWN to
Load → OK reads Loaded; DOWN → Debug Log → RIGHT → DOWN to On → OK reads On; Shooting Menu 1 → Picture Mode lists
ART 1 as Portra 400; the row under Picture Mode → Still Picture → RIGHT lists RAW, LF, LN, MN, SN, LF+RAW, LN+RAW;
Shooting Menu 2 → Bracketing → ART BKT → RIGHT → On highlighted → RIGHT opens ART BKT with Portra 400, Velvia,
Pale&Light Color, Gold 200, Superia 400, Pin Hole, Diorama, ..., then the Picture Modes down to Custom; MENU returns
to the Off / On panel with On highlighted, and OK makes ART BKT read On.

## 5. What only the camera shows

The lab cannot capture: the take setup, the composer, bracket_update and the JPEG and ORF writers do not run in the
emulator. The camera shows: C1 and C2 on real frames (that the JPEG writer takes +0x5A8 of the take after the frame
copy, I), C4 (the ORF), C6 on the camera, and that the press is not slower. The sheet is in the hand-over; the result
goes into `docs/camera-log/2026-12-07-artbkt-names.md`. Look pack: `uv run epm2mod films set -o
build/artbkt-names/card/EPM2LOOK.BIN --film ART1=portra-400 --film ART2=velvia --film ART4=gold-200 --film
ART5=superia-400` (sha256 `eaa49773…`). Set-up: Debug Log On, Load Looks, Picture Mode ART 1 (Portra 400), LN+RAW,
ART BKT On with Velvia, Pale&Light Color, Gold 200, Superia 400 On and every other row Off; one press in P.
Expected: one ORF and five JPEGs, Portra 400, Velvia, OLYMPUS DIGITAL CAMERA (ArtFilter Pale & Light Color),
Gold 200, Superia 400; the ORF Portra 400; four `bkt_name` pairs (values 101, 102, 103, 111). Analysis:
`uv run python experiments/2026-12-07-artbkt-capture-names/scripts/check_names.py build/fw-test/artbkt-names`.
