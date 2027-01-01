# Two more edits for RAW Data Edit: wide aspect ratios and a date stamp (2026-12-31)

Sections 1 to 4 are the research. Section 5 is the build for one camera test. Its first version refused on the camera, and the second one passed. Section 7 has the results of that run and the look of the final date. Section 8 is the routine that draws it, and section 9 the build with both edits in the menu. Both edits are for Custom1 and Custom2, on top of
`raw-edit-colors-4`, with no code in segment 1 or the kernel.

Labels: **V** verified, **I** inferred, **U** unknown. "V code" is read in the firmware 1.6. "V emulator" ran in the emulator, which
does not run the image hardware and shows no photo.

## 1. Summary

| Question | Answer |
|---|---|
| Can Custom1 and Custom2 crop to 65:24 and 21:9? | The firmware part works in the emulator, up to the size in the file. The image hardware and the screen are U |
| Can a development draw the date before the halation? | Yes for the drawing (V emulator). How the camera shows it is U |
| Is the capture date there at that point? | Yes, as text from the RAW (V emulator) |
| Is there code space? | Yes. 2,642 B in three runs of print commands. Both edits need about 1 KB (I) |
| Is there RAM? | The edits need 8 bytes, which stand beside the code. The 24 KB at 0x7E4CA000 are not 0 on the camera, see section 5 |
| Can one probe build test both? | Yes, see section 4 |

## 2. Aspect ratios

### Where the crop comes from

- Settings 515 (Custom1) and 516 (Custom2) hold a code: 1 is 4:3, 2 is 3:2, 3 is 16:9, 4 is 1:1, and 9 is 3:4 (V code).
- The loader at 0x7E94216B copies the code to byte 0x4086 of the take, which is the record of the photo in work (V code).
- Each code has a row in four tables. The rows for 5 to 8 are complete enough to read, but no menu uses them (V code).

| Table | Address | Contents |
|---|---|---|
| Width | 0x7E854044 | 9 rows of 20 numbers of 16 bits, one column for each image size |
| Height | 0x7E8541AC | the same |
| Source width | 0x7E8544B0 | one number for each code |
| Source height | 0x7E8544D4 | one number for each code |

- The development always makes the whole picture of 4608 x 3456. The crop comes later, around the center (V code).
- The preview and the JPEG take the crop from these tables, and so do the thumbnail and the size in the EXIF block (V code).

### What a new ratio needs

The tables are in RAM while the camera runs. A routine in segment 2 can write the row of code 8 before a development, as the color
edits already do with other tables. This changes no byte of segment 1 in the update file.

- One row serves both ratios and both slots, because each development writes it again. The preview is cropped after the development
  ends, so the row must stay after it. No other part of the camera uses code 8 (I).
- The row needs all columns. Olympus left eight of them empty for code 8. The widths of 16:9 fit.
- Every height of Olympus is a multiple of 8. The sizes below keep that rule.

| Ratio | Large | Thumbnail | Exact ratio |
|---|---|---|---|
| 65:24 | 4608 x 1704 | 160 x 56 | 2.704 instead of 2.708 |
| 21:9 | 4608 x 1976 | 160 x 72 | 2.332 instead of 2.333 |

### What the emulator shows

`scripts/lab.py` writes the row, sets Custom1 to code 8, and develops one RAW. Olympus's 4:3 and 16:9 are the comparison.

| Check | 65:24 | 21:9 | Label |
|---|---|---|---|
| Preview and JPEG end without an error | yes | yes | V emulator |
| Size in the EXIF block | 4608 x 1704 | 4608 x 1976 | V emulator |
| Height that the preview asks for | 352 | 408 | V emulator |
| The same with Halation at +3, which saves the JPEG another way | 4608 x 1704 | not run | V emulator |
| Setting 515 keeps the code after a restart | yes | yes | V emulator |

### Hardware, file and playback

| Question | Answer | Label |
|---|---|---|
| Does the image hardware take a height of 1704? | Not measured. In favor: the Trimming and Aspect edits of JPEGs give the same scaler free sizes, and Olympus has heights that are odd multiples of 8, such as 3288 | U |
| Is the size in the compressed picture right? | The hardware writes that part of the file, so the emulator can't tell | U |
| Thumbnail | 160 x 120 with black bars above and below, made by the same routine as for 16:9 | V code |
| Does playback open the file? | The check at 0x7E9465DE allows a width up to 4800 and a height up to 3600 for a wide picture, and an area up to that of a 4608 x 3456 picture. Both ratios pass | V code |
| How does the screen show it? | Not found. Black bars are likely, as with 16:9 | U |
| Can the camera edit the JPEG again? | No. The camera takes a picture at least twice as wide as high for a panorama. Trimming, Resize, and Aspect then refuse it (0x7E93D0DD) | V code |

The limit in the last row holds for 65:24 and 21:9. The RAW stays, so the photographer can develop it again.

### The row in the menu

- The strip has the five codes as pairs of a code and a picture at 0x7F0025C4, and has no text for this row. The color edits already copy
  the tables of the strip to RAM, so two pairs and a text can go into the copy (I).
- Olympus has no picture for these ratios. The text "65:24" can stand in a cell in RAM, as the color names do (I).
- The keys take the allowed codes from the list at 0x7E84A098: 1, 3, 2, 4, 9. Its record at 0x7E84C714 holds the address and the
  number 5. A routine can point it to a longer list in RAM (I).

### The smallest camera probe

Develop one RAW in Custom1 with code 8 and the 65:24 row, once with no edit and once with Halation at +3. The JPEG answers the
hardware question: its size must be 4608 x 1704, and its pixels must equal the middle of the 4:3 JPEG. One capture of the screen in
playback answers the last one. If the hardware refuses 1704, the next height to try is 1696, a multiple of 32.

## 3. Date stamp

### Where to draw

- The passes of an art effect run once, in the preview. The JPEG is made from the picture of the preview, so one drawing is enough (V emulator).
- Grain runs first. Halation follows in the place of Soft Focus, and its second pass makes the small picture for the glow. The place to draw is
  the first pass, 0x7E721701. Its address is a word in RAM at 0x7E857E64, next to the words that Halation already changes (V emulator).
- The state of the module has the address of the picture at byte 36. The picture is 4608 x 3456 with 2 bytes for each pixel, in memory
  that the processor writes without its cache (V emulator).
- The order in memory is brightness, Cb, brightness, Cr. The black bars of the thumbnail prove the place of the brightness (V code). The
  order of Cb and Cr is I. If it is wrong, the stamp is blue and not orange.

### The date

The text at byte 0x905 of the take is "2026:11:09 14:54:20" when the passes run. This is the date in the RAW, while the clock of the emulated
camera said 2026-11-14 (V emulator). Olympus writes it to the EXIF block of the JPEG too.

### The prototype

`scripts/stamp.py` runs `scripts/stamp.s` in the emulator. It draws the year, month and day as digits of seven bars in the lower right
corner. It needs no font file. The digits are 112 pixels high, and their color is Y 150, Cb 48, Cr 200.

