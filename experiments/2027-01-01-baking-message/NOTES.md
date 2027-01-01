# Two messages in RAW Data Edit (2027-01-01)

Two messages in RAW Data Edit: the box with the progress bar says "Baking" while the camera makes the preview, and "Out for delivery"
while it saves the JPEG. Both replace "Busy". The row Baking Message in Custom Menu J, below Load Looks, switches them off. The build is
`baking-1`, on top of `raw-edit-colors-9`. The generator is `gen/baking-message/`.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the firmware 1.6. "V emulator" ran in the emulator, which
does not run the image hardware and shows no photo. Nothing here ran on a camera yet.

## 1. Where the box gets its text

- The box is panel 4. Its text and its bar come from block 27 of the menu's data: a text number and a percentage (V code, V emulator).
- Each screen that shows the box writes that record itself. About 30 places write text 1364, "Busy". They share no routine that picks
  the text (V code).
- RAW Data Edit writes it at two places (V code, V emulator):

| Place | When | Change |
|---|---|---|
| 0x7EDF8076, in RawEditProcessCallback (0x7EDF7F60) | At each step of the bar, for the preview and the save | Jump to PROGRESS |
| 0x7EDFAA0D, in the save page (0x7EDFA9C1) | When the save starts | Jump to SAVE |

PROGRESS takes the page from (80,sp). Pages 611, 614, and 615 make the preview of Current, Custom1, and Custom2. Later pages save. TEXT
reads setting 531 and gives back 1364 when the row is Off.

Only English has new texts. In every other language both new text numbers point at that language's own text 1364.

## 2. The row

- Setting 531 holds the choice: 0 is On, 1 is Off. It is 0 in 40 settings backups of two cameras, so On is the default after an
  update too (V for these cameras).
- No row, no mode table, and no build used setting 531 (V code). A Myset does not change it, and neither does Reset (V emulator).
- The row has list 587 as its picker. In the stock firmware it held hours for setting 115, and no menu of this camera reaches it
  (V code).

## 3. Space

No command and no feature went away. Nothing is in the kernel range or in segment 1.

| Bytes | Where | What was there |
|---|---|---|
| 1,664 | 0x7EBF3000 to 0x7EBF3680, segment 2 | The two tables of `level-adjust-row`, which nothing read any more, and 12 bytes of `myset-button-2` between them |
| 712 | 0x7EFF7E80 to 0x7EFF8148, segment 3 | Olympus's table of Custom Menu items, which nothing reads since `level-adjust-row` |

Still free next to them: 256 bytes at 0x7EBF3680, 536 bytes at 0x7EFF8148, and 704 bytes at 0x7EBF1FC0, where the last list of rows was.

The 12 bytes, FIX, ran after M_FIX in segment 1. Both are copied into segment 2, and the one jump to M_FIX (0x7EC106B1, Mysets by
Lens) goes to the copy. M_FIX stays in segment 1 as bytes that nothing enters.

`tools/freespace.py` changed in two ways. A site that `pointer-waivers.tsv` explains now counts as explained in the check of operands
too. A spec that gives bytes back to stock and then writes them is no longer an overlap for the build below it.

## 4. Everything that the build changes, and who uses it

Against `raw-edit-colors-9`. "Outside" means outside RAW Data Edit.

| Bytes | Who reads or calls them | Effect outside |
|---|---|---|
| 0x7EDF8076, 6 B | RawEditProcessCallback. Four places give its address to a development: three for the slots of RAW Data Edit, and one in the code of ART BKT there (0x7EBB2C21) | None |
| 0x7EDFAA0D, 5 B | The save page of the slots (618, 619) | None |
| 0x7EBF3584, 252 B | The two places above, the Custom Menu (texts), and Mysets by Lens (M_FIX) | M_FIX and FIX moved, same instructions |
| 0x7EC106B1, 5 B | Mysets by Lens, when it corrects the film simulation after a Myset | Goes to the copy of M_FIX |
| 0x7EBF3000, 1,410 B, and 10 addresses in 0x7EDE9B9B to 0x7EDEA3F8 | The Custom Menu page only: its table of items | One more row in group J |
| 0x7EFF7E80, 712 B, and 11 words from 0x7EFFA820 | The Custom Menu page only: its list of pickers | The same |
| 9 numbers in 0x7EDE9AE5 to 0x7EDE9DCE | The Custom Menu page only: how many rows it has | The array of row states is 2 bytes longer, in free RAM |
| 0x7E8EE862, 2 B | The start values of the data: 10 rows in group J, which was 9 | The Custom Menu only. This word loads early, and only its value changed |
| 0x7F00BC8C, 16 B, and 0x7F014F40, 4 B | List 587 | None: no menu of this camera has it |
| Texts 1386, 1421, 1482, 1813 in 34 languages | No menu of this camera shows them. No instruction loads them as a text and no table of the menus has them | None found |
| Setting 531 | TEXT, and the Custom Menu row | None found |

