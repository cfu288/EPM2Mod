# Playback with the USB cable in: design and test plan

## User stories

1. With the cable in, I press the playback button and see my photos as I do without the cable. INFO goes through the
   displays, the Light Box included. I can browse, and I can go back to live view.
2. I can print from the camera over USB as before.
3. Tethering, the webcam and the card functions over USB work as before.

## Where the camera decides (read in the stock code)

| Address | What it does |
|---|---|
| 0x7ECE1501 `startPlay` | Every start of playback with a USB cable runs it. At 0x7ECE15BA, with the cable in, it posts app event 99 |
| 0x7EEF374C | The one entry for event 99 in the table from app events to screen events: 0x9300 `EVT_ST_CHANGE_USB` |
| 0x7EDBA7C7 | 0x9300 while a photo shows: the print screen |
| 0x7EDB56B1, 0x7EDB67DE, 0x7EDB6855 | 0x9300 while a movie shows: playback ends, and the USB screen 0x6005 opens |
| 0x7ECE1839, 0x7ECE18C6 | The end of playback. PLAY, a half press and MENU name live view or the menu. Only an end that the app itself asks for (0x7ECE1808, no card) goes to the USB screen when the cable is in |

So one event explains both camera records of webcam-17: the print screen after two photos (probe 082) and the USB screen
0x6005 with a movie as the newest file (probe 080).

0x605EFE80 is the USB mode: 0 none, 1 Storage, 2 MTP, 3 and 4 print. The camera writes it at each connection
(0x7ECE0861). An unplug in mode 2 switches the camera off, so a 2 from an earlier connection does not stay.

## Design

The build has webcam-19 as its base. `startPlay` posts event 99 only when the mode is not 2 or a webcam session holds the camera. The change is one jump and
51 bytes of code in segment 3. Without the cable the camera does not reach it. Each press of PLAY with the cable in
writes the Debug Log event `playback_usb`: the USB mode, the choice and the webcam word.

Other designs:

- One byte at 0x7ECE15B8, for every mode. A printer that is connected before PLAY loses the print screen.
- One byte in the handler of event 99. Printing from playback is gone.
- A menu row. The USB mode already holds the answer.
- Another cable level for the camera. It froze the camera (probe 083).

## Test plan

Integration cases run in the emulator (E1 to E16 are the lines of `lab.mjs`, below). End-to-end cases run on the camera
over the cable, with nobody at it. A name without a feature is a case of `playback over USB`. "Both" is one case that runs
in both places. The camera cases also run in the emulator before the camera run, as rehearsals.

"Playback" is GUI state 0x3000. "Live view" is 0x5100 or 0x5000: the camera shows the second as often (2026-12-30), and the
lab never. Each camera case starts on the USB screen 0x6005 and opens live view itself. On webcam-17 the print screen also has 0x3000, so each case
also asks for `playback_usb` with mode 2, photos 1 and webcam 0.

### Playback

| Story: with the cable in, ... | Integration | End-to-end | Pass value |
|---|---|---|---|
| PLAY shows my photos, and LEFT and RIGHT browse | E1, E3 | `play_shows_my_photos` | 0x3000 at 2 s, after RIGHT and after LEFT; one `playback_usb` {2, 1, 0}; the file list can be read |
| PLAY, a half press and MENU each go back | E4, E5, E6, E16 | `back_to_live_view` | Live view after each of the three |
| The newest file is a movie, and PLAY stays in playback | None: the lab reads a movie as a photo | `a_movie_is_the_newest_file` | 0x3000 at 2 s and 4 s, `playback_usb` {2, 1, 0}, then live view after PLAY |
| INFO goes through the displays that it has without the cable | E1.1, E1.2, `info_goes_through_the_displays` (both) | The same case | Setting 27 after each of six presses: the list of the lab without the cable; 11 is in it with the Light Box row On, and not with it Off |
| The Light Box shows two photos side by side | None: the lab decodes no pictures | `Light Box.two_photos` | Setting 27 is 11, and the outer 88 pixels on the left and on the right each have more than 16 byte values |
| My next photo after playback arrives on the computer | Rehearsal only: the lab takes no picture | `photo_after_playback` | 1 new photo |
| The computer opens live view while a photo shows | E7 | `the_computer_works_in_playback` | Live view after `live 1` |
| The computer takes a screenshot and reads a file while a photo shows | None: the lab has no picture and no USB | `the_computer_works_in_playback` | A picture of 720 x 480 with more than 16 colors; the bytes read are the size in the file list; still 0x3000 |
| The computer restarts the camera while a photo shows | None: the lab has no USB | `a_restart_in_playback` | The camera comes back in MTP on the USB screen 0x6005; live view opens; PLAY gives 0x3000 and `playback_usb` {2, 1, 0} |
| PLAY with an empty card | E15 | None: it would need the owner's photos off the card | No event 99, then live view |
| 90 s with no key | E14 | None: the same code, and 90 s of camera time | 0x3000 after 90 s, then live view |
| PLAY pressed six times quickly | `quick_presses` (both) | The same case | Never another state than 0x3000 and live view when it is quiet; one more way back ends in live view; no firmware error |
| I pull the cable, or switch the camera off, in playback | E8, E9 | By hand, not for a release | The camera switches off |