- The code and its tables are 274 B. All 16,976 pixels are in the right place in 4:3 and in 16:9, where the corner is higher (V emulator).
- The halation takes only pixels with a brightness over three quarters of the brightest one, so an orange stamp gets no glow from it. The
  glow step must add the stamp itself. In its small picture of 160 x 120, one pixel is 29 of the photo, so one filled box is enough. This
  needs about 60 B (I).
- With Halation at 0, the date needs the place of Soft Focus too, with a small fixed weight (I).
- The stamp lies along the long side of the photo. In an upright photo it is on its side, as with a film camera.
- The grain runs before the stamp, so the digits have no grain.

### Space

`scripts/space.py` lists the print commands that this build leaves as Olympus made them. Nothing but the command table names them. The owner
allowed the reuse of print commands on 2026-12-30.

| Commands | Address | Bytes |
|---|---|---|
| CustomPrint n13 to n25 | 0x7E9B9564 | 1,369 |
| EasyPrint m01 to m08 | 0x7E9B845A | 873 |
| ReservePrint T11 to T15 | 0x7E9B160A | 400 |

Earlier specs of this build used the first two and gave them back in `console-restore`. A new spec must follow the way
`raw-edit-colors` took p13 to p33.

| Need | Bytes | Label |
|---|---|---|
| Stamp, glow, and the start in the development | 400 to 500 | I, 274 of them measured |
| Row of the aspect ratio, lists for the menu | about 300 | I |
| Menu row of the date | about 100 | I |

RAM: 0x7E4CA000 to 0x7E4CFFFF, 24 KB, between the kernel and the film simulations.

- No spec of this build names it, and it stays unchanged during a development (V emulator).
- A card runner build kept its log there on the camera on 2026-12-07 and gave the right log back. The log started at 0x7E4CA000 and was short, so
  this proves only the first part of the area (V camera).
- On the camera all 24,576 bytes are not 0, after a power-on and after a USB restart (V camera 2026-12-31). See section 5.

The value of the date needs no new setting. Of the 63 bytes of settings in each slot, byte 55 is free, and bytes 56 to 62 only in Custom2 (V code).
An earlier version of this note said that 53 to 55 are free: 53 and 54 hold the copies of Sharpness and Saturation that All Edits keeps. The
date needs one byte for its value, one for the copy that All Edits keeps, and one for its menu row (I).

### The smallest camera probe

Draw one orange bar of 300 x 100 pixels in the lower right corner before the halation, with a fixed address and no date. Develop one RAW in Custom1
with Halation at +3. The JPEG answers all of it: whether the bar is there, its color, its place, and whether a wrong stripe shows
that the hardware read the picture before the processor finished. The date itself needs no probe, but the prototype is
as easy to send and also shows whether the digits look right.

## 4. One build for both probes

One build can hold both, because they change different places. The base is `raw-edit-colors-4`.

- With setting 515 at 8, the routine writes the row for 65:24 before the development.
- With Halation above 0, the prototype draws the date of the RAW.

| Development | Aspect | Halation | Answers |
|---|---|---|---|
| 1 | 4:3 | 0 | the comparison |
| 2 | 65:24 | 0 | the crop when the JPEG comes from the RAW |
| 3 | 4:3 | +3 | the stamp: color, place, glow |
| 4 | 65:24 | +3 | both, and the crop when the JPEG comes from the picture |
| 5 | 4:3 | 0 | nothing stays: equal to development 1 |

One playback screen of development 2 shows how the camera displays the wide photo. A program can judge everything but the look of the stamp.
The computer sets 515, so the probe needs no new menu row. The risk is a freeze in development 2 or 4, which a restart ends (I).

## 5. The build raw-edit-crop-date-2

### The first version refused

`raw-edit-crop-date-1` kept its 8 bytes of state at 0x7E4CA000. It wanted 0 in all 24 KB there before each development. On the camera no byte was 0,
and the word at 0xBE4CA000 was 0xA8ADA585. So it changed nothing, as planned (V camera).

- 65:24 never used this RAM. Only the date did, and only 8 bytes. The check should not have stopped 65:24 (V code).
- The computer cannot fill the area with 0. Every shell command that writes to a memory address is on the list of lines that are never sent
  (`cli/src/epm2mod/camshell.py`), and the USB operations of this build only read (V code).
- The second version has its 8 bytes behind its own constants in segment 2, at 0x7E9B98D8. The update file has 0 there. The code uses no other
  free RAM, so what the area holds does not matter.

### Who writes 0x7E4C9800 to 0x7E4D0000

| Question | Answer | Label |
|---|---|---|
| Do the start's copies, its clear loops, or the known stacks reach it? | No (docs/reference/code-space-map.md, section 2) | V code |
| Does a 32-bit word in the firmware point into it? | 31 words look like it (words at multiples of 4 in all address forms, and words at any byte in the two forms that code uses). One is the end of the kernel's copy, 0x7E421203. The others look like parts of instructions or of tables, but I did not follow each one | V for the count, I for the rest |
| Do the pools and buffers with a known address reach it? | No. The movie pool ends at 0xB80CF9C0, the heap pools are between 0x60001FC0 and 0x602A9880, and the kernel's are below 0x604DA470 | V code |
| Can a buffer with a computed address, or a DMA, reach it? | Not found, but reading cannot rule it out | U |
| Can the program that starts the camera leave something there? | Possible. It runs before this firmware and is not in the update file | U |

The emulator runs no image hardware and starts with RAM at 0, so its zeros prove nothing here. The four similar bytes look like picture data (I).

### What it is

`gen/raw-edit-crop-date/` writes it. It is `raw-edit-colors-4` with 892 B more in segment 2 and nothing new in segment 1 or the kernel. It has
no menu rows, so the computer sets the values.

| Value | Effect |
|---|---|
| Setting 515 at 8 | 65:24, 4608 x 1704 |
| Setting 15056 at 1 | 65:24 at 4608 x 1696 instead |
| Halation above 0 | the date of the RAW, with light around it |

### How it works

- A new routine stands around RUN of `raw-edit-colors`. It writes the row of code 8 before the development, and the row stays.
- With Halation, it puts the date routine in the place of the first pass of Soft Focus. After the development, Olympus's word is back.
- GLOW of `raw-edit-colors` calls a second routine, which adds a box of 21 x 4 pixels to the light of the small picture. GLOW does not take this
  light away inside the box, so the space between the digits glows too.
- The state is 8 bytes at 0x7E9B98D8. It is 0 again after each development.

The Debug Log has five new records: `raw_crop_size`, `raw_crop_date`, `raw_crop_glow`, `raw_crop_no` and `raw_crop_end`.

### No print screen uses the bytes

The code is in the bytes of the developer commands `sdk api` n13 to n25. `scripts/print_proof.py` reads Olympus's firmware:

