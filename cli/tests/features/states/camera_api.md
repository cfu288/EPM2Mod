# Camera API

A Python program works the camera over USB with one class, `epm2mod.camera.Camera`. Each public method has a row here, and a case that covers it.

```mermaid
flowchart TD
    closed["Plugged in<br/>no program has it"]
    open["Open"]
    changed["Settings, mode or<br/>card changed"]
    closed -->|"connect"| open
    open -->|"set, press, photo, ..."| changed
    changed -->|"restored, take_off"| open
    open -->|"A value or a name<br/>that is not allowed"| open
    open -->|"restart"| open
    open -->|"The block ends"| closed
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `camera_api/connect` | The camera is plugged in, or will be soon | `Camera.connect` | The program has an open camera, and it is closed when the block ends | [Tests] |
| `camera_api/state` | No program has the camera | `Camera.state` | The USB mode, the firmware's label and the battery; nothing changes | [Tests] |
| `camera_api/usb-switch` | The camera is in a USB mode | `Camera.usb_switch` to the same one | USB Mode reads back, and the camera does not restart | [Tests] |
| `camera_api/usb-mode` | The camera is open | `usb_mode` | The USB mode that is stored | [Tests] |
| `camera_api/firmware` | The camera is open | `firmware` | The build's label, the same before and after a restart | [Tests] |
| `camera_api/battery` | The camera is open | `battery` | One of the camera's four levels | [Tests] |
| `camera_api/log` | The camera is open | `log` | The Debug Log's records; after a restart a new start is there | [Tests] |
| `camera_api/logging` | Debug Log is On | `logging`, then a screen changes | The record of the change, and no record is lost | [Tests] |
| `camera_api/restart` | The camera is open | `restart` | The camera starts again with the settings of before | [Tests] |
| `camera_api/released` | The camera is open | `released` | Another program has the camera during the block, then this one has it again | [Tests], [Feature cases] |
| `camera_api/clock` | The clock is set | `clock` | The date and time, which go on | [Tests] |
| `camera_api/clock-set` | The clock is set | `clock(set=...)` | A new photo has the new time | [Tests] |
| `camera_api/health` | Live view | `health` | The battery, the memory and the backlight, each in its range | [Tests] |
| `camera_api/health-dark` | The Backlit LCD time is over | `health` | The backlight is off; after a press it is on | [Tests] |
| `camera_api/lens` | A lens is attached | `lens` | The name that a photo has too | [Tests] |
| `camera_api/no-lens` | No lens | `lens` | None | [Tests] |
| `camera_api/get` | The camera is open | `get` | The value that the camera's own table has | [Tests] |
| `camera_api/set` | The camera is open | `set` | The camera's own table has the value, current and stored | [Tests] |
| `camera_api/can-set` | A value was read | `can_set` | True for a value on the allowlist, else false | [Tests] |
| `camera_api/expose` | S mode | `expose` | The shutter time, the ISO and the compensation are set | [Tests] |
| `camera_api/photo-exposure` | `expose` was used | A photo | The photo has the ISO and the compensation | [Tests] |
| `camera_api/refused-value` | The camera is open | `set` or `expose` with a value that is not allowed | An error, and no setting changes, also not the allowed one beside it | [Tests] |
| `camera_api/snapshot` | The camera is open | `snapshot` | Everything that `restore` needs | [Tests] |
| `camera_api/restore-plan` | A setting changed after the snapshot | `restore_plan` | The change is listed, and nothing is written | [Tests] |
| `camera_api/restore` | A setting and the shooting mode changed | `restore` | Both are as in the snapshot | [Tests] |
| `camera_api/restored` | A program changed the camera and fails | The `restored` block ends | The settings and the shooting mode are back | [Tests] |
| `camera_api/gui` | Live view, then the menu | `gui` | The state of each screen | [Tests] |
| `camera_api/peek` | The camera is open | `peek` | The bytes at the address, such as the names of the film simulations that were loaded | [Tests] |
| `camera_api/word` | The camera is open | `word` | Four bytes as a number, such as the address of a name | [Tests] |
| `camera_api/screenshot` | The menu is open | `screenshot` | A picture of 720 x 480 pixels with what the menu draws | [Tests] |
| `camera_api/record` | Live view | `record`, then a menu opens | A video as long as the recording, first with live view and at the end with the menu | [Tests] |
| `camera_api/record-refused` | The camera records a movie or is a webcam | `record` | An error, and no file | [Computer tests of the video] |
| `camera_api/record-cut` | The screen is being recorded | The cable comes out | An error, and the video has what came before | [Computer tests of the video] |
| `camera_api/shutter-count` | The camera is open | A photo | `shutter_count` is one more | [Tests] |
| `camera_api/photo` | Live view | `photo` | One shot more, and its files are on the card | [Tests] |
| `camera_api/photo-late` | A photo is saved slowly | `photo` | It waits, and has the files | [Computer tests] |
| `camera_api/photo-none` | The focus finds nothing, so no file comes | `photo` | An empty list after 150 s, and no key is held | [Computer tests] |
| `camera_api/new-files` | Live view | An action that makes files | `new_files` has each new file once | [Tests], [Feature cases] |
| `camera_api/files` | A photo was taken | `files` | The photo is in the list | [Tests] |
| `camera_api/sync` | A file was removed | `sync` | The list is up to date | [Tests] |
| `camera_api/photo-info` | A photo is on the card | `photo_info` | The film simulation, the exposure and the lens, as another program reads them. Never a serial number | [Tests], [Computer tests] |
| `camera_api/take-off` | Photos are on the card | `take_off` | Whole copies are in the folder, and only then the photos leave the card | [Tests] |
| `camera_api/take-off-differs` | The copy is not the photo | `take_off` | An error, and the photo stays on the card | [Computer tests] |
| `camera_api/free-bytes` | A photo was taken | `free_bytes` | Less by at least the size of the files | [Tests] |
| `camera_api/focus` | S-AF, and light | `focus` | The focus locks, and the exposure is that of the photo after it | [Tests] |
| `camera_api/no-focus` | No lens | `focus` | Not locked, no photo, and the button is not held | [Tests] |
| `camera_api/not-live-view` | Playback, and for `focus` a menu too | `photo` or `focus` | An error, and no key is pressed | [Computer tests] |
| `camera_api/develop` | A RAW is the last picture | `develop` | The new JPEG, with the film simulation that was asked for | [Feature cases] |
| `camera_api/movie` | The movie button has REC | `movie` | The new movie is whole | [Feature cases] |
| `camera_api/webcam` | No program has the camera | `Camera.webcam` | A Full HD stream on the computer | [Feature cases] |
| `camera_api/flash` | An image, its sha256 and a camera on its USB screen | `Camera.flash` | The camera runs the new version. A person watches it | [Feature cases] |
| `camera_api/write-card` | No such file on the card | `write_card` | The file reads back byte for byte | [Feature cases] |
| `camera_api/read-file` | A file is larger than one cluster of the card | `read_file` | Its bytes | [Feature cases] |
| `camera_api/remove-file` | A file of ours is on the card | `remove_file` | That file goes, and no other | [Feature cases] |
| `camera_api/root-files` | A file was written | `root_files` | Its name is in the list | [Feature cases] |
| `camera_api/refused-name` | The camera is open | `read_file` or `remove_file` with a name that is not on the card or not allowed | An error, and the card is as it was | [Computer tests] |
| `camera_api/looks` | A look pack is loaded | `looks` | The names that the photos have, in the order of the ART menu | [Tests], [Feature cases] |
| `camera_api/load-looks` | The camera has other film simulations | `load_looks` | The new ones are in the ART menu. With the bytes that it returned, the old ones are back | [Tests] |
| `camera_api/film` | A film simulation is in the ART menu | `film` | ART mode with that film simulation | [Tests] |
| `camera_api/refused-film` | The ART menu has no such name | `film` | An error, and no key is pressed | [Tests] |
| `camera_api/live-view` | A menu is open | `live_view` | Live view | [Feature cases] |
| `camera_api/press` | Live view or a menu | `press` | The camera did what the key does | [Feature cases] |
| `camera_api/until` | The camera acts later than the key | `until` | It goes on as soon as the camera did | [Feature cases] |
| `camera_api/menu` | Live view | `menu` | The setting has the chosen value, and live view shows | [Feature cases] |
| `camera_api/open-menu` | Live view | `open_menu` | The rows of the tab | [Feature cases] |
| `camera_api/select` | A menu page | `select` | The cursor is on the row | [Feature cases] |
| `camera_api/rows` | A menu page | `rows` | Each row's text, state and value | [Feature cases] |
| `camera_api/ids` | A menu text | `ids` | The rows that have it | [Feature cases] |
| `camera_api/page` | A menu page | `page` | The data of the page that shows | [Feature cases] |
| `camera_api/block` | A menu page | `block` | One block of the menu's data | [Feature cases] |
| `camera_api/place` | Live view | `place` | The mode screen with the cursor on the mode | [Feature cases] |
| `camera_api/mode` | Live view | `mode` | The shooting mode | [Feature cases] |
| `camera_api/dial` | A shooting mode or a Myset | `dial` | Its number | [Feature cases] |
| `camera_api/offered` | The mode screen is at iAUTO | `offered` | The Myset that it shows | [Feature cases] |
| `camera_api/myset` | A Myset is saved | `myset` | The Myset is on | [Feature cases] |
| `camera_api/save-myset` | Any settings | `save_myset` | The Myset turns on with those settings | [Feature cases] |
| `camera_api/read-myset` | A Myset is saved | `read_myset` | Its settings, with which a photo is then taken | [Feature cases] |
| `camera_api/card-free` | The card may be in use | `card_free` | It waits until no photo is written, so that Fn works | [Feature cases] |

[tests]: ../test_camera_api.py

[feature cases]: ../

[computer tests]: ../../component/test_camera_actions.py

[computer tests of the video]: ../../component/test_camera_record.py
