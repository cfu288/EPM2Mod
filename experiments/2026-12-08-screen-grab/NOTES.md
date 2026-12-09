# Screen grabs from the camera's display memory (2026-12-08)

Question: can a camera script copy what the rear screen shows to the card, so that the computer makes a PNG of it?
Labels: **V** verified (code read here, or a lab run named here), **I** inferred, **U** unknown. "Lab" is the
emulator's boot lab. Nothing here ran on a camera.

## 1. Where the pixels are

| Plane | Address, size | Format | Palette | Label |
|---|---|---|---|---|
| Menu and icon plane (texts, rows, icons, the mode screen's text line) | 0xBE1F4200 and 0xBE277600: two pages of 896 x 600 bytes; 720 x 480 are shown | 8 bits a pixel, the low 7 bits index the palette | 128 words; a RAM copy at 0x605AFAF4 (a second at 0x605AFD54) | V lab: the display controller's register +0x4C holds one of the two addresses, and the RAM copy equals the palette registers at each grab |
| Shade plane (the dark shade behind a menu) | 0xBE2FAA00 and 0xBE33C400: two pages of 448 x 600 bytes | 4 bits a pixel, low nibble first | 16 words; a RAM copy at 0x605AFCF4 (a second at 0x605AFF54) | V lab (register +0x48) |
| Frame plane (AF frames in live view) | 0xBE37DE00 and 0xBE3BF800: two pages of 448 x 600 bytes | 4 bits a pixel; index 7 is transparent | registers only (+0x300); no RAM copy found | V lab (register +0x44); the colors I |
| Video plane (live view, a played picture, the menus' background, **the mode screen's tiles**) | not known. The table at 0x605D7D48 (17 records of 24 bytes, a pointer at +12) gives a play handle's YC buffer (0x7E94D0EF) | YCbCr (the decoder's output, 0x7E9444D4); 4:2:2 is I | none | U: the lab plays no picture, so the table is zero there |

The six OSD pages are one range, 0xBE1F4200 to 0xBE4011FF (2,150,400 bytes). A palette word is
A << 24 | Cr << 16 | Cb << 8 | Y. Which page the display shows is in the display controller's register, which
`file memdump` cannot read (it reads only the RAM alias 0xA0000000 | address & 0x1FFFFFFF, V code 0x7E5C3415): the
converter writes both pages. In the lab the two pages were equal at every grab.

**The mode screen's tiles are not in the OSD planes.** Each cursor position is one full-screen JPEG (ROM pictures
347 to 359, the "picture" of the entry table), which PLAY_MAIN reads from the flash's picture area 0x41040000 with
`play_rom_load_pic` 0x7E94A4F5 and decodes to the video plane (V code; V lab: with the lab's stand-in off the
firmware asks for resource type 3, number 351, and the read gives 0xFF bytes, because the update file does not hold
that area). So a grab of the OSD planes shows the mode screen as the lab shows it: the text line and the MENU
icon. The tiles need the video buffer (section 4).

## 2. The lab proof

`scripts/grab.src` (63 operations, 456 B compiled) for armed-2, Disable IBIS variant:
`uv run python gen/card-runner/script.py --build armed-2 --disable-ibis check experiments/2026-12-08-screen-grab/scripts/grab.src`
gave PASS (exit status 0) in the three runs of a check (lab state, menu history, mode M). In each run the nine
dumps gave `status = 0x0000`, and the card held `EPM2SnA.BIN` (2,150,400 B), `EPM2SnB.BIN` (1,184 B) and
`EPM2SnC.BIN` (408 B) for n = 1, 2, 3. `scripts/grab2png.py` made a PNG per grab and page; each of the 6 PNG files
of a run has the same 1,036,800 pixel bytes as the lab's own screenshot at the dump's operation (0 bytes differ, all
three runs): the mode screen with the cursor on the Myset entry, Shooting Menu 1, and the Custom Menu's list of
groups. That proves the addresses, the strides, the palettes' RAM copies and the composition, in the lab (V).