- Only the command table names these 12 commands. No call, jump or branch from outside enters their bytes (V code).
- Only the command `sdk api` at 0x7E9A074B reads that table. One more match, at 0x7E98875F, is the end of one instruction and the start of the
  next (V code).
- The commands get Olympus's print object from 0x7E9C0BA2. The code of the print screens calls the same function at 66 places. So the
  screens and the commands both use the object, and the object does not change (V code).

The commands of ReservePrint and EasyPrint stay as they were.

### Checks in the emulator

| Check | Result |
|---|---|
| `probe_check.py`: seven developments with 4:3, 16:9 and 65:24, with and without the date | all sizes in the EXIF block right, 16,976 pixels of the date right, light around it, Olympus's tables back |
| `probe_rehearse.py`: the camera script from start to end | six JPEGs, settings and files as before. The RAM between the parts of the firmware held noise |
| The same when 65:24 at 1704 does not end | restart, then 1696, then the date |
| The same with two blocks of that RAM that change, one of them without a restart | the log names both blocks and when they changed |
| The cases of the RAW edits, 4 starts each | 180 passed |
| hookcheck, boot-test, update-path-test, free space, both images | pass |
| The menu comparison of the update tool, Disable IBIS image | pass |

### The camera run

`scripts/probe_run.py` needs nobody at the camera. It uses the synthetic RAW of the color cases and no photo of the owner.

1. It keeps all settings and the list of files, then writes the RAW and restarts the camera.
2. It reads the RAM on the USB screen, in live view, during a half press, in the menu, in playback, and in movie mode. It takes no photo and no movie.
3. It develops 4:3 and 65:24, and saves the screen with the wide photo in playback.
4. It develops 4:3 with the date, 65:24 with the date, and 4:3 again. Then it develops with ART2, which is Soft Focus unless a look pack replaced it.
5. It removes its own files by folder, name and size, and gives the settings back.

The RAM is all of it between the parts of the firmware that the start loads: seven ranges, about 1 MB, with 0x7E4C9800 to 0x7E4D0000 as the first. No spec of
this build uses one of them. The script reads it after every wait, so many times during each development, and compares each 1 KB with the last
look. The log names each block that changed, on which screen, and whether a restart was between. The script only reads. A block that never
changes in this run is a candidate for a later feature. It is not proof that nothing reads it.

A preview has 40 s and a JPEG 150 s. After that the camera restarts, over USB or with the servo, and the next part goes on.
`scripts/probe_judge.py` judges the JPEGs and the log. A person looks at the playback screen and at two pictures of the date.

## 6. Not checked

- The time that the drawing takes on the camera. It writes about 8,500 words, so I expect a few milliseconds.
- The image hardware may read the picture before the processor has written all of the date. A stripe in the date would show it.
- The filter Soft Focus together with a date.
- The smaller image sizes with the new row. The table row covers them, but only Large ran.
- The new ratios while shooting. That is another path in the firmware.

## 7. The camera run of raw-edit-crop-date-2, and the look of the date

### Results (V camera)

`probe_judge.py` passed the six JPEGs and the log. The camera was as before at the end.

| Question | Answer |
|---|---|
| Does the hardware take 65:24 at 1704 lines? | Yes. The JPEG is 4608 x 1704 and is the middle of the 4:3 photo: place (0, 0), difference 0.01 codes. 1696 was not needed |
| Is the date drawn before the halation? | Yes, in 4:3 and in 65:24, at the right place and in orange |
| Does anything stay? | No. The last 4:3 photo equals the first one |
| How long does it take? | A 4:3 preview takes 0.47 s without the date and 1.13 s with date and halation |
| Does Soft Focus still work? | Not tested. ART2 was Velvia from a look pack |

The first start stopped at the USB screen (GUI state 0x6003), which a power cut had left. The script now restarts the camera itself there.

### Playback showed another photo

`playback.png` shows photo 50, a color chart. The new JPEGs were 51 and 52. Photo 50 is the RAW of the run itself: its embedded preview still has the
color chart from which the synthetic RAW was made. Two reasons fit, and this run does not separate them (U): playback had not listed the new
JPEGs yet, or it opens on the RAW that was developed. The judge now compares the screen with the JPEG and needs the black bars, and the old
screenshot fails that. The next run develops 65:24, restarts the camera, and only then opens playback. How playback shows a 65:24 photo is still U.

### The RAM between the parts of the firmware

None of the 1,038,336 bytes in the seven ranges changed on any screen, in any development, or over five restarts (V camera). The first word at
0x7E4CA000 is the one that version 1 found, before an install and a power cut. The bytes are not 0 and not those of the update file.
Where they come from is U. The ranges are candidates for later use, and code must set them first. The run did not cover a photo, a burst, a movie,
the webcam, or a firmware update.

### The look of the date

The owner rejected the look of this probe as too digital and without halation. `scripts/film.py` is the look that he chose, with halo = 1: the
light of short, thick bars, added to the photo in linear light. Its first argument is a photo of a film date, which is not in git.

### Facts for the final version

- The camera keeps the order of the date in setting 20: 0 is Y/M/D, 1 is D/M/Y, 2 is M/D/Y (V emulator: changed in Setup Menu, first row).
- Code 5 of the size table is 5:4, 4320 x 3456, with a complete row. Codes 6 to 8 are 7:6, 6:5 and 7:5 (V code).

## 8. The routine that draws the final date

`gen/raw-edit-colors/date.s` draws the look of film.py with integers. It needs neither Halation nor its small picture. The build is in section 9.

- For each line it keeps the squared distance of each pixel to the nearest bar. One table gives the light in red, green and blue at a distance.
- It turns a pair of pixels into linear red, green and blue, adds the light, clips, and turns it back. A pixel never gets darker: without that
  rule, rounding drew a faint outline around the digits in a flat sky.
- The work area is one 16 KB block of Olympus's pool.

`scripts/date_check.py` runs it in the emulator on six backgrounds, and compares it with an integer model and with film.py (V emulator).

| Measure | Result |
|---|---|
| Size | 957 B: 820 B of code and 137 B of tables. 2,642 B were free before the build of section 9 |
| Against the integer model | every byte equal |
| Against film.py, on the two rows that the owner chose | 99 % of the pixels within 5 codes, 99.9 % within 7 or 8, the most 12 |
| film.py's own picture, stored as the camera stores it | 99 % within 4 codes, 99.9 % within 6 or 7, the most 9 |
| Instructions for one date | 24 to 31 million |

The time on the camera is not measured. The clock is 162 MHz (experiments/2026-12-29-olympus-cpu-clocks), so one cycle for each instruction gives
0.15 to 0.19 s. The access to the picture adds up to 0.1 s. With the unknown waits I expect 0.25 to 0.5 s for a preview (I). The JPEG comes
from the picture of the preview, so it needs no second date.

## 9. The build raw-edit-colors-5

`gen/raw-edit-colors/` writes it. It is `raw-edit-colors-4` with the three changes below.. Nothing is
in segment 1 or the kernel.