Unchanged: text 1364, panel 4, and the shared routines 0x7ECEF667, 0x7EDCCEB8, and 0x7EDC5D2D.

ART BKT in RAW Data Edit shows the messages too, because it runs through the same callback. The first preview says "Baking". From Yes
until the last JPEG, the box says "Out for delivery", also while the camera develops the next frame (V emulator).

## 5. Checks

| Check | Result |
|---|---|
| The box in JPEG Edit: Shadow Adj, Aspect, Black & White, Resize | "Busy" (V emulator) |
| The box of All Erase | "Busy" (V emulator) |
| JPEG Edit after a RAW edit that was saved, left with No, or failed | "Busy" (V emulator) |
| The box in Japanese and Spanish | The language's own text (V emulator). The other 31 languages: V code |
| Baking Message Off: every screen of a RAW edit, pixel by pixel | The same as on `raw-edit-colors-9` (V emulator) |
| Baking Message On: the first 64 KB of the JPEG | The same bytes as on `raw-edit-colors-9` (V emulator, whose pictures are empty) |
| Reset Basic and Full, loading a Myset, power-off | The choice stays (V emulator) |
| Every menu screen, against `raw-edit-colors-9` | Only the new row and the two rows below it in group J differ (V emulator) |
| Every emulator case of every feature, four starts each | 1,431 pass, 9 skipped (V emulator) |
| The start and the firmware update, both images | The same as stock (V emulator) |
| The pixels of a real photo | U, the case `on_the_camera` compares them |

Text 1364 is loaded at 37 places. The build changes two of them, 0x7EDF8076 and 0x7EDFAA0D. At the other 35, every byte up to 64 bytes
before and after is the same as on `raw-edit-colors-9`, so each still writes 1364 into its own record (V, byte comparison). Fifteen of
them are JPEG Edit (0x7EDF9096 to 0x7EDFA449).

All Erase ran and uses one of the next 15 places. The other 14 did not run: 0x7ED0D3E7, 0x7EDE1C14,
0x7EDE4442, 0x7EDE46F5, 0x7EDE494D, 0x7EDE4B14, 0x7EDE4CEC, 0x7EDE99E1, 0x7EDEF6DD,
0x7EDEF7AC, 0x7EDEFB7B, 0x7EDFAC86, 0x7EDFAFAE, 0x7EDFB35E, and 0x7EDFB4FE. Movies, copying, and the PENPAL and print screens are among
them (I).

The card was never full in a test. The failed edit stands in for it.

The Debug Log has no event for the messages, so that a development writes the same log as before.

## 6. More screens later (estimate)

| | Shadow Adj | Aspect, Black & White, Sepia, Saturation, Resize | Trimming, Redeye Fix, e-Portrait |
|---|---|---|---|
| Waits | Two: preview and save | One: the save | U: the emulator finds no face, and the save of a trimmed photo stops there |

- **One change for each caller.** JPEG Edit has 15 places that write the text. Each needs a jump in place and about 15 bytes, so about
  225 bytes. TEXT and the texts are there already, and 256 bytes are free beside them (I).
- **One shared change.** About 50 bytes in the routine that stores the record, 0x7ECEF667 (I). It runs for every menu block of the
  camera. It would change the text on every screen with this box: card work, movies, copying, and printing too. It cannot tell a preview
  from a save.

## 7. Pictures in the box (not built)

A loaf beside "Baking" and a bicycle beside "Out for delivery" can come in two ways.

| | A symbol in the text | A picture of its own |
|---|---|---|
| How | The font has symbols that a text names as `@A025@`. The box draws them (V emulator, with two symbols of Olympus) | Panel 4 gets a fifth part. It has a list of four (0x7ED7B928) |
| Look | One color, 30 pixels high at most, left of the words | Colors, any size. It can move with the bar |
| Code space | About 76 bytes: both texts move to segment 2, where 256 are free (I) | About 170 bytes (I) |
| Picture data, in block 1, outside the code space | About 550 bytes for the loaf and 740 for the bicycle (I) | 950 to 1,420 bytes for the loaf, and 920 to 1,200 for the bicycle (V, the format of `gen/raw-edit-colors/icons.py`) |
| What else uses it | The font. Two numbers that no text uses must be found (U) | Every screen with this box |
