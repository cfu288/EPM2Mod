# Mode screen pictures of myset-panel-1 (2026-12-08)

All from the emulator, Disable IBIS variant, English, no card, made by
`experiments/2026-12-08-myset-panel/scripts/states.sh` (branch `exp/myset-panel`). The gray area is where the camera
shows the mode screen's picture: the emulator has no picture data. Each file is the whole 720 x 480 screen.

A file is named STATE-SHOT.png. This folder holds the pictures that the notes name; the full set of 132 is made by
`states.sh` (a copy was staged in `build/myset-panel-1/pictures/`).

| STATE | Settings |
|---|---|
| `row-on-0-saved` | Mysets for iAUTO On, no Myset saved |
| `row-on-1-saved` | On, Myset2 saved |
| `row-on-2-saved` | On, Myset1 and Myset2 saved |
| `row-on-3-saved` | On, Myset2, Myset3 and Myset4 saved |
| `row-on-4-saved` | On, all four saved |
| `row-off-4-saved` | Off, all four saved |
| `row-on-4-saved-from-iauto` | On, all four saved, the camera in iAUTO: the screen opens with the cursor on the list |
| `build-empty-settings`, `stock-empty-settings` | The build and Olympus's firmware after a start with an empty settings store (the row Off, iAUTO): the ring, one place per picture |

| SHOT | The keys so far (from live view in P) | What it shows |
|---|---|---|
| `00-live-view` | none | live view before |
| `01-open` | MENU | the screen as it opens, the cursor on P |
| `02-setup`, `03-art` | ▶, ▶ | SETUP, ART: stock |
| `04-place` | ▶ | the place of iAUTO at once: the list |
| `place-with-text-line` | 2.5 s later | the same with the text line |
| `05-down-1` to `08-down-4` | ▼ four times | the highlight steps down and wraps |
| `09-up-1` | ▲ | one step up |
| `10-scn` | ▶ | SCN: the list is gone |
| `11-place-again` | ◀ | the list again |
| `12-live-view-after` | MENU | live view: nothing left |
| `after-ok` | MENU, ▶ ▶ ▶, OK, 1.5 s | live view in the Myset, its badge above the mode |
| `13-open-after-ok` | MENU | the screen opened from a Myset: the cursor on P, no list |
| `14-live-view-end` | MENU | live view |

`grab-1-from-memdump.png` and `grab-2-from-memdump.png` are made from the card files that the test script's two
screen grabs wrote in the lab run (`grab2png.py`). They equal `row-on-4-saved-place-with-text-line.png` and
`row-on-4-saved-05-down-1.png` in every pixel. `font-inline-glyphs-00-7f.png` shows the font's inline glyphs 0x00 to
0x7F, eight a row (a debug build): My1 to My4 are 0x2B to 0x2E, the triangles 0x37 and 0x39.

Pictures that are equal in every pixel (`states.txt`): each `build-empty-settings` picture and its
`stock-empty-settings` one; each `row-off-4-saved` picture and armed-2's; `10-scn` of every On state and of the Off
state; `12-live-view-after` and `00-live-view` of every state; `row-on-0-saved` and `row-off-4-saved` on the place.
