# The list of saved Mysets on the mode screen (GitHub issue #40)

Date: 2026-12-08. A candidate, not flashed. Base: `armed-2` (its code is `armed-1`'s, camera-tested 2026-12-08).
Build `myset-panel-1`. Labels: **V** verified (firmware bytes read here, or a lab run named here), **I** inferred,
**U** unknown. "Lab" is the emulator's boot lab: it draws the layers above the camera's picture and not the picture.

## 1. Why

`armed-2` passed its scripted camera test, and the owner's verdict on the screen was "as is it fails UX": on the place
of iAUTO the mode screen showed iAUTO's picture, the text line read "Myset1", and nothing said that there are several
Mysets or that up and down step through them. The owner's decision of 2026-12-08: a text-based presentation that a
user who never read the guide takes for part of the camera.

## 2. How the mode screen draws (V, read from the code and run in the lab)

| Fact | Where |
|---|---|
| The screen has a controller and a view. The controller (0x7EDFDA2A open, 0x7EDFDB2E update, 0x7EDFDC27 arrows, 0x7EDFDCC4 OK) writes data slot 99 `{u8 entry, u8 2, u8 help line shown, u8 flag, u16 help text}` and slot 10 (the picture's number) | code |
| The view is a panel of 20 widgets, built by 0x7ED557C1 from the pointer table at RAM 0x602B82E0; first refresh 0x7ED558BB, update 0x7ED559B3. Both end with the help line's update 0x7ED55B3D and a call of 0x7ED55C17, which is a lone `retf` | code |
| Widget 7 is the text line's dark bar (an image on the 4-bit shade plane), 18 its text, 17 and 19 two icons, 20 the MENU icon, 1 to 6 six touch columns 107 wide | records 0x7EF520DC..., lab |
| **Widgets 8 to 16 are nine text labels (type 0x8010, ids 372 to 380) that the builder hides and no stock code shows.** Their rectangles are the nine places of the picture: x 3, 108, 215, 322 (ART, iAUTO, SCN, movie), y 200; x 429, y 140, 211, 282, 353 (P, A, S, M); x 536 (SETUP); each 100 x 68. x is 40 less than on the 720-pixel screen | records 0x7EF5232C + 92 n, rectangles 0x7EF5203A + 16 n; lab: shown by a poked byte, they frame the nine places |
| A label's record: +36 and +37 the text's place (1, 1 = centred); +50 the frame (0 none, 1 a double line, 2 one light line); +52 0xFFFF = no background; +56 the background's palette number | lab: one byte poked per run |
| A label's text colour is a palette number, the first of three shades (4 and 22 white, 16 black, 1 yellow, 7 green); 0x7EDC1835 sets it. 0x7ED2D4D9 sets the background's palette number, 0x7ED2D510 the text, 0x7EDC1851 shows or hides, 0x7EDC18C8 moves the top, 0x7EDC19F4 sets the height | code, lab |
| The font has inline glyphs, written `@Annn@` in a text (nnn in hex). 0x2B to 0x2E are the badges **My1** to **My4** that live view shows while a Myset is on; 0x37 and 0x39 are an up and a down triangle (stock: "▼ Function") | lab: 128 glyphs drawn, `results/font-inline-glyphs-00-7f.png` |
| The Myset's stock name is longer than "Myset1" in 25 of the 34 languages ("Omat asetukset1", "Η Ρύθμισή Μου 1"): it does not fit a 100-pixel row | block 1, text 604 in every language blob |
| P, A, S and M are one place of the ring: left and right go to movie and SETUP, **up and down step P, A, S, M and wrap** (arrow table 0x7F00E13C: `{6, up 9, down 7, left 5, right 10}` ...). On every other stock place up and down do nothing | bytes |

## 3. What was built

With the row Mysets for iAUTO On, a Myset saved and the cursor on the place of iAUTO, the view shows the saved Mysets
as a column over that place, in the geometry of the stock P, A, S, M column (rows 100 x 68 at y 140, 211, 282, 353,
moved to iAUTO's x 108):

| State | The screen | Picture (`results/`) |
|---|---|---|
| Row Off, or no Myset saved | The stock screen: the place is iAUTO, with its text line | `row-on-0-saved-04-place.png`, `row-off-4-saved-04-place.png` |
| One Myset saved | One row on the place of iAUTO's picture (y 200), its badge, highlighted. No triangles: up and down have nothing to step to | `row-on-1-saved-place-with-text-line.png` |
| Two to four saved | A dark column with a thin frame: an up triangle, one row per saved Myset in order (badge My1 to My4), a down triangle. The row of the Myset that OK loads is light with a black badge; the others dark with a white badge | `row-on-2-saved-place-with-text-line.png`, `-3-`, `-4-` |
| Up or down | The highlight moves to the saved Myset before or after, and wraps, as on P, A, S, M | `row-on-4-saved-05-down-1.png` to `08-down-4` |
| The cursor on another place, the screen closed, live view | Nothing of the list: equal pixels to the row Off | `row-on-4-saved-10-scn.png`, `row-on-4-saved-12-live-view-after.png` |

The text line reads the Myset's stock name in the camera's language (Myset1; no stock text says what a Myset does:
the only text about Mysets besides the names is the Mode Dial Function help, "Set registered Mysets to the mode
dial.", which is wrong here).

Code: `gen/myset/panel.s`, 530 B in segment 2 in the bytes of the `sdk api` handlers p29 to p31 (681 B, 151 B left),
after the strict single-reference test of `gen/card-runner/mkspec.py`. Two call sites, both in the view (segment 3),
each 11 bytes in place: `call 0x7ED55B3D; mov a3,a0; call 0x7ED55C17` becomes `call PANEL` and four `nop`. PANEL calls
0x7ED55B3D and then shows or hides seven of the nine unused labels (8 the background, 9 and 10 the triangles, 12 to
15 the rows). Data: those seven labels' rectangles, frame and background in their records. No stock widget, record or
text is changed, and `myset-modescreen-2`'s code is not changed. `emulator/hookcheck.py`: section 6.

The log: event 2830 `myset_panel` each time the list is drawn (`list.shown` 1, `list.mysets` a bit per Myset listed,
`list.current` the highlighted one, `list.rows`) and once when it is removed (`list.shown` 0).

### The owner's seven points

| # | Point | How it is met, or what falls short |
|---|---|---|
| 1 | The camera's own visual language | Its text labels, its font's badges and triangles, palette colours of the stock set, the stock menus' light highlight with dark text. **Short:** the dark of the rows is palette 11 (0x44474C) and 12 (0x2E2F33); the text line's bar is 0x3A3A4E on another plane with its own palette, which a label cannot use. No word is drawn: the rows are badges |
| 2 | iAUTO's picture does not show | The column covers x 104 to 212, y 110 or more to 279 or more; iAUTO's place is x 108 to 208, y 200 to 268 (the stock label's rectangle). With one Myset the cover is x 104 to 212, y 196 to 272. **U:** how far the picture's highlight of the chosen place reaches beyond the label's rectangle: the lab has no picture. The camera grab cannot show it either (section 7) |
| 3 | Behaviour as the rest of the screen | One place with a column stepped by up and down, as P, A, S and M are on this screen (V, section 2). Separate left/right places were sized and not built: section 4 |
| 4 | The text line | The Myset's name alone: no stock text fits (above) |
| 5 | No leftovers | Lab: the place to the right after the list, live view after the screen and after OK are equal in every pixel to the same pictures without the list (`results/states.txt`). The labels are the view's own widgets: the screen removes them with itself. **U:** flicker, which a still picture does not show |
| 6 | Off means stock | Lab: every picture of the walk with the row Off equals `armed-2`'s, and with an empty settings store the ring equals Olympus's firmware. **Short:** "the code path is not taken" is not met: PANEL runs at each refresh of the view, reads the iAUTO record's mode (2 with the row Off) and returns after one virtual call that asks whether the background label shows |
| 7 | Empty states | None: stock. One: one highlighted row on the picture's place. Four: the full column, 110 to 451 of 480 lines |

## 4. Separate places for each Myset (sized, not built)

P, A, S and M are not separate left/right places on the stock screen: they are one place stepped with up and down
(section 2). So the built form already acts as P, A, S, M do. Places reached by left and right would need: the entry
table (9 x 12 B at 0x7F00E0D0) and the arrow table (9 x 6 B at 0x7F00E13C) moved and grown by up to four records
(about 190 B of data); the count 9 in four loops (0x7EDFDAD6, 0x7EDFDBB0, 0x7EDFDCAE, 0x7EDFDD7C), the two table
addresses in six instructions and the OK jump table's bound (0x7EDFDD10, entries 2 to 10) patched; the arrow records
written at each open for the saved ones (about 80 B of code); and the view's jump table 0x7EF526D4 (entries 2 to 10).
All late-loaded. It was not built because it changes working, camera-tested key handling for no gain in the stock
idiom: the ring would get up to four more stops between ART and SCN, and each would still need this drawn column or
tile, since no picture exists for them.

## 5. A picture tile of our own (learned, then stopped by the owner's decision)

| Finding | Label |
|---|---|
| `play_rom_load_pic` 0x7E94A4F5 takes a picture number, allocates 0x2B1C0 B, reads the resource (type 3) with 0x7E674F44 and decodes the buffer (header 0x7E944445, decode 0x7E9444D4): the decoder gets a pointer and a length | V code |
| The picture area's directory (0x41040000, 8192 B: a 32-byte head, then 16-byte records `{flash address, length, ...}`) is copied to RAM 0x6059A8B0 at start (0x7E674DF5); the reader 0x7E6753CC takes address and length from that RAM copy and reads the flash with 0x7E6756B5 | V code |
| So a record of the RAM copy could name any flash address, and the firmware image itself is in that flash (0x402C0020) | I: not run |
| The firmware has a write path into a picture area: resource type 5, "REGIST image" (0x7E675700, command "erase registed image") | V code; what else is there: U |
| The tiles' sizes and format, and whether the decoder takes a JPEG of ours | U |
| Each stock picture is the whole ring with one place highlighted. A Myset picture needs the ring's art, which the update file does not hold | V |

The camera script's two screen grabs bring back the play buffer table (part C), which may name the buffer of the
mode screen's picture. Nothing else of this was pursued.

## 6. Lab results and checks

`results/README.md` names the pictures, `results/states.txt` the pictures that are equal, `results/checks.txt` each
check with its exit status. Image: Disable IBIS, sha256 `c0c8b070e40d497242b3cfe7cb9f73e1751ed71105229fbb2314647a7b3abf9e`
(standard: `cbf8c8d567b7564a02d589b46085295f924115684dea16b7a7e3163264355118`).

| Run | Result |
|---|---|
| `scripts/states.sh`: the row Off, and On with 0 to 4 saved Mysets; the walk of `results/README.md` in each | every picture looked at: nothing cut off, nothing over the text line or the MENU icon, nothing left on another place or in live view. The comparisons of `results/states.txt` are all equal |
| `scen40.sh` A to J (`experiments/2026-12-07-myset-issue40`) | every line equal to armed-2's: the same loads, leaves and values |
| `scripts/myset-panel.src` by `script.py check` and `stage` (the lab state, a menu history, mode M) | PASS three times: myset40's expectations, the list's record at each of the four visits (`list.mysets` 15, `list.current` 1 to 4, `list.rows` 4), its removal on SCN and its return, and six grab writes with status 0. The PNG files made from the grabs equal the lab's screenshots in every pixel |
| The same staged script started by the stored arm (`experiments/2026-12-08-armed-start/scripts/armed.sh arm`) | the run starts with no key and ends; every criterion PASS but GRB (and B50, which is the camera's): **two of the six grab writes gave status 0x1418** (`EPM2S1C.BIN`, `EPM2S2B.BIN`), the same two with a wait of 1 s before each. `experiments/2026-12-07-sdk-api/NOTES.md` has this status from a second card write in one lab boot and puts it on the lab's card model (I); on the camera U. The run went on and the log was written |
| Menu crawl, Custom Menu units, against armed-2 | 2,431 screens, all equal |

## 7. What only the camera can show

1. The column over the real picture: whether anything of iAUTO's highlight shows around it, and the colours of
   palette 11, 12 and 19 on the real panel. The screen grab holds the layers of the list and not the picture, so it
   proves the list and not what shows around it: that needs a look at the screen or a photo of it.
2. Flicker when the cursor arrives or steps.
3. The start and the mode screen with code in p29 to p31, which never held code on a camera (the class has).
4. A touch on the place: the touch path was not driven in the lab (as before).

## 8. Known defects and doubts

- The badge is small in a 100 x 68 row (the font has one size of it).
- With one Myset saved the row is highlighted and has no triangles; nothing else tells it from a plain tile.
- The text line shows after the screen's own delay (2 s after open, 0.5 s after a move); the list shows at once.
- PANEL writes a `myset_panel` record at each refresh on the place (arrival, the text line's delay, each step): two
  or three records per visit in the ring of 512.
- Opened from a Myset, the screen puts the cursor on the mode from before (as `armed-2`): the list shows only after
  the cursor goes to the place.
- A grab write can fail with status 0x1418 (section 6). Then criterion GRB fails and a grab lacks a part; when
  `EPM2S2B.BIN` is missing, grab 2 converts with `EPM2S1B.BIN` (the same screen's palette).
- Every defect of `experiments/2026-12-07-myset-issue40/NOTES.md` section 8 that is not about the picture stands.

## 9. The camera run of myset-panel-1, the owner's photos, and version 2 (2026-12-09)

### 9.1 The camera run

`myset-panel-1` (Disable IBIS, sha256 `c0c8b070…abf9e`) ran on the owner's camera on 2026-12-09 with the staged
script, started by the stored arm. `script.py read`: 134 expectations PASS, 0 FAIL; every criterion PASS (PRE, C1 to
C11, PNL, GRB, B50, CUR). So on a real body (V camera): the code in p29 to p31 runs; the list's record names the four
Mysets and the highlighted one at each visit, its removal on SCN and its return; all six grab writes gave status 0
with a menu open (the two failures of section 6 were the lab's); the PNG made from the camera's grab 1 is the lab's
picture byte for byte, so the planes' addresses, the palette's RAM copy and its numbers are the camera's. The play
buffer table (part C) is all zero on the camera too: it does not name the mode screen's picture.

### 9.2 What the photos show (14 photos, `build/fw-test/myset-panel-1/owner-photos/`, not in the repository)

| Finding | Label |
|---|---|
| The labels ART, iAUTO (a white rounded box), SCN, the movie icon, P, A, S, M with their lines, SETUP, the pale strip of the chosen place, the chosen label's blue and the hint "P/A/S/M" with an up/down glyph are **in the picture** of each place: the lab's layers hold none of them, and their look changes with the picture (faded on movie's and SETUP's) | V photos, V lab |
| The picture is 640 wide and fills the screen, and the menu plane is 720 wide: a label's record x is plane x less 40, and plane x = picture x times 1.125. Version 1 took the stock labels' x as the picture's, so its column stood 26 to the right of the strip and left the edge of the blue "iAUTO" uncovered | V photos (rectified to 720 x 480: the dividing lines are at plane x 118, 237, 356; the P/A/S/M strip 475 to 600; the text line's bar 105 to 612, the label's rectangle says 106 to 616) |
| The places' columns are the view's six touch columns (widgets 1 to 6: picture x 0, 105, 212, 319, 426, 533). The place of iAUTO is plane x 118 to 240 | V records, V photos |
| The P/A/S/M column's letters stand at plane y 132, 232, 330, 430 with lines at 183, 282, 381 (87 wide, 20 in from the strip's edges): four cells of the 394 lines under the text line. The stock labels' y (140, 211, 282, 353) is not the picture's | V photos |
| "iAUTO" is at plane x 131 to 223, y 212 to 256 | V photos, within about 3 |
| The hint is at plane x 299 to 414, y 436 to 470: it ends 61 left of the strip | V photos |
| The label class has one text font and size: record +62 (0 to 32), +60 and +20 change nothing | V lab |

### 9.3 Version 2: `myset-panel-2` (spec `myset-panel-2`, code `gen/myset/panel2.s`)

| The cursor | The screen |
|---|---|
| On the place, two to four saved | The strip under the text line (plane x 118 to 240, y 86 to 480) is covered in white and split into one cell per saved Myset, in order; each reads My1 to My4 in plain text, the one that OK loads in blue, the others in gray blue, a thin gray line between cells (84 wide, 20 in). Right of the strip, at the hint's height, "My" and the font's up/down glyph |
| On the place, one saved | One cell over the whole strip with its name in blue, at the height of the other places' labels. No hint |
| On another place | A white label with black text My1 to My4 (the Myset OK would load) covers the picture's "iAUTO" (plane x 128 to 226, y 209 to 259). On movie's and SETUP's picture, which show the other labels faded: half-clear white with gray text |
| Row Off, or none saved | Stock |

All nine unused labels are used: 8 to 11 the cells, 12 to 14 the lines, 15 the hint, 16 the place's label. 652 B in
p29 to p31 (29 B left); the two call sites are version 1's. `myset_panel` now has `place.shown` none, list or label.

### 9.4 What still differs from the stock column

| Difference | Why |
|---|---|
| The letters are smaller and lighter than P, A, S, M | The stock letters are drawn in the picture. The label class has one font and size (9.2) |
| The strip is flat white 0xFEFEFE; the picture's has a soft gradient | The palette's other pale colours are 0xDAE4FD (blue) or half clear, which would let the blue "iAUTO" show |
| The chosen blue is 0x1374F7, lighter than the picture's (about 0x1846AB); the others are 0x808BA7 (picture: about 0xA2AEBD) | The nearest palette numbers that are the first of three text shades |
| The hint is right of the strip and reads "My"; the stock one is left and reads "P/A/S/M" | Left of this strip are the ART label and the MENU icon. No stock text says "Myset" alone in every language |
| The strip above the text line's lower edge (y 0 to 85) is the picture's | A fill there would cover the text line |
| The place's label is a square white box with regular text; "iAUTO" is rounded with bold text, and its tint follows the picture | A label is a rectangle. Two looks (plain, faded) stand for the eight pictures |
| The picture behind is iAUTO's (a hand holding a camera, a child in a field): it says "simple shooting", not "your settings" | The picture cannot change (section 5) |

### 9.5 Lab results and checks of version 2

Image: Disable IBIS, sha256 `2ffb3c42b329d792d3ba51141cf5cb51a5bc5fec305e239d7e2d0cf958d05b65` (standard:
`d6a84c9318a564ba374d192582a36ddb56fde5d24b0b045d81578141e770336b`). `results-2/checks.txt` has each check with its exit
status (all 0), `results-2/README.md` the pictures. Every picture of `scripts/states2.sh` was looked at (the row Off,
and On with 0 to 4 saved; 22 pictures a state): nothing cut off, nothing over the text line or the MENU icon,
nothing left in live view; 49 comparisons equal (row Off = armed-2; an empty store = Olympus's firmware; none saved
= row Off in every picture; live view after = before). `scen40.sh` equals armed-2's lines. The test script
`scripts/myset-panel-2.src` (version 1's, with the record's new names and the label expected on SCN) passes three
times, with six grab writes at status 0, and the grabs' pictures equal the lab's. The Custom Menu crawl equals
armed-2's (2,431 screens). hookcheck: 62 transfers, 0 new.

Only the camera can show: how the white fill sits on the picture's strip (the edges, and the seam at the text
line's lower edge), the label over each of the eight pictures, the hint's white text on the picture's field, and
whether the half-clear white of the faded label is half clear on the real panel.

### 9.6 myset-panel-3: version 2 with the log fix, for one camera run

`myset-panel-3` is `myset-panel-2` with `log-menu-4` in place of `log-menu-3` (branch `fix/log-film-stage-gate`: one
`film_stage` gate per CPU, 52 bytes in the kernel run, the gate of CPU 1 at PST+72) and `card-runner-7`. The two
changes share no byte (`tools/freespace.py` exit 0; the Myset code is in p29 to p31). Disable IBIS sha256
`b758ecf9edd179d238c6dfd43d77aa84b82484c3dcee280564a6f378c223ddd5`. `scripts/myset-panel-3.src` adds the gate's
camera check: it sets AF Mode to MF and Peaking to Red by their rows in Custom Menu A (after `set 291 0` and
`set 458 3`, the lab's values, so that each picker opens at a known item), waits 30 s in live view, and sets S-AF
again. LINES: the two settings read back and `pk_stats` was written 10 times or more (the lines showed). GATE:
`film_stage` was written at most 120 times in the 30 s (log-menu-3: about 365). Whether the lines show after the
menu sets MF is U until the run: LINES is the control. Checks: `build/myset-panel-3/checks.txt` (fast path; no crawl).

### 9.7 The camera run of myset-panel-3, and myset-panel-4 (2026-12-09)

**The run** (through the Raspberry Pi; `build/fw-test/myset-panel-3/`): end status 0; PRE, C1 to C8, C11, PNL, GRB,
B50 and CUR pass; both grabs equal the lab's. So version 2 of the Myset place and `log-menu-4` run on a real body (V
camera). The owner's verdict from seven photos: "Visually very good. Only issue minor is that on movie select iauto
can still be seen partially". The strip sits on the picture's strip and covers "iAUTO"; the plain label covers the
picture's box (photo 1). On movie's and SETUP's picture the faded label's half-clear white let the picture's box
show through ("iMy1O", photos 2 and 7): palette alpha is real on the panel (V camera).

**LINES failed, so GATE proved nothing.** After the key path `get 291` read 0. The GUI states of the camera's keys
equal the lab's at every operation, so the keys went the same way. Cause (V lab, I camera): the camera's AF Mode was
S-AF+MF, which is 291 = 0 with the flag setting 672 = 1 (prm 0x5011; C-AF+TR is 291 = 2 with 677, prm 0x6771). The
script's `set 291 0` left the flag, the picker opened on S-AF+MF, and two steps down from there wrap to S-AF. In the
lab the same keys from S-AF+MF give 291 = 0 and 672 = 0, as the camera read; from S-AF they give MF. `set 291 1`
alone is not reliable either: with the flag set the picker then opens on C-AF+TR. The script of myset-panel-4 sets
291, 672 and 677 to 0 first (three allowed values) and then uses the row; from both starts the lab gives 291 = 1 and
the focus mode in use (info 25) = 1. It ends with S-AF+MF by the row.

**myset-panel-4** = myset-panel-3 with the spec `myset-panel-4` in place of `myset-panel-2`: two bytes of the
label's colour table. The faded label (the cursor on movie or SETUP) is opaque pale blue white 0xDAE4FD (palette 19)
with gray blue text 0x808BA7 (20), in the same rectangle (plane x 128 to 226, y 209 to 259), which covers the
picture's box in photo 1. Why this pair: it is the palette's one opaque pale colour that is not white, so the label
reads as faded beside the pale labels on both pictures, and 20 is a text colour with its own three shades.
Disable IBIS sha256 `a8f50bb83201fd6273f5cb731ef9c1c3e7b680685b9709639f7b21455bda52da`. Lab: of the 143 pictures of
`states2.sh` 12 differ from myset-panel-3's, all of them the faded label. Checks: `build/myset-panel-4/checks.txt`.

`scripts/myset-panel-4.src` also dumps the whole screen at five stops (the cursor on the start mode, the Myset
place, SCN, movie, SETUP) with the parts of `experiments/2026-12-08-screen-grab/NOTES.md` section 6: 23 files,
18,334,496 bytes. The video pages (part E) are dumped at stop 1 only; part H (the memory table) gives the camera's
addresses when the picture is not where the lab has it. Unproven until the run: the opaque label's look on the two
pictures, that the lines show once MF is set, and the picture's addresses on the camera.

### 9.8 The camera run of myset-panel-4, and myset-panel-5: the row in Custom Menu B (2026-12-09)

**The run of myset-panel-4** (through the owner's Mac; `build/fw-test/myset-panel-4/`): 16 criteria PASS, 166
expectations, 234 s. LINES: AF Mode and the focus mode in use read MF, 38 `pk_stats` records in the 30 s. GATE: 0
`film_stage` records in them, so `log-menu-4`'s gate holds on the camera (V camera). The five whole-screen dumps
converted: `shot2png.py` found the JPEG in part D at each stop and took the shown video page as packed YUYV (mean
difference 0.4 to 0.8 of 255 against the JPEG), so the picture's addresses and layout are the camera's (V camera).
The opaque faded label covers the picture's box on movie's and SETUP's picture (`shot-4.png`, `shot-5.png`). The
owner: "screenshots look amazing".

**The owner's decision** after the review against the E-PL5 (`build/myset-epl5-review/REVIEW.md`): the row Mysets
for iAUTO leaves Button Function and becomes a row of Custom Menu B. Button/Dial itself, after Button Function, Dial
Function, Dial Direction and the lock row, where the E-PL5 has Mode Dial Function.

**That the list takes the row, as data** (V bytes, V lab):

| Point | Finding |
|---|---|
| The rows of Custom Menu A to K are one item table of 16-byte records `{group, text, setting, order, help, value list, flag}` with a parallel child list `{list, setting}`; the mod added eight rows to it before (`custom-menu-rows` to `-7`), one of them in the middle (Lowest S/S Setting) | the specs; camera-tested |
| Group B (1) has four rows at index 12 to 15: Button Function, Dial Function, Dial Direction, the lock row (setting 386). The new record `{1, 1511, 442, 3, 1511, 652, 0}` goes to index 16 and the child `(652, 442)` to the same index; the rows after it move one index down | the table of `custom-menu-rows-7` |
| What moved in memory: nothing new. The table (now 87 rows, 1,394 B) is where `custom-menu-rows-7` has it, in the handlers n13 to n26 (the strict test passes, n27 is not reached); the child list (88 entries) at 0x7EBF1FC0. Nine constants go from 85/86 to 86/87 (last index, count, the row-state array 172 -> 174 B, in RAM up to 0x606A31C5; the next object is at 0x606A32F0), and the .data word of group B's row count (0x7E8EE852) from 4 to 5 | `data/specs/custom-menu-rows-8.json` |
| The page: five rows on a page of seven, no scrolling; DOWN from the row goes on to group C as it did from the lock row; the picker is list 652's Off / On as before | lab pictures, `results-5/menu-before-after.png` |
| Both variants: the Disable IBIS variant's missing row is Image Stabilizer in Shooting Menu 2, not in this table; the B pictures of the two variants are equal in every pixel | lab |
| Button Function: `myset-modescreen-3` is `myset-modescreen-2` less the sub-item records 111 to 116 and panel 114's child list pointer, so both are Olympus's bytes; its pictures equal stock's in every pixel, both variants | lab |

**The help line** is the row's own name (text 1511). A Custom Menu row always shows a help box after a pause (in
Button Function the row had none); with help 0 the box is empty (lab). No free text id has room for a sentence in
every language, and 1354, the E-PL5's help of this row, is Preset MF's label at run time. A real sentence needs a
run-time text (code), which was not built.

`scripts/myset-panel-5.src`: the row is switched On at its new place; stop 6 (the B list, the cursor on the row) and
stop 7 (Button Function) dump the menu's layers (parts A and B); **BTN**: with Fn set to Myset1 (the value, then OK
on the picker of its row so that the menu commits it), Myset1 entered by the mode screen is left by one press of Fn.
The press is the key task's own (`ui key skey 11`, press, 0.3 s, release): the runner's key operation posts the key
event past the button's handler, and with it nothing happens (lab). With the lab's physical Fn the press leaves the
Myset on armed-2 and on this build. The probe CUR is left out (the script is 2047 of 2048 bytes). 27 dump files,
22,637,664 bytes; about 250 s.

### 9.9 myset-panel-6: a help sentence for the row Mysets for iAUTO (2026-12-09)

**The owner's decision** on myset-panel-5's help box (it read the row's name, section 9.8): the row gets a real
sentence before the flash. myset-panel-6 is myset-panel-5 with that one change.

**The sentence:** "Show saved Mysets on the mode screen in place of iAUTO.", on two lines as the stock help boxes
wrap ("Show saved Mysets on the mode" / "screen in place of iAUTO."). The owner's starting point was "Choose a saved
Myset in place of iAUTO"; the row does not choose a Myset, it makes the mode screen's iAUTO position offer the saved
ones, and the stock help texts of On/Off rows say what the setting turns on ("Set registered Mysets to the mode
dial.", the E-PL5's for its row; "Enable or disable movie effect in ... mode.").

**How** (V bytes, V lab):

| Point | Finding |
|---|---|
| No text id has room for a sentence in every language blob (section 9.8), so the text is written at run time: the film loader (`card-looks`) already points ids of its text table at English texts in the loaded language's table at the first GUI state of a session and after a language change; the rows Peaking, Lowest S/S Setting and Spot Metering get their texts this way | `gen/stock-films/loader.py`, camera-tested since `films-start-texts` |
| The id: 1512, the E-M5's Multi Function help of its second button, which no E-PM2 screen shows (as 1511, the row's label) | stock English text table |
| `card-looks-10` is `card-looks-9` with one more row in that text table; the code is the same but for the table's address and row count. The loader's three data areas are full (the third ends where `snap-focus` begins, 0x7EE54860; the generator's bound for it was 0x7EE548B0 and is corrected), so a fourth area is the bytes of the `sdk api` handler p32 (after `myset-panel-4`'s p29 to p31): the new text takes area 3's last bytes, and the text table (11 rows, 88 B) and the Picture Mode map (40 B) move to p32, 129 B at 0x7E9BB3FF of 349 with one byte of alignment; the handler's table word points at the stock stub, and the strict single-reference test passes for it | `tools/freespace.py`: USABLE-DATA |
| `custom-menu-rows-9` is `custom-menu-rows-8` with help 1512 on the row | one op differs |
| `card-runner-10` is `card-runner-9` with myset-panel-6's stamp; label 2027.01.09 | |

`scripts/myset-panel-6.src` is `myset-panel-5.src` with stop 6 waiting 3.5 s in place of 1 s: the help box opens
after the pause, and myset-panel-5's stop 6 dump came before it (`stop-6-b-list-lab.png` has no box). The script
keeps every criterion and its size.

**Checks** (`results-6/checks.txt`): both variants made with boot-test and update path PASS, hookcheck 0 new
transfers, free space PASS, the script PASS in three lab runs. In the lab the B list with the cursor on the row
shows the sentence after the pause, in English and in Deutsch (`results-6/help-before-after.png`: myset-panel-5 left,
myset-panel-6 right); only the box's text differs from myset-panel-5. The menu crawl of both builds is equal in all
2934 screens (it shoots before the help pause), and the 11 texts of the loader's table decode from the image as
written. The staged run's stop 6 dump shows the box (`results-6/stop-6-b-list-lab.png`).
