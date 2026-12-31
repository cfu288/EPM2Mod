# Playback with the USB cable in: design and test plan

## User stories

1. With the cable in, I press the playback button and see my photos as I do without the cable. INFO goes through the
   displays, the Light Box included. I can browse, and I can go back to live view.
2. I can print from the camera over USB as before.
3. Tethering, the webcam and the card functions over USB work as before.
4. After my computer deletes photos, playback and the menus show the photos that are on the card, and only those. When I then
   erase a photo in the camera, that photo goes and no other.
5. While I look at a photo or a menu, my computer cannot take that photo away.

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
less than 100 bytes of code in segment 3. Without the cable the camera does not reach it. Each press of PLAY with the cable in
writes the Debug Log event `playback_usb`: the USB mode, the choice and the webcam word.

Other designs:

- One byte at 0x7ECE15B8, for every mode. A printer that is connected before PLAY loses the print screen.
- One byte in the handler of event 99. Printing from playback is gone.
- A menu row. The USB mode already holds the answer.
- Another cable level for the camera. It froze the camera (probe 083).

## The list of photos after a delete over USB

Camera, 2026-12-30, next-release-2: the computer deleted the newest photo, and PLAY then asked for a photo that was gone.

The camera keeps a list of the photos on the card. Olympus reads the card again (`MOUNT`, 0x7E5B0C1A) at a start, at a card
change, after a format and when a computer opens an MTP session. It does not after `DeleteObject`, because stock never opens
playback with the cable in. The list of the menus, such as Sel. Image, is the same one, so stock has the fault there.

`playback.s` keeps no list of its own. It has a flag and calls Olympus's own pair, the two calls that `OpenSession` makes
(0x7F0960FE, then 0x7F096158, without which the next start gets the old list from the flash memory):

| Where | What it does |
|---|---|
| `P_DEL`, `DeleteObject` in MTP | In live view: Olympus's handler, then the flag. While playback (GUI 0x3xxx) or a menu (0x57xx) shows: the answer 0x2019, busy, before anything is deleted |
| `P_CW`, our card write 0x948B | The flag after each call, because it can write a RAW into a picture folder |
| `P_PLAY`, `startPlay` | With the flag set: reads the card again before the first photo is looked up. When the camera writes a photo (list state 3), our card write has a file open, or an MTP operation holds the card, it tries again for 2 s. After that event 99 opens Olympus's print screen, and the flag stays |
| `P_GUI`, the app task's GUI state | With the flag set and a menu or playback on the screen: the same, without a wait, at each key |

`MOUNT` takes 3 ms with 60 photos and 7 ms with 600 (lab), and it writes the flash memory once. So it runs once before a
screen that needs the list, not after each delete. It closes the open files of the card, and it does not return while a file
number is reserved, which is why the states above are checked first.

Known limits:

- When `MOUNT` itself fails, the list is closed (state 1). PLAY then opens the print screen until the next start or card change.
- A photo that is erased in the camera stays in the computer's list until the camera starts again (measured on next-release-3).
  The program `epm2mod` leaves the MTP session open, so a new connection does not read the card again. In the code `OpenSession` reads it, but
  a session that was closed and opened again was not tested. Whether webcam-19 and the stock camera do the same was not measured.
  It is likely, because this build does not change how the camera erases a photo or fills the computer's list.
- After the newest photo is deleted, the camera can give its number to the next photo, as after a start.

### Code space

`playback.s` is in segment 2 and segment 3. The `sdk api` commands p04 and p34 of the PENPAL accessory, which the owner gave up
on 2026-12-28, make room, and their table words point at a stock `clr d0; retf`. The two functions at the end of p34 stay,
because the commands q01 and q23 use them.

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
| INFO goes through the displays that it has without the cable | E1.1, E1.2 | `info_goes_through_the_displays` | The displays (setting 27) until 0 comes back: 0 and 4, with 8, 7, 10 and 11 when setting 254, 255, 256 and the Light Box row are On |
| The Light Box shows two photos side by side | None: the lab decodes no pictures | `Light Box.two_photos` | Setting 27 is 11, and the outer 88 pixels on the left and on the right each have more than 16 byte values |
| My next photo after playback arrives on the computer | Rehearsal only: the lab takes no picture | `photo_after_playback` | 1 new photo |
| The computer opens live view while a photo shows | E7 | `the_computer_works_in_playback` | Live view after `live 1` |
| The computer takes a screenshot and reads a file while a photo shows | None: the lab has no picture and no USB | `the_computer_works_in_playback` | A picture of 720 x 480 with more than 16 colors; the bytes read are the size in the file list; still 0x3000 |
| The computer restarts the camera while a photo shows | None: the lab has no USB | `a_restart_in_playback` | The camera comes back in MTP on the USB screen 0x6005; live view opens; PLAY gives 0x3000 and `playback_usb` {2, 1, 0} |
| PLAY with an empty card | E15 | None: it would need the owner's photos off the card | No event 99, then live view |
| 90 s with no key | E14 | None: the same code, and 90 s of camera time | 0x3000 after 90 s, then live view |
| PLAY pressed six times quickly | `quick_presses` (both) | The same case | Never another state than 0x3000 and live view when it is quiet; one more way back ends in live view; no firmware error |
| I pull the cable, or switch the camera off, in playback | E8, E9 | By hand, not for a release | The camera switches off |

### After the computer changed the card

"Read again" is the Debug Log event `photo_list` with result 0. It has the number of photos before and after.

| Story | Integration | End-to-end | Pass value |
|---|---|---|---|
| The computer deletes the newest photo, and PLAY shows the one before it. I erase that one in the camera | D1 | `erase_after_a_delete` | Read again once, one photo fewer. 0x3000 with a picture. Exactly these two files are gone, the others have their sizes, and the oldest of my three photos has the same bytes |
| The computer deletes, I look, and I take a photo | D1 | `photo_after_a_delete` | The new file replaces none; the others are as before |
| The computer deletes, and I open a menu | D2 | `a_delete_waits_for_live_view` | Menu 0x57xx, read again once |
| The computer deletes while I look at a photo or a menu | D3 | `a_delete_waits_for_live_view` | 0x2019 twice, `delete_refused` twice, the photo has the same bytes; in live view the delete works |
| The computer deletes everything | D4 | None: it would need the owner's photos off the card | Read again once for all deletes, 0 photos, "No Picture" |
| PLAY while the camera writes a photo for more than 2 s | D5 | None: no key sequence keeps the camera writing | Not read, photos 0, event 99; the next PLAY shows 4 photos |
| The computer deletes, I look, and the camera starts again | D6 | `a_start_after_a_delete` | The same number of photos, 0x3000 with a picture |
| The computer writes a file | D7 | None: no case of the suite writes into a photo folder | Read again once, the same number |
| Nothing was deleted | D1 | `play_shows_my_photos` | Not read again |

next-release-2 is the control: the lab shows the fault there. After a delete it keeps 5 photos and looks up number 5, and it
deletes a photo while that photo shows (2026-12-30).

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

The D lines start with five photos in two folders, the newest a RAW with its JPEG, and with an open MTP session. The lab has no
USB, so it calls the handlers of `OpenSession`, `DeleteObject` and the card write by itself, in the console's task. D5 sets the
list's state to 3 by hand.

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

With a person: pull the cable in playback (the camera switches off).
