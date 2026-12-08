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