## 3. What a camera run needs

| Point | Finding | Label |
|---|---|---|
| The camera's deny-list | `file memdump` starts with none of the 12 shell prefixes (`file f`, `file rm`, `file meml` are the `file` ones): the runner of armed-2 ran all nine | V lab |
| The computer's guard | new: three line forms in `data/cam/allow.json`, one address and length each; `camshell.NEVER` lets only the names `EPM2S1A.BIN` to `EPM2S9C.BIN` past; the guard wants `file cd /` first and writes a file once in a run; `script.py` lets a script add these files to the card | V (unit test `test_screen_grab_dumps`, the check above) |
| Card files | 2,151,992 bytes per grab; 6.2 MiB for this script | V lab |
| Time | not measured: lab time is not camera time. One grab is one file write of 4,200 sectors | U |
| A card write with a menu open | memdump is one write request straight from memory, with no buffer of its own (V code). The runner waits before each shell line until no card write is under way. 27 dumps in 3 lab runs: none failed, the menus went on, the camera started again. The failed second write that the first runner's notes record (status 0x1418) did not come back | V lab; U camera |
| Over USB | the same three lines pass `epm2mod cam`. In Storage mode the screen is black and the computer may have the card mounted: do not send them there | I |

## 4. What a first camera run would prove

1. That runner 2 runs `file memdump` with a menu open on a real body (status, the files on the card, the log).
2. That the planes and palettes are at the lab's addresses: grabs 2 and 3 must be readable menus.
3. Which buffer holds the mode screen's tiles: `EPM2S1C.BIN` is the play buffer table while the mode screen shows.
   A second run then dumps that buffer (one more allowed range), and the converter gets a YCbCr reader.

Not staged, no build made, nothing sent to a camera.

## 5. Other routes

- A screen-capture function in the firmware: none found. The strings have no capture or save of the screen; the
  `osd` shell commands draw test shapes and print the planes' state (I: strings only, the commands were not run).
- HDMI: the firmware lays out menus for HDMI output (`api_tft_Get_OSD_Area_HDMI`, `make_image_hdmi_sub_display …
  menu_area`), so menus should show there (I); the mode screen is U. It needs a capture device.

## 6. The picture behind the mode screen (2026-12-09)

Question: where is the full-screen picture of the mode screen, so that a camera script can bring back a whole
screenshot? Section 1 left it unknown and sections 3 and 4 looked in the play buffer table, which is empty on the
camera too (myset-panel-1 and myset-panel-3, 2026-12-09). Nothing here ran on a camera. "Lab" is the boot lab on
myset-panel-3 (Disable IBIS) with `scripts/bgtrace.mjs`: a made-up picture area in the lab's flash (a directory at
0x41040000 whose records all name one 640 x 480 JPEG) and PLAY_MAIN's ROM load not faked. The lab has no IMG engine:
the decode and the resize are answered "done" and move no pixel.

### 6.1 What the firmware does at each cursor position

| Step | Finding | Label |
|---|---|---|
| 1 | `api_play_Play_Rom` (queue 80, command 5) takes a play buffer of type 0x300 (handle 0x301) | V lab |
| 2 | `play_rom_load_pic` allocates 0x2B1C0 bytes and `play_res_read` reads the picture's JPEG file from flash into them. The buffer was at **0xBE0C2840** in each of three loads | V code, V lab |
| 3 | The JPEG is decoded to memory area 0x2101, **0xBE016000**: the IMG job has source 0xBE0C2840, destination 0xBE016000, the file's length, width 640, height 480, line length 640 | V lab (the job's fields); the pixels U |
| 4 | Queue 80, command 1: a second IMG job (type 0x14) resizes 640 x 480 at 0xBE016000 to **720 x 480 at 0, 0 of a 1024 x 768 buffer**, the memory area Video, 0xBD73E000 or 0xBD8BE000 in turn at each load | V lab |
| 5 | The display controller's register +0x3C (0x9A90003C) gets that buffer's address at each load; it is 0 before the first menu. RAM words 0x60505F40, 0x605060A4 and 0x602AD9C8 held the same address after each of three loads | V lab. That +0x3C is the video plane's address: I (the area's name, and what is resized into it) |
| 6 | The play buffer and the 0x2B1C0 bytes are freed (so the play buffer table is empty at a grab). Nothing clears them: 2.5 s later the whole JPEG file was still at 0xBE0C2840 | V lab |