- **Aspect** has 21:9 and 65:24 after the camera's five ratios. The row shows the size, as for the others: 4608x1976 and 4608x1704.
- **Date Stamp** is a new row after Halation, Off by default. No other row moved. The date has the order of the camera's clock setting.
- **All Edits** Off includes the date and leaves Aspect alone. A value changed while All Edits is Off brings all kept values back first, and the
  step counts from the old value. This takes about 65 B.

### Space

| Area | Used | Free |
|---|---|---|
| EasyPrint, m01 to m08 | 842 | 29 |
| ReservePrint, T11 to T15 | 334 | 64 |
| CustomPrint, n13 to n25 | 1,153 | 216 |
| PENPAL, p03 to p33 | 4,818 | 91 |

400 B are free in these areas. The RAM from 0xBE4F7410 has 44 B left. The text of the size takes 54 B.

### Menu pictures

Olympus has no picture for 21:9, 65:24, or the date. `icons.py` draws them in the format of Olympus's pictures and in the same box sizes.
They are in block 1, which holds the texts, the fonts and the pictures.

| Question | Answer | Label |
|---|---|---|
| Where is the data? | In the place of the data of picture 0x62C, run time 0xBFCC3264 to 0xBFCCD2C8. Picture 0x3D2 has the same data, and 0x62C uses that copy now | V code |
| Does anything use the replaced copy by its address? | Its record and its data are named only in the picture table and in the record itself. The search covered both blocks at each alignment, and the cached addresses | V code |
| Can four words of code that have a value in that range be such an address? | No. They are parts of instructions | I |
| Are the picture numbers without data, 0xA88 to 0xA8E, free? | No. Olympus's tables name them, for example the parts of the ISO pictures at 0x7EF9D83C. The build does not use them | V code |
| Which numbers do the new pictures have? | 0xF0D6 to 0xF0DD, behind Olympus's table. Their eight words lie in the first 32 bytes of the data of picture 0x446, which moved into the spare copy | V code |
| Can Olympus's code ask for a number behind its table? | No table names one | I |

### When the date is drawn

The date is drawn in the pass for the grain, after Olympus's Star Light passes. That routine answers 0 while it waits for the image
hardware, and the camera then calls it again. It answers 2 when it is finished (V emulator). An earlier version of this build
expected 1. The date was then missing with Grain on, and the date alone gave an answer that means "wait". The cases found it.

### Checks

| Check | Result |
|---|---|
| Start-up checks and menu comparison, both images | pass (V emulator) |
| Cases of the colors, Saturation, Sharpness and ART BKT | 204 of 204 (V emulator) |
| The date's bytes in the built image against the model, on six backgrounds | equal (V emulator) |
| OK before the preview photo is there | the camera's own values are back, no file (V emulator) |
| Back to `raw-edit-colors-4` or `natural-regions-1` with 21:9, 65:24 or Date Stamp selected | no error. Aspect shows a wrong size until RIGHT is pressed (V emulator) |
| The two camera cases, rehearsed | pass, without the checks of the photo (V emulator) |

The Saturation case found one more error before this: the row went from +2 to -2, as the ratios do. It stops at its ends again.

### The camera run

Two camera cases in `cli/tests/features/test_raw_colors.py` cover the build:

- `test_the_date_and_the_crops`: one RAW in 4:3, 21:9 and 65:24, with and without the date, and with a grain and a halation. The log gives the time for a date.
- `test_playback_of_a_crop`: a 65:24 JPEG in playback after a restart, in each INFO display, and one screen after Fn.

Unknown until then: the time of the date, how playback shows a 65:24 photo, and whether Fn zooms in playback over USB.

## 10. The camera run of raw-edit-colors-5, and raw-edit-colors-6

### Results (V camera, 2026-12-31)

| Question | Answer |
|---|---|
| Are 21:9 and 65:24 the middle of the 4:3 photo? | Yes: 4608 x 1976 and 4608 x 1704, also in the EXIF block |
| How long does a date take? | 556 ms alone and 549 ms beside Grain and Halation |
| Does the date look right beside Grain and Halation? | Yes, "11 9 26" at the right place |
| Is the date there without another edit? | In one of three developments. The other two logged "another size or no picture" with the address 0 |
| How does playback show a 65:24 JPEG? | After a restart, playback opens on it and shows it whole, over the full width, with black above and below. Light Box shows it too. The coordinator looked at the screens |
| Does Fn zoom in playback over USB? | The screen did not change |

### Why the date was missing

- The camera calls the first art effect while the image hardware still makes the picture. A state word says what is done. Its bits 0 to 15 mean that
  the picture is there. Olympus's table for Star Light waits for them (0x0000FFFF at 0x7E856DC8, V code).
- RUN wrote 0 in the place of that value, so the date did not wait. Grain has its own table with the same wait, so a date beside Grain was
  right. Halation alone did not help (V emulator: the date's routine ran before the hardware's message "done").
- The emulator cases missed it for two reasons. They gave the routine an address for the picture, and they developed with Pin Hole, whose own
  passes run before the date. The camera case hid the log's steps from its rehearsal.

`raw-edit-colors-6` keeps 0x0000FFFF there. In the emulator the message now comes first, in 4:3 and 65:24, for the date alone, with Grain and with
Halation. The case `test_the_date_waits_for_the_picture` fails on `raw-edit-colors-5` and passes on `raw-edit-colors-6`.

### The camera cases

- `test_the_date_and_the_crops` took 548 s and `test_playback_of_a_crop` 660 s. One development takes about 31 s. Between two screens of playback
  the judge needed about 32 s on the Raspberry Pi. The cases held whole photos as 64-bit numbers, 382 MB for each. They now read only the
  parts that they judge.
- The date case has the date alone in three ratios, then beside Grain alone and beside Halation alone. Each date must log "started" and "ready".
- The playback case compared the screen with a photo of the wrong height: the display is 16:9 and has 720 x 480 pixels that are not square. With
  the right height, the likeness of the saved screens is 0.997 for the photo and 0.16 for its neighbor.

### The camera run of raw-edit-colors-6 (V camera, 2026-12-31)

Both cases passed. The date is in all five JPEGs with Date Stamp: alone in 4:3, 21:9 and 65:24, and in 4:3 beside Grain and beside Halation.
Each one logged "started" and "ready". The JPEG without Date Stamp has no date. Playback opened on the 65:24 JPEG and showed it whole.

`test_the_date_and_the_crops` took 480 s and `test_playback_of_a_crop` 250 s. The run kept no time for each step, so these parts are I:

| Part | Seconds | From |
|---|---|---|
| Write the RAW of 13.5 MB, restart, start and end of the case | about 220 | the playback case, less one development. It has a second restart and one screen too |
| Six developments | about 150 | 31 s each in the first run, now with 6 s less for the preview |
| Judge the photos | about 57 | the same code on another computer, scaled by the likeness that took 32 s on the Raspberry Pi |
| Copy the 15 MB of JPEGs, and the rest | about 50 | what is left |

