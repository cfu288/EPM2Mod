# RAW Data Edit records the film simulation it develops with (2026-12-01)

Labels: V verified (firmware bytes, emulator run), I inferred, U unknown.

## 1. The problem

A photo taken with a film simulation records the film's name in EXIF ImageDescription (FILMNAME, card-looks). A JPEG
made with Playback → Edit → RAW Data Edit does not: it carries the source RAW's ImageDescription. So a RAW taken with
Portra 400 and developed with Velvia 50 says "Portra 400", and a RAW taken without a film and developed with one says
"OLYMPUS DIGITAL CAMERA" (TODO.md; `experiments/2026-11-20-raw-edit-art-bkt/NOTES.md` §8.1, V emulator and camera).

Cause (V, `experiments/2026-12-01-ghidra/NOTES.md` §9.1): `play_exif_get_default_raw` 0x7E941BC6 copies the EXIF
template (with FILMNAME's text at +0x5A8) into the edit's work area, then at 0x7E9420CD calls 0x7E941B1A, which copies
tags from the source RAW by the table at 0x7EBB8FCC. Entry 5 copies tag 0x010E (ImageDescription, 32 B) to +0x5A8.

## 2. Acceptance criteria

Each with how it is checked. "Film entry" = an ART entry that a loaded look pack gives a film simulation.

| # | Criterion (what the photographer sees) | Check |
|---|---|---|
| A1 | RAW Data Edit with a film entry as Picture Mode: the JPEG's ImageDescription is that film's name | emulator (JPEG saved, exiftool), camera |
| A2 | RAW Data Edit with a Picture Mode that has no film (Natural, a stock ART filter): ImageDescription is "OLYMPUS DIGITAL CAMERA", as a photo taken with it, also when the RAW was taken with a film | emulator, camera |
| A3 | A RAW taken with film X and developed with film Y says Y | camera |
| A4 | A photo taken after a RAW Data Edit records the film of the selected Picture Mode (the name for photos is not left at the edited RAW's) | emulator (template after the edit), camera |
| A5 | JPEG edits (resize, trim and the others) keep the source JPEG's ImageDescription, as today | V desk: they use 0x7E941747, not the hooked call; camera |
| A6 | Every other EXIF tag of the edited JPEG is as today (Make, Model, Software, Artist, Picture Mode, ArtFilter) | emulator: exiftool against the pinned build's JPEG of the same edit |
| A7 | Nothing that works today breaks: start-up, the update path, menus, film names on photos, Load Looks, peaking, interval, level gauge, Debug Log | hookcheck, boot-test, update-path-test, emulator menu screenshots; camera smoke test |

## 3. Design

- Hook: 0x7E9420CD, the 5-byte `call 0x7E941B1A,[d2,d3,a2,a3],20` → `jmp RAWNAME`.
- RAWNAME runs the replaced call, then reads the value the RAW is developed with (work area +0x405F: prm 0x9481, or prm
  0x9D11 when that is 6; ghidra NOTES §3), enters FILMNAME's lookup at FN_PM with it (FN_PM's frame set up the way
  FILMNAME's entry does), which writes that value's film name or Olympus's text into the EXIF template; copies the
  template's 32 bytes to work area +0x5A8; calls FILMNAME to put the template back to the selected Picture Mode's
  name; jumps to 0x7E9420D2.
- The flashed loader (card-looks-8) is not changed: FILMNAME and FN_PM are found by their bytes in the build's specs.
- Code in the free run of reclaim-space row 2 after ART BKT's code (0x7EBB2CEC-0x7EBB2FEC; segment 2, which the hooked
  function is in too).
- ART BKT: each frame's preview runs 0x7E941BC6 with +0x405F set to the frame's value (raw-edit-art-bkt NOTES §8.1,
  V emulator), so each frame gets its own name. The ART BKT build is not part of this change.

## 4. Unknowns

- U: whether the save uses the preview's work area, or builds it again without 0x7E941BC6. The emulator run of A1
  settles it (the saved JPEG's tag).
- U: whether play_exif_get_default_raw runs on the task that runs T_GUI (CA_MAIN). If not, a key press during an edit
  could let T_GUI's FILMNAME rewrite the template between RAWNAME's fill and copy (I: harmless, the edit would get the
  selected Picture Mode's name).
