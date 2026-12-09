# Mode screen pictures of myset-panel-2 (2026-12-09)

All from the emulator, Disable IBIS variant, English, no card, made by
`experiments/2026-12-08-myset-panel/scripts/states2.sh` (branch `exp/myset-panel`). The gray area is where the camera
shows the mode screen's picture, which holds the places' labels and strips: the emulator has no picture data. Each file is the whole 720 x 480 screen.

A file is named STATE-SHOT.png. This folder holds some of them; `states2.sh` makes the full set (a copy was staged in
`build/myset-panel-2/pictures/`, with the contact sheet, which holds the owner's photos and is not in the repository).

| STATE | Settings |
|---|---|
| `row-on-0-saved` | Mysets for iAUTO On, no Myset saved |
| `row-on-1-saved` | On, Myset2 saved |
| `row-on-2-saved` | On, Myset1 and Myset2 saved |
| `row-on-3-saved` | On, Myset2, Myset3 and Myset4 saved |
| `row-on-4-saved` | On, all four saved |
| `row-off-4-saved` | Off, all four saved |
| `build-empty-settings`, `stock-empty-settings` | The build and Olympus's firmware after a start with an empty settings store (the row Off, iAUTO): the ring, one place per picture |

| SHOT | The keys so far (from live view in P) | What it shows |
|---|---|---|
| `00-live-view` | none | live view before |
| `01-open` | MENU | the screen as it opens, the cursor on P: the place's label |
| `02-setup`, `03-art` | ▶, ▶ | SETUP (the faded label), ART |
| `04-place` | ▶ | the place of iAUTO at once: the Mysets on the strip |
| `place-with-text-line` | 2.5 s later | the same with the text line |
| `05-down-1` to `08-down-4` | ▼ four times | the blue steps down and wraps |
| `09-up-1` | ▲ | one step up |
| `10-scn` | ▶ | SCN: the cells are gone, the label is back |
| `11-place-again` | ◀ | the cells again |
| `12-live-view-after` | MENU | live view: nothing left |
| `after-ok` | MENU, ▶ ▶ ▶, OK, 1.5 s | live view in the Myset, its badge above the mode |
| `13-open-after-ok` | MENU | the screen opened from a Myset: the cursor on P, the label |
| `14-live-view-end` | MENU | live view |
| `15-movie`, `16-pasm`, `17-pasm-up`, `18-setup-from-right`, `19-art-from-left` | MENU, ▶ five times, ▶, ▲, ▶, ▶ | the label on movie (faded), P, M, SETUP (faded) and ART |

`grab-1-from-memdump.png` and `grab-2-from-memdump.png` are made from the card files that the test script's two
screen grabs wrote in the lab run (`grab2png.py`). They equal `row-on-4-saved-place-with-text-line.png` and
`row-on-4-saved-05-down-1.png` in every pixel.

`contact-sheet-stock-photos-and-version-2.png`: left the owner's photos of the stock P/A/S/M column (P rectified to
the screen's 720 x 480), right the lab's layer laid over his photo of the place of iAUTO (rectified; that photo
shows version 1, whose right edge still shows as dark marks beside the strip). The last row is the place's label
over the photo of P chosen.

Pictures that are equal in every pixel (`states.txt`): each `build-empty-settings` picture and its
`stock-empty-settings` one; each `row-off-4-saved` picture and armed-2's; each `row-on-0-saved` picture and its
`row-off-4-saved` one; `12-live-view-after` and `00-live-view` of every state.