The memory manager's table (RAM 0x60515000, records of 52 bytes: a 16-byte name, +28 the first buffer's address, +32
a buffer's size, +36 the number of buffers << 16 | the area's id << 8, +44 height << 16 | width) names the areas (V
lab):

| Area | Address | Size of a buffer | Buffers | Width x height |
|---|---|---|---|---|
| Video (id 0x0F) | 0xBD73E000 | 0x180000 | 2 | 1024 x 768 |
| MENU_BG (id 0x21) | 0xBE016000 | 0xD7A00 (883,200) | 1 | 720 x 480 |
| Osd256, Osd16, Osd8 (ids 0x13, 0x12, 0x11) | 0xBE1F4200, 0xBE2FAA00, 0xBE37DE00 | 0x83400, 0x41A00, 0x41A00 | 2 each | the planes of section 1 |

The 0x2B1C0 bytes for the JPEG file are the end of MENU_BG: 0xBE0C2840 + 0x2B1C0 = 0xBE016000 + 0xD7A00. Before
them MENU_BG has 0xAC840 bytes: 736 x 480 x 2 and 64 more (I: lines of 736 pixels, the next multiple of 32 above
720, of 2 bytes a pixel, and the allocation's head).

| Point | Finding | Label |
|---|---|---|
| The format of the decoded picture and of the video page | 2 bytes a pixel by the areas' sizes, so YCbCr 4:2:2. Packed or two planes, and the order of the bytes: U | I, U |
| The camera's addresses | The same table gave the Osd areas, and their addresses are the camera's (section 1, myset-panel-1). For Video and MENU_BG: I | I |
| The size of a picture file | At most 0x2B1C0 - 0x400 = 175,552 bytes: the reader 0x7E6753CC refuses a longer one | V code |
| The flash address and length of each picture | Record n of the directory's RAM copy: 0x6059A8D0 + 16 n, `{u32 address, u32 length}` (0x7E674DF5 copies 8192 bytes from flash 0x41040000 to 0x6059A8B0; the records start 32 bytes in). The pictures 347 to 359 are at 0x6059BE80 | V code |
| `file memdump` on flash | Not possible. It reads 0xA0000000 \| (address & 0x1FFFFFFF), so 0x41040000 would read RAM at 0xA1040000 (0x7E5C3415). The `flash` commands are on the camera's deny-list. The file comes from RAM instead (step 6), at the offset (flash address & 0x1FF) of its buffer | V code |
| How the planes lie over the picture | From the bottom: video, frames (+0x44), shade (+0x48), menu and icon plane (+0x4C). A plane's pixel is mixed by its palette word's A, 0 to 15, as A / 15. The 8-bit plane has no fixed clear index: the firmware clears it with 0xFF, palette entry 127, whose A is 0. The frame plane is cleared with index 7 | I: the lab composes so, and no register was read for the order or the mixing |

### 6.2 The camera script and the converter

`scripts/modescreen-shot-1.src`, for myset-panel-3 as it is on the camera (Disable IBIS): 87 operations, 797 bytes
compiled. It saves Myset1 to Myset4 with the camera's settings (so that the Myset place lists four on any camera),
sets Mysets for iAUTO to On, and stops three times on the mode screen: as it opens, on the Myset place (MENU, then
RIGHT three times), on the movie place (RIGHT twice more).

| Part | `file memdump` | Bytes | Holds |
|---|---|---|---|
| A, B | be1f4200 2150400; 605afaf4 1184 | 2,151,584 | the planes and palettes (section 1) |
| D | be016000 883200 | 883,200 | MENU_BG: the decoded picture, and its JPEG file from 0xAC840 |
| E | bd73e000 3145728 | 3,145,728 | the two Video pages |
| F | 60505f40 512 | 512 | word 0: the shown page's address |
| G (stop 1) | 6059a8b0 8192 | 8,192 | the picture directory |
| H (stop 1) | 60515000 4096 | 4,096 | the memory table |

18,555,360 bytes in a run. The run of myset-panel-3 wrote a part A in 0.13 s (the Debug Log's times of its
operations: about 16 MB/s, V camera), so the dumps take about 1.2 s; the keys and waits take about 50 s.

The check: `uv run python gen/card-runner/script.py --build myset-panel-3 --disable-ibis check
experiments/2026-12-08-screen-grab/scripts/modescreen-shot-1.src` gave PASS (exit status 0): three lab runs, all 17
dumps with `status = 0x0000`. Staged in `build/modescreen-shot-1/` (the main checkout; `SHA256SUMS`), with
`scripts/arm-modescreen-shot-1.txt` as `host/arm.txt`. Not sent to a camera.

What the check needed, on the computer only: `camshell.GRAB_FILE` lets the parts A to H past (before: A to C), and
`data/cam/allow.json` has one line form per new part, each with its one address and length. The camera's deny-list
has no prefix of `file memdump` (section 3), so the build on the camera runs the script as it is.

`scripts/shot2png.py DIR N OUT.png` makes one PNG of a stop. It reads the JPEG file from part D and decodes it
(Pillow). It decodes the shown video page (part F names it) in each of 12 YCbCr 4:2:2 and 4:2:0 layouts and takes
the one nearest to the JPEG. With a mean difference under 12 of 255 the PNG's picture is the video page's pixels,
else the JPEG stretched to 720 x 480; then the planes go over it as in `grab2png.py`. Its first output line says
which picture it used, and it prints the layout and the difference for part D's decoded picture too.

| Test | Result |
|---|---|
| `shot2png.py --selftest`: a made-up JPEG at an odd offset of part D; the decoded buffer and each video page written as packed YUYV, packed UYVY and two planes; with and without part F; no part E; an empty page; no JPEG | pass (exit status 0): each layout and page found, the picture within 3 of 255 of the JPEG's |
| The three stops of the lab check (no picture in the lab): each PNG against the lab's own screenshot at the dump's operation | equal in every pixel, three of three |
| `bgtrace.mjs` with the made-up picture: parts A, B, D, E, F read from the lab's memory after a load | the JPEG is found and decoded, and the PNG shows it under the text line's bar and the MENU icon |

### 6.3 Unknown until the camera run, and what settles each

One run of `modescreen-shot-1` settles the first four; `shot2png.py` prints the evidence.

| Unknown | Settled by |
|---|---|
| Video and MENU_BG are at the lab's addresses on the camera | part D holds a JPEG at 0xAC840 or just after; if not, part H gives the camera's addresses for a second run |
| The JPEG file is still whole in RAM at the dump, and Pillow decodes Olympus's file | `shot2png.py` prints `JPEG in part D: 640 x 480` |
| The layout of the decoded picture and of the video page | the printed nearest layout and its difference. Over 12: look at part E by hand with the JPEG as the reference, and add the layout to `layouts()` |
| The page that part F names is the one with the current place's picture | the same line: the named page must be the near one |
| The color range and the resize filter of the video page, the planes' order and mixing on the panel | the PNG of stop 2 beside the owner's photos of the same screen (`build/fw-test/myset-panel-1/owner-photos/`): no new run |
| The other ten pictures (347 to 359 are 13; a run has three) | a script with one stop per cursor position and part D only (883,200 bytes a stop); part G of this run gives each one's length |