### What stays as it was

| Story | Integration | End-to-end | Pass value |
|---|---|---|---|
| USB Mode Storage: PLAY as Olympus has it | E11 | None: Storage has no command link | Event 99 once, {1, 0, 0} |
| Printing from playback | E10 | None: it needs a printer | Event 99 once, then request 24 |
| A webcam session: PLAY as before | E12 | None: the webcam cases press no PLAY | Event 99 once, webcam 1 |
| No cable: PLAY as before | E13 | None: no cable, no link | No `playback_usb`, then live view |

### The features together

| Story | Integration | End-to-end | Pass value |
|---|---|---|---|
| Myset Cycle on Fn, then PLAY and back: my Myset is still on, and Fn goes on from it | `the_myset_stays` (both) | The same case | Mode dial 54 and the same settings before and after; the next Fn gives Myset4 (dial 56) |
| My lens selected its Myset, then PLAY and back | `a_lens_myset_stays` | None: a person has to change the lens | Mode dial 53, the badge of Myset1 and the same settings and links |
| I open RAW Data Edit from playback, and the JPEG has my Sharpness | `raw_data_edit_from_playback_in_the_lab` | `raw_data_edit_from_playback` | The sharpness that the JPEG records is 2, the value of Custom1 |
| I open RAW Data Edit from the menu with the cable in | `raw_data_edit_from_the_menu_in_the_lab` | `Sharpness in RAW Data Edit.film_simulation` and `.custom2` | The JPEG records 2 (lab), -2 and 2, and -1 (camera) |
| I press PLAY while interval shooting waits | `interval_shooting_as_without_the_cable` | None: the lab runs the camera's own code for it, with and without the cable | The same GUI states with the cable as without it |
| I press PLAY while a movie records | None: the lab records no movie | `a_movie_is_the_newest_file` | The movie records within 10 s of the press, and still 2 s after PLAY; no `playback_usb`. The case ends the movie, also after a failure |
| A snapshot and its restore cover all three features | `a_snapshot_has_the_new_settings` as a rehearsal | The same case | Settings 632, 633, 37 and 47 and the lens links are in the snapshot; after a change of the four settings the restore gives each its old value |

## Lines of the boot lab

`lab.mjs IMAGE STATE CARD OUTDIR [before]` runs them, and `cli/tests/features/test_playback_over_usb.py` judges them.

With `before` the image is webcam-17, and the lab must repeat the camera:

| ID | Event | Pass |
|---|---|---|
| F1 | PLAY, INFO six times, half press, LEFT | Print screen at 0x3000, nothing changes, then 0x600B (probes 075 and 082) |
| F2 | `live 1` from the print screen | Live view 0x5100 (probe 082) |

On the new build, each case starts in MTP after `live 1`, unless the table says otherwise. E3
to E7, E14 and E16 run one after the other on the same camera:

| ID | Event | Pass |
|---|---|---|
| E1.1 to E1.4 | PLAY, then INFO six times, with the Light Box row On and Off, and Backlit LCD 8 s and Hold | GUI 0x3000 without event 99. Setting 27 takes the same values as without the cable, 11 (the Light Box) only with the row On |
| E3 | RIGHT, LEFT | Playback stays |
| E4, E5 | PLAY again; half press | Live view 0x5100. `live_on` and the mode are as before |
| E6 | MENU, then MENU until live view | The menu, then 0x5100 |
| E7 | `live 1` | 0x5100 |
| E8, E9 | Unplug; ON/OFF | The camera switches off, as on webcam-17 |
| E10 | No cable, PLAY, then plug in and OK | The print screen, then request 24 (USB screen), as stock |
| E11 | USB mode Storage, PLAY | Event 99, as stock |
| E12 | Webcam session, PLAY twice | Event 99, as on webcam-17 |
| E13 | No cable, the mode word 2 by hand, PLAY twice | No log record, then live view |
| E14 | 90 s without a key, then PLAY | Playback stays, then 0x5100 |
| E15 | Empty card, PLAY twice | No event 99, then 0x5100 |
| E16 | PLAY six times | Playback and live view take turns |

What the lab makes up:

- **The cable:** its level is "in" (system controller port 3 low) from before the first instruction. E8 and E10 change it
  with `ui key skey 1024`. With this start value ON/OFF does nothing in the lab, on webcam-17 too and in every
  screen, so E9 plugs the cable in after the start.
- **The USB link:** the connect answers 0, the event "connected" is put into the app's queue, and `live` calls the stock
  link callback and writes `live_on` and `writes_off`.
- **The pictures:** the lab draws none, and it reads a movie file as a photo. So the movie case is read in the code only.
- **Settings:** INFO's three displays that wait for a decoded picture (settings 254 to 256) are off.

- **The card:** the lab can end a card access with a false error, and PLAY then opens the card warning 0x3002, on webcam-17
  too. `lab-serve.mjs` therefore clears word +48 of the card's command record before each command.

## Limits of the camera cases

Each playback case makes the photos that it needs when the card has none, and takes them off again.

With a person: pull the cable in playback (the camera switches off), and print once from a printer.