The judge decoded the photos 14 times. It now decodes each of the six once, which takes half the time. The other parts stay: a wait of 10 s
after each JPEG is the largest one that could still go, but no measurement says how long the camera needs there.

## 11. JPEG Edit and upright photos

The case `test_jpeg_edit_and_an_upright_photo` passed on the camera on 2026-12-31, with raw-edit-colors-6, in 645 s. It develops one 65:24 JPEG and opens Trimming, Aspect and Resize
on it. Then it turns the RAW with Rotate in playback and develops it with Date Stamp.

| Question | Answer | Label |
|---|---|---|
| What do Trimming and Aspect show for a 65:24 JPEG? | "The Image Cannot Be Edited" for about a second, then the photo | V camera |
| What does Resize show? | Its list, with the three sizes in gray. Only No can be chosen | V camera |
| And for a 21:9 JPEG? | The same in all three | V emulator |
| And for a 4:3 JPEG? | All three open | V emulator |
| What does Rotate change in a RAW? | One byte, the orientation tag: UP turns 1 into 8 | V emulator. The JPEG of the camera has 8 (V camera) |
| Does the JPEG get that tag? | Yes | V camera for 8, V emulator for 6 |
| Where is the date in an upright photo? | In the lower right corner of the stored landscape picture, so it is sideways in the photo | V camera |

### What it takes to turn the date with the photo

Not built. The orientation tag is in the camera's RAM during the development: the halfword at byte 0x12 of the block to which `TAKE_AT`
points. It was 1, 3, 6 and 8 for RAWs with these tags (V emulator).

- **Way:** exchange x and y of the bars, so that the area is 224 pixels wide and 900 high. The routine then still writes line by line. The
  corner depends on the tag: lower left in the stored picture for 8, upper right for 6.
- **Size:** about 200 to 280 B (I): 70 for the corner, 60 for the bars, 30 for the size of the area, 40 for the slant, and a reserve. The
  area of the date has 216 B free, and three other areas 184 B together, so a part of the code may have to go into another area.
- **Time:** about 0.55 to 0.65 s for a date, against 0.55 s now (I). The number of pixels stays the same, and there are more lines, each with
  its own search for the nearest bars. A photo that is not upright takes as long as now.

## 12. Two features with the same texts, and raw-edit-colors-7

The full emulator run of raw-edit-colors-6 failed in three cases of Mysets by Lens. In Shooting Menu 1, Reset/Myset, a saved Myset1 showed
"65:24", Myset2 "Date Stamp Off" and Myset3 "Date Stamp On" instead of "Set" or "Set 17mm" (V emulator for the first two, on the screen;
I for the third).

- **Cause:** `myset-lens` uses the text ids 1804 to 1812. `raw-edit-colors-5` and `-6` gave 1804, 1805 and 1806 new texts, in all 34 languages.
  Only the texts are wrong: the Mysets and their lens links do not change.
- **Not affected:** `raw-edit-colors-4`. It uses only 1793 to 1798, 1800 and 1801, and all 48 lens cases pass on it from the start setting
  "stock".
- **Correction:** in `raw-edit-colors-7`, 21:9 and 65:24 have the ids 1790 and 1791, and Date Stamp Off and On have 1802 and 1803. These are the
  Anti-Shock times 6, 7, 18 and 19 s, which the menu does not offer. No other spec in `data/specs` writes their pointers.
- **Why the earlier checks passed:** the menu comparison has no saved Myset, and only the RAW Data Edit cases ran on `-5` and `-6`.

`tools/freespace.py` now refuses a build in which two specs write the pointer of one menu text. `check` runs it for the build that
`epm2mod build make` makes, and `live` for every build description. It refuses the old specs of `raw-edit-colors-6`. It does not see a text that code writes
while the camera runs, as `snap-focus` does.

The other new numbers do not clash with another spec of the build:

- **Bytes (V):** where `raw-edit-colors` writes over bytes of another spec, these are only the `sdk api` handlers that `console-restore` gave
  back to Olympus, and their table entries.
- **Setting ids 15003 to 15128 and picture numbers 0xF0D6 to 0xF0DD (I):** a search of the other specs' bytes finds these values only by chance,
  in code or across the borders of table fields.

### What to run before a build goes on the camera

Run every emulator case on the build, not only the cases of its own feature:

```sh
uv run pytest --on emulator --when release --record-cases -n 3 --build NAME
```

First copy the declared differences (`case_differs`) of the build before it to `docs/release-tests/NAME.json`. `raw-edit-colors-5` to `-7` had no such
file, so 101 runs of Preset MF and Run Custom Script failed on `-6` and `-7` with "something else changed". The camera did nothing new: in 231 compared results
of these two features, `raw-edit-colors-4` and `-7` measured the same and left the same state (V emulator).

The whole set passed on `raw-edit-colors-7`: 4,503 runs of 263 cases, in 10 minutes with `-n 14` and 20 GB (V emulator).

## 13. Mist in place of the red halation, and raw-edit-colors-8

The owner decided on 2026-12-31 that the glow must not be red: "It should be a glow in each lights color, which I thought was what the built in
soft focus already did". Mist replaces Halation. It has the same row, the same place in the store and the same steps, 0 to 7.
The date keeps its own orange light, which `date.s` draws before the glow.

### What Olympus's Soft Focus does

- It shrinks the whole picture to 160x120, 144x108 or 144x80 pixels with Y, Cb and Cr (0x7E7217AB), enlarges the small picture
  (0x7E7218C0) and mixes the two, 150/256 of the photo and 106/256 of the enlarged one (0x7E721A55) (V, code).
- No pass tests the brightness and no pass smooths the small picture. All three channels go the same way (V, code). So Soft Focus keeps the color
  of each light, and it softens the whole picture, not only the lights.
- The shrinking and enlarging spread a light over about one small pixel, 29 pixels of a 4608-pixel photo (I). A mist needs more, so our own
  smoothing stays.

### What Mist does

`GLOW` still runs in the place of Soft Focus's third pass and `GLOW_ADD` in the place of the fourth. `scripts/mist.py` has the same steps in Python.

- **What glows:** a pixel over 7/8 of the brightest one, and over 180. The brightness is Y and half of what the strongest of R, G and B is
  over Y, so a red wall in the sun is no light.
- **The color:** a lamp that is clipped has a white middle, and its color only at its edge. So the color comes from the pixels in the glow, by their
  saturation, and white counts almost nothing. A lamp without a colored edge glows white.
- **How strong:** the more pixels are over the start, the weaker the glow: 230 x 380 / (380 + pixels).
- **Rounding:** the smoothing keeps 8 more bits than it stores. Without them negative numbers are rounded down and a white lamp glows green
  (41, 47, 38 instead of 47, 47, 46).

The limits in `scripts/mist.py` pass at 7 on a night scene and a day scene made from numbers (V, Python; how the image hardware enlarges the small picture is I).
Two effects remain. A colored light that is not clipped, such as a neon sign, hardly glows. Clouds glow slightly blue, because the blue sky is in their glow.

### Place and memory

- The code is 438 B longer. The print command n27 (148 B) is used too. The strict test refuses T10, m09 and m10, because other words of the firmware
  point into them.
- The work area has 8 bytes for each small pixel, 153,600 B at 160x120. `GLOW` takes it from the allocator of Olympus's small picture
  (0x7E7293DE) and gives it back (0x7E7294D2). The address is uncached, 0xADAAA4C0 in the emulator, so no late write of the cache can reach a later picture.
  Without memory the photo has no glow and the log has -1 pixels.
- `GLOW` takes 11.8 million instructions (V emulator). The time on the camera is U.

### Checks

- `scripts/mist_check.py`: `GLOW` of the build equals `mist.py` in every byte, for seven pictures. One is without memory (V emulator).
- `devcheck.py` of raw-edit-colors in eight settings, 48 developments: every picture that is taken is given back, and the tables are back after each one (V emulator).
- The whole emulator set passes on `raw-edit-colors-8`: 4,503 runs, none failed (V emulator).
- New camera case `mist` with its own RAW (`scripts/mist_raw.py`): four lamps that are white in the middle, three with a colored edge. **Not run on the
  camera.** Its limits come from `mist.py`, so the first run also tests the limits.

- The feature of the test cases is now "Color, grain and mist in RAW Data Edit". The seven camera records under the old name stay in
  `docs/camera-runs/cases/`, because each attempt is sealed with its name. They measured Halation, so all camera cases have to run again on this build.

### The same change for raw-edit-colors-4

Its `GLOW` and `SMOOTH` are the same as in `-7` (V, text of `develop.s`), but `-4` has 23 B of free code. The change needs the print commands as well.
The smaller way is to ship this build in place of `-4`, because it has all rows of `-4`.

## 2026-12-31: Mist Off, Low and High, and the focal length (raw-edit-colors-9)

The target is `experiments/2026-12-31-mist-target/NOTES.md`. The second fit there is in the firmware, with its values in
`gen/raw-edit-colors/glow.py`. Low is half of High.

### The focal length

- The camera's data of the photo being developed (its address is in `TAKE_AT`) has the focal length as two 32-bit numbers, at +0x950 and +0x954.
  Six developments of one RAW with 17/1, 14/1, 45/1, 150/1, 423/10 and 0/1 in EXIF tag 0x920A gave these numbers, and nothing else in its
  0x4400 bytes changed (V emulator).
- `MIST_ROW` chooses a row of the table before the development: under 40 mm, from 40 mm, from 85 mm. A lens that gives none has the first row.
  The three ranges are chosen, not measured.

### Steps of the glow

- What glows: a pixel whose strongest channel is over 180, in full at 255. Each light gives a glow (one smoothing pass of 1/2, strength 194,
  half point 1.0) and a haze (two passes of 1/8, strength 165). The color is relative to its strongest channel, to the power 4.
- raw-edit-colors-8 made the glow weaker the more of a photo is bright. The fit does not have this rule and passed on two daylight photos, so it is gone.
- The rows from 40 mm and from 85 mm have smaller smoothing factors, so a wider glow. They are chosen, not measured.

Mean error against the filter table of the target note, on the photo of the fit (V, Python; `mist.py` equals the firmware):

| Version | Mean error of 255 | 0.4 % | 1.1 % | 2.7 % | 10 % |
|---|---|---|---|---|---|
| Black Pro-Mist 1/4 | | 47 20 14 | 35 10 4 | 17 4 1 | 4 0 0 |
| The fit | 1.87 | 45 18 14 | 32 11 9 | 15 5 4 | 3 1 1 |
| The firmware | 2.19 | 38 12 9 | 34 10 8 | 15 4 3 | 3 0 0 |

Right beside a light the firmware adds less. It weakens the glow for bright places in the small picture, and the fit does that in the full one (I).
On the two daylight photos the median brightness is 126 and 113, against 129 and 115 for the fit.

The limits in `scripts/mist.py` are new. The old ones asked for almost no change in daylight, and a real filter does change it: a small dark
window in a white wall gets up to 100 of 255 brighter. The new limits are bounds around the present numbers, so they find a later change and do
not judge the look.

### Size, memory and time

- It fits, with 90 B of code and 96 B of RAM left. For that, the print commands T03, T09 and n23 hold tables.
- The work area is 16 bytes for each small pixel, 307,200 B at 160x120, twice that of raw-edit-colors-8. The emulator gives it in a whole
  development. Whether the camera has it free is U. Without it the photo has no glow and the log has -1 pixels.
- `GLOW` takes 20 to 22 million instructions (V emulator), against 11.8 million in raw-edit-colors-8. The time on the camera is U.
- `MIST_ROW` ended with `retf` at first. The division changes the register that `retf` reads, so each development with Mist stopped the camera's
  code. The emulator found it.

### The setting

- The place in the slot is the same. 0 is Off, 1 Low, 2 High. The values 3 to 7, which only test builds wrote, count as High: the row shows High, and
  LEFT goes to Low (V emulator). After All Edits Off with such a value, the first LEFT gives High again (I, code).
- An older build reads 1 and 2 as weak steps of its 0 to 7 (I, code).

### Checks

- `scripts/mist_check.py`: `GLOW` equals `mist.py` in every byte for nine pictures, two of them with the rows for 60 and 150 mm (V emulator).
- `devcheck.py`: 48 developments, every picture taken is given back (V emulator).
- The full emulator set passes on `raw-edit-colors-9`: 4,557 runs, none failed. Both images pass the start-up checks, and the menu comparison (V emulator).
- The full set took 13.6 minutes with 8 workers beside another job, over the limit of 10 minutes that a unit test sets for a recorded run.
  The record is not in `docs/release-tests/`. A run alone with 14 workers can make it.
- **Not run on the camera.** The case `mist` has new limits for these values.

## 2027-01-01: Mist on real photos (raw-edit-colors-10)

On three photos from the camera, Mist of raw-edit-colors-9 turned a pink flower red, made the whole sky bluer and brighter, and hardly showed
around lamps. The model is a mist filter on the lens: lamps glow in their own color, and a surface keeps its color.

### The cause

- `mist.py` gives the camera's Low and High from the JPEGs without Mist: the measured places differ by 3 of 255 at most, and the mean over the small picture is
  0.5 to 1.2 (V). So changes can be judged on the computer.
- In the small picture a lamp is a narrow peak of 200 to 250, the sky is 200 to 220 and the pink flower 222 (V). The start test, the strongest channel over
  180, takes all of them for lights.
- Each surface then lit itself. The power 4 made that light almost pure red for pink and blue for the sky (V). The power alone is not the fault: with the
  surfaces out of the lights it can stay, and the reference needs it. The fit error is 4.9 with the power 2 and 6.6 with 1, in an early version (V).

### The change

- **What is a light:** a pixel counts only as far as it is over twice its surroundings. The surroundings are the smoothing of the haze, which `GLOW` now
  runs once more before it weighs the colors. A wide area has as much light around it as in it, so nothing is left.
- **The border:** `BLUR` starts each line with its first value, not with black. With black, the sky glowed blue at the left and right border.
- **Numbers:** start 150 and full at 204 (before, 180 and 255), strength 150 with the half point 64 (194 and 255), haze 5/32 (4/32). Small lamps
  reach the full glow now. The rows for longer lenses changed in the same way and are not measured.
- Not taken: less glow where a place is bright itself. It gave bright outlines with steps around the palms. A start at 130 with a steep rise put an orange
  spot on a museum wall.

### Numbers

Mean R, G, B of 50 x 50 pixels. Old is from the camera, new from `mist.py`.

| Place | Off | Old Low | Old High | New Low | New High |
|---|---|---|---|---|---|
| Pink carnation | 222 33 96 | 254 33 99 | 255 33 101 | 222 33 96 | 222 33 96 |
| Its center | 157 23 63 | 190 23 66 | 223 24 68 | 157 23 63 | 157 23 63 |
| Light pink | 224 163 181 | 240 166 187 | 252 170 193 | 224 163 181 | 224 163 181 |
| Sky top | 134 164 200 | 137 170 213 | 140 178 228 | 134 164 200 | 134 164 200 |
| Sky low | 220 206 201 | 227 213 207 | 236 220 215 | 225 210 204 | 230 214 207 |
| Beside the red signal | 54 16 22 | 64 18 25 | 75 20 26 | 65 16 22 | 75 16 23 |

Light added 2 to 3 small pixels from a lamp at High, old and new from `mist.py`: red signal 26 and 27, yellow lamp 8 and 26, headlight 2 and 4.

The error against the filter table of the target note is 2.04, before 2.17 (V, Python, the small picture made with a box filter).

### Limits

These limits were set before the numbers were chosen. They are in `mist.py` now.

- The hue of a surface turns by 4 degrees or less (CIELAB).
- The color of the sky gets stronger by 1.5 or less, and the sky gets brighter by 2 or less.
- A lamp adds its own color: 26 for the red signal, 20 for the yellow lamp, 6 for the headlight. The other colors get half of that or less.

The limit for bright outlines in the sky came after the first round. The old version fails 16 limits, with those of the two scenes. The new one fails two:

- The low sky, between two palms, gets 3.0 brighter, not 2. A narrow strip of sky looks like a lamp.
- The headlight gets 4, not 6. It is one or two pixels in the small picture.

### What got worse

- A large light, such as a window, a skylight or a white wall, hardly glows now. A real filter lifts the dark places beside it.
- A red signal in front of the bright sky has no glow of its own.
- The corners of a wide colored area can still get a little light: up to 23 of 255 in the day scene.

### Size

The code is 45 B longer, in the same handlers of the printing and PENPAL commands. 45 B are left there. No more RAM or picture memory is used. `GLOW` smooths nine
times, not eight.

### Checks

- `scripts/mist_check.py`: `GLOW` equals `mist.py` in every byte for ten pictures (V emulator). Noise and a white picture give no glow any more, so
  there is a new one with many small lamps.
- It takes 19 to 23 million instructions, about 10 % more than raw-edit-colors-9 (V emulator). The time on the camera is U.
- `devcheck.py`: 48 developments, every picture taken is given back (V emulator).
- The emulator cases of the RAW edits pass: 216 runs of four test files, none failed. `hookcheck`, `boot-test` and `update-path-test` pass for both images.
- The Disable IBIS image passes the start-up checks with the menu comparison.
- The full emulator set was not run. It waits for the build that also has the messages of RAW Data Edit.
- **Not run on the camera.** The case `mist` has new limits from `mist_raw.py`, about half to one and a half times its numbers.

## 2027-01-01: Mist as a veil (raw-edit-colors-11)

On the three photos, raw-edit-colors-10 kept the colors and had three faults: High was almost the same as Off on the flowers, a bright window gave nothing to the
dark places beside it, and there was an orange patch on the museum floor and a red one on a dark red petal, both without a lamp. The patches
came from the lamp test: the floor is 184 and the petals are about 200 in the small picture, as bright as the red signals (199 to 209).

### The change

- **A veil beside everything bright.** A mist filter scatters light, so a place gains half (64/128) of what its wide surroundings have more than the place
  itself, for each of R, G and B, as light (the squares of the numbers). A wide surface has the same light around it, so it gains nothing and keeps its color.
  The place is smoothed first, so the edges of the palms get no steps.
- **Back to the numbers of the picture** by a square root, with the brightness of the strongest channel for all three. With an own root for each
  channel the pink flower turned by 4.5 to 6.7 degrees. 30 more in the root keeps black from rising too much: without it the dark around the
  lanterns of the reference rose by 68 and the filter's by 26.
- **Lamps** keep their glow in their own color. A lamp is now over 185, and over twice its wide surroundings. The lamps do not count for the veil: a clipped
  lamp is white in its middle, and with a veil alone a red or green lamp glowed almost white (the other colors 0.98 and 1.06 of its own; now 0.42 and 0.69 or less).
- The haze of the lamps is gone. The veil takes its place and its memory.

### Limits

Set before the tuning: the hue of a surface turns by 4 degrees or less, a sky gets no stronger color, no glow without a lamp or a wide bright area, and a clear
step from Off to Low to High. `mist.py` has them, on six photos: the three from the camera, and the JPEGs inside three more RAWs. Four limits of the
day and night scenes were raised, because a veil beside a white wall is wanted now.

All scene limits pass. On the photos, 4 fail (V, Python):

- The wall and the beam beside the museum's skylight get 5.5 and 5.1 lighter (CIELAB) at High, not 6.
- The red signal adds 24 of its own color 2 to 3 small pixels out, not 26, and the veil of the sky adds 21 of the other colors there, not 12 or less.

| Place, mean R G B | Off | raw-edit-colors-10 High | Low | High |
|---|---|---|---|---|
| Pink carnation | 222 33 96 | 222 33 96 | 223 37 101 | 223 41 105 |
| Dark leaf | 60 79 49 | U | 79 93 67 | 97 107 85 |
| Leaf by the window | 60 77 54 | U | 75 84 63 | 91 92 73 |
| Wall by the skylight | 121 104 84 | U | 127 111 92 | 134 118 99 |
| Museum floor, top left | 145 107 82 | U | 146 108 83 | 147 109 83 |
| Sky low | 220 206 201 | 230 214 207 | 220 206 201 | 220 206 201 |

The error against the filter table of the target note is 3.8, before 2.0 (V, Python). At High the glow is wider than the filter's: 32 and 26 at 1.7 %.

### What is worse

- Thick palm crowns before a bright sky get a soft gray spot in their middle at High.
- Colored things in the dark can count as lamps: yellow steel before a dark blue sky glows a little.
- The rows for longer lenses are not measured.

### Checks

- `mist_check.py`: `GLOW` equals `mist.py` in every byte for ten pictures (V emulator). It takes 19 to 31 million instructions, about 20 % more than
  raw-edit-colors-10 on the night scene. The time on the camera is U.
- `devcheck.py`: 48 developments, every picture taken is given back (V emulator). 216 runs of the RAW edit cases, the unit and component tests, `hookcheck`, `boot-test`
  and `update-path-test` pass. The Disable IBIS image passes the start-up checks with the menu comparison.
- The full emulator set was not run. **Not run on the camera.** The case `mist` has new limits from `mist_raw.py`, about half to one and a half times its numbers.

## 2027-01-01: Mist fitted to photos through a real filter (raw-edit-colors-12)

The veil of raw-edit-colors-11 added light only. It had no softer contrast, and Low and High were hard to tell from Off on most photos. This version is fitted to
five pairs of photos by other people, each without and with a Black Pro-Mist 1/4: lanterns at night, a yard in two lenses, a sky, and a harbor at night. The photos are
for measuring only and are not in the repository.

### What the pairs show

- Dark places get lighter, and more so in a bright scene: the darkest 1 % goes from 1 to 4 at night, and from 41 to 79 under a bright sky.
- Bright places get no brighter. The brightest 1 % is 247 and 242 for the lanterns, 254 and 254 for the sky.
- About half of the scattered light spreads over the whole picture. An extra gain for the light of lamps did not make the fit better.
- Beside a red lantern the dark gets red. In the two yard photos the colors fade to 77 to 86 % of their strength.

### A target that was wrong

A formula for a strong filter was the target for a short time. It added light around each bright surface, so windows and white paper grew into white areas without
detail. No pair shows this. It is withdrawn, and nothing here was tuned to it. A plain mix of 2/3 photo and 1/3 blurred photo was wrong too: it made the
lanterns gray (208, the real filter has 240).

### The change

- **The photo gets a weight below 256.** High is 171/256 of the photo and 85/256 of a layer, Low is 213 and 43, half as much. Olympus's own fourth pass of Soft Focus writes
  two weights that add up to 256, 150 and 106, so the adder takes them (V, firmware code). Our use of it is U until a camera test.
- **The brightness of the layer** is 136/256 of the blurred photo and a haze from the mean of the photo, which grows faster than the mean. From a brightness of 80 on, the layer
  becomes more and more the small picture itself, so lanterns and white places stay bright.
- **The color of the layer** is 150/256 of the place and 105/256 of its surroundings, more beside a light in the dark. So colors do not fade as they do with the real filter. This is a
  choice, not a fit.
- There is no lamp test, no square root and no change to R, G and B. `LAYER`, `SPLIT` and `TINT` are gone.
- The log event `glow` has the mean brightness and the number of pixels of the small picture now, and `start` has the weight of the photo.

### Result

All at High, three aligned pairs, from `mist.py` (V, Python). "R, G, B model" is the other form that was fitted: 0.945 of the photo and light from the cubes of
the brightness, for each of R, G and B alone.

| | No filter | Real filter | R, G, B model | raw-edit-colors-12 |
|---|---|---|---|---|
| Mean difference from the real photo | 17.0 | 0 | 15.0 | 12.6 |
| Difference of the tones: lanterns, yard, sky | 5.8, 11.4, 12.7 | 0 | 3.6, 6.0, 7.5 | 2.9, 3.8, 4.3 |
| Lanterns | 247 208 199 | 240 188 179 | 237 202 195 | 239 199 190 |
| Strong red | 184 58 31 | 160 59 39 | 183 65 39 | 168 54 29 |
| Dark red beside the lanterns | 28 5 2 | 51 12 5 | 42 13 10 | 40 11 5 |
| Color strength of the flower photo | 100 % | U | 78 to 79 % | 98 to 103 % |
| Large near-white areas of our photos | 0 | U | -12 to -13 | -0.3 to -0.8 |

In all photos and made scenes the share of pixels of 250 or more does not grow. The hue of the surfaces in our photos turns by 2.9 degrees or less.

### What is open or worse

- The glow in the dark is weaker than the real one: 40, not 51, beside the lanterns. A higher `COLOR` gives 42 to 45, but makes the daylight photos up to 21 % more colorful.
- The glow beside a small lamp is weak: on the made chart 12 in brightness and 5 in color at High. raw-edit-colors-11 had 34 in brightness, on an earlier chart.
- Black under a bright sky rises to 63, the real filter's to 79.
- Small bright lights lose brightness, 18 for the headlights at dusk. The real filter takes 8 to 44 from small lights in the three pairs.
- The numbers for longer lenses are not measured.

### Checks

- `mist_check.py`: `GLOW` equals `mist.py` in every byte for ten pictures (V emulator). It takes 3 to 5 million instructions, a quarter or less of raw-edit-colors-11. The time on the
  camera is U.
- `devcheck.py` passes, and every picture taken is given back (V emulator). The 216 runs of the RAW edit cases, the unit and component tests, `hookcheck`, `boot-test`
  and `update-path-test` pass. The Disable IBIS image passes the start-up checks with the menu comparison.
- The full emulator set was not run. **Not run on the camera.** The case `mist` develops the new chart and has limits of about half to one and a half times the numbers from `mist_raw.py`.
- The code of raw-edit-colors uses 7313 B, and 385 B are left in its blocks. Nothing new is in segment 1 or the kernel range.

## 2027-01-01: Mist on the camera: its enlargement blurs the layer

`raw-edit-colors-12`, in the build next-release-4, ran on the camera: three photos with Low and High, and the chart (V camera).

- **The adder works as planned.** The two weights, the place of the layer and its color are right.
- **The enlargement adds a blur that `mist.py` did not have.** The layer that the camera added, (256 x High - 171 x Off) / 85, equals the layer of `mist.py` after a Gaussian blur with a
  sigma of 18 pixels at a width of 1600, on all four pictures. `mist.py` has this blur now. On the chart it is then within 3 levels of the camera at every place.
- **Small lights lose more than planned.** With the blur, the near-white places of the five filter pairs change by -24, -10, -3, -10 and -7 levels at High. The real filter gives
  -8, -7, -5, -3 and 0. Large white areas stay white. The results with the real filter in the section above were computed without the blur.
- **The distance from the real photos is almost the same:** the mean differences over the five pairs add up to 65.8 with the blur and 65.6 without it. The tones are farther off in the
  lanterns (4.7, not 2.9) and the harbor (5.6, not 4.0).
- **No change to the firmware.** Sharpening the layer, and making lights larger in it, were tried in Python. The best one gives -19 for the lanterns, not -24, and a sum of 66.3. Side by side the
  pictures look the same.
- The first run of the case `mist` failed. Its places ignored the correction of the lens, which moves the chart by up to 30 pixels, and its numbers came from a model without the blur. Both are
  corrected.
