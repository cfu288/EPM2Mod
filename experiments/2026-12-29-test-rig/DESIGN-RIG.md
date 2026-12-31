# A test rig for EPM2Mod, and the order to build it in

**The rig that was built differs from this plan, and it has no relays.** See [RIG.md](RIG.md) and [BUILD.md](BUILD.md).

Design of 2026-12-08. Nothing here is built or bought. Each claim has a label. **Manual** means read in the E-PM2
manual (`.local/references/manual_epm2_ENU.pdf`, page given). **Project** means read in this repository's notes.
**Maker**, **seller** and **project docs** name the kind of web page a part's claim comes from. **Inferred** is my
reasoning. **Unknown** has a probe in section 4. A price marked "estimate" was not read on a page today.

## 1. The short version

EPM2Mod changes the firmware of the Olympus PEN E-PM2. The emulator checks start-up and menus. It has no sensor,
no picture and no real timing, so every picture, focus, exposure and timing check needs a real camera, and today a
person. The owner's goal is "auto build, auto test, then auto ship with minimal human interaction". The rig is one
camera body on a bench, an old NUC (a small PC) beside it, and enough switched hardware that a program can bring
the camera to a known state, run a test, read the result and recover from a hang.

The camera can already do much of this without hardware. Over the USB cable in Storage mode a Linux machine runs
shell commands and reads the card. A compiled script on the card presses keys, sets settings and takes pictures,
and writes a log. So the rig only has to supply what a cable and a script cannot. That is power, the two buttons
that no software reaches, light, a view of the screen, and motion.

| Tier | What it is | What it gives |
|---|---|---|
| 1. Power and connection | The NUC, the data cable on a switchable hub port, a dummy battery on a relay, two servo fingers on ON/OFF and OK | A program can switch the camera on, off and hard-reset it, stage files, flash a build and recover a bad one |
| 2. A fixed scene | A rail with the camera, focus targets at known distances and the color checker, in a dark box with one switched lamp | Repeatable pictures. Exposure, ISO, focus distance and interval checks give the same numbers every night |
| 3. Seeing the screen | A webcam in a printed hood over the rear screen | Checks of what the panel really shows: frozen live view, peaking lines, the level gauge, the preview after a shot |
| 4. Motion | A servo that rolls the cradle, with a tilt sensor for truth | The level gauge against known angles |

**Build first** the dummy battery on a relay and the data cable on a hub port that really cuts power (about
60 to 90 USD), then the two servo fingers (about 45 to 55 USD). Before buying, do the five free probes at the top of
section 4. One firmware item decides how useful Tier 1 is. Today a scripted run starts from a menu row, by hand. Until
a run can start with no keys (section 2, row 3), the rig can flash, recover and read, but cannot start a test alone.

Three findings shape the design.

- **HDMI is not a screen-capture route.** The body has an HDMI micro connector, but the manual says the monitor
  turns off with the cable in, that "you cannot shoot pictures or movies when the HDMI cable is connected", and that
  HDMI gives no output while USB is connected (manual, page 80). A webcam over the screen is the route.
- **The film simulation checks need no light.** The project scores each film simulation from a synthetic RAW file
  that the camera develops, because "photographing charts brings errors as large as what is measured" (project,
  `docs/dev/film-emulation.md` §2). The rig's lamp has to be repeatable. It does not have to be a color-lab lamp.
- **The battery door is the first unknown.** The manual's system chart lists the BLS-5 battery as the only power
  supply and no mains adapter (manual, pages 117 to 120). Sellers list USB couplers for this body. Nobody states
  how the cable leaves the compartment.

## 2. Every camera check, and what removes the person

"Runner" is the card runner, the firmware part that runs a compiled script from the card (project,
`docs/dev/camera-scripts.md`). "USB live" is the candidate mode in which the camera keeps shooting while connected
(project, `experiments/2026-12-08-usb-live/PLAN.md`; its third build is not flashed). "Cheaper" counts the money
and the hours to the first unattended pass.

| # | Check | What a person does today | Hardware that removes the person | Firmware or software that removes the person | Cheaper |
|---|---|---|---|---|---|
| 1 | Flash a build | Copies the file to the card, holds OK, presses ON/OFF, waits for the lamp, power-cycles | Two servo fingers (Tier 1). The file goes to the card over USB Storage | USB flashing. Research only | Hardware. Build the fingers |
| 2 | Switch on into shooting | Presses ON/OFF. A cable start always ends in Storage, also with USB Live on (project, PLAN §12, U8) | The ON/OFF finger | A shell line that leaves Storage for shooting, or a cable start that goes live. Neither exists | Hardware, and the finger is needed for row 1 anyway |
| 3 | Start a scripted run | Walks the menu to Run EPM2CMD.BIN, about 15 key presses | A finger per button. Do not build this | Start over the cable (built, not proven), or a script file that starts by itself at the first live view | Firmware, by far |
| 4 | Read the log and the photos | Switches off, moves the card | None needed. A hub port switched on gives Storage mode and the card | Log read over the cable in live mode (written, not proven). Photos have no live route | Storage mode, which works today |
| 5 | Clear a hang | Takes the battery out | Dummy battery on a relay (Tier 1) | None. A hung processor runs no code | Hardware only |
| 6 | Settings and counters before and after a flash | Runs `epm2mod cam` with the cable in | A switched hub port, so no hand plugs the cable | Exists | Done once Tier 1 stands |
| 7 | Film simulation color accuracy | Loads the look pack, picks each ART entry, runs RAW Data Edit on the test RAW, moves the card | None. No scene, no light | A runner script for the key sequence, and the ART BKT developer tool, which develops one RAW in every entry | Firmware. A chart under a lamp cannot reach the 1 ΔE the fits work at |
| 8 | A film simulation reaches a real photo and live view | Shoots, looks | Fixed scene (Tier 2) for the photo. Webcam (Tier 3) for a coarse live-view look | The Debug Log's stage events and the EXIF color matrix and name | Firmware for "the right tables ran". Tier 2 for an end-to-end picture |
| 9 | Exposure and ISO behaviour (ISO LOW, lowest shutter speed) | Shoots sets of frames by hand. The log of 2026-12-07 notes "the light was not steady" | Fixed scene with a steady lamp (Tier 2) | Runner sets ISO and mode and shoots. The log's ISO events carry the sensor values | Both are needed. The lamp gives the RAW levels meaning |
| 10 | Autofocus | Aims at an object, watches | Focus targets at known distances (Tier 2) | Runner half-presses. EXIF holds the focus distance | Tier 2, a few printed targets |
| 11 | Snap focus distance | Sets a distance, shoots, judges sharpness | A staircase of targets at known distances, all in one frame. The sharpest one tells the distance. No motion | EXIF focus distance or a lens position in the log, if the lens reports one (unknown) | Try EXIF first. The staircase is the truth check |
| 12 | Focus peaking | Looks at the screen in MF, turns the focus ring, shoots, checks the preview | Webcam over the screen (Tier 3) | A screen dump from display memory by the shell's `file memdump` would show overlays only. Peaking lines are in the live-view picture, so a dump of that buffer is a second unknown | Tier 3. Eyes found the preview defect of 2026-11-21, and a webcam would too |
| 13 | Level gauge display | Tilts the body, looks | Webcam (Tier 3) plus a roll servo and tilt sensor (Tier 4) | The emulator already draws the gauge level, tilted and vertical (project, camera log 2026-11-19). A hook that feeds test angles into the roll and pitch interface | Emulator and firmware. Tier 4 only proves the stock sensor path |
| 14 | Interval shooting (240 frames, long intervals, cancel, full card) | Starts it, waits, counts files | Dummy battery for the hours (Tier 1). A lamp so frames are not black (Tier 2) | Runner starts it. The card gives the count and the EXIF times | Tier 1 plus the run start of row 3 |
| 15 | Shutter count and timing | Reads counters, listens | The webcam's microphone hears each shutter. That is an outside clock | The shell reads the counters (`sdk api l06`). The log has time stamps | Software. The microphone is free once Tier 3 exists |
| 16 | Screen drawing of menus | Looks. The emulator covers 3,211 screens per build | Webcam (Tier 3) | The emulator's crawl and screenshot comparison | The emulator, which runs today |
| 17 | Live view froze or the camera did not start | Looks. Three builds froze live view | Webcam (Tier 3). Two frames that do not differ mean a freeze | A shell line that gets no answer also tells a hang, but only with the cable in | Tier 3 for certainty, the shell for free |
| 18 | Start of the next run in a known state | Sets the mode and menus by hand | None | Each script sets what it needs. USB Mode is set to Storage once, so a cable start needs no key (manual, page 73) | Software |

Hardware cannot stand in for firmware in these rows. They are starting a run without keys (3), leaving Storage for shooting (2,
the finger is a stop-gap), files while live (4), flashing over USB (1, the fingers are a stop-gap), pressing menu
keys (the runner does that), and any check of which tables or values the camera used (the Debug Log).
Firmware cannot stand in for hardware for a hang (5), for light (9, 10, 11), and for what the panel shows (12, 17).

**What the rig needs in the meantime.** Until row 3 is solved in firmware, a person arms each run from the menu.
The cheapest firmware fix for the rig is an arm that survives one power cycle, or a flag in the script file that
starts it at the first live view. With either one the ON/OFF finger completes the loop without USB Live.

## 3. The tiers

### Tier 1: power and connection

**What it makes possible.** Flash a build with no hands. Hard-reset a hung camera. Stage scripts, look packs and
update files. Read logs and photos. Run for hours without a battery change. Recover a bad build, because the go-back
file sits on the card and the fingers do the update.

| Part | Purpose | Driven from Linux by | Price | Source |
|---|---|---|---|---|
| The donated NUC with Linux | Runs the builds, the emulator checks and the rig | n/a | 0 | Owner |
| A hub with real per-port power switching. Listed as working and still sold: Plugable USB3-HUB7BC (7 ports), Rosonway RSH-ST07C (7 ports), D-Link DUB-H7 rev D or E, VirtualHere USB3 4-port hub | Plugs and pulls the data cable in software. Port on starts the camera into Storage. Port off switches it off | `uhubctl -l HUB -p PORT -a on` and `-a off` | 30 to 45 USD, estimate | The hub list and the commands are uhubctl's project docs |
| Other choice for the same job: Yepkit YKUSH, 3 ports, switches the VBUS lines, 2 A per port | The same. It is made for this, so the power cut is certain | Yepkit's own command tool (its page links a Linux guide) | 59.99 EUR | Maker page |
| USB HID relay board, DCTTech type, 2 channels (USB id 16c0:05df) | Channel 1 cuts the dummy battery. Channel 2 is spare, or cuts the cable's power wire if the hub does not | `usbrelay` lists the relays. `usbrelay SERIAL_1=1` switches one | 8 to 15 USD, estimate | Board support and commands from usbrelay's project docs. The docs give the contacts as 10 A, 250 V AC |
| Dummy battery for BLS-5 with a USB lead (sold as "PS-BLS5" and "full decoded BLS-1 BLS-5 BLS-50" couplers) | Power for hours, and a power line that a relay can cut | Through the relay | Not read today (the listings refused the fetch). About 15 to 30 USD, estimate | Seller listings name the E-PM2, 5 V input at 2 to 4 A, 8 V output, a 5.5 x 2.1 mm plug |
| A 5 V USB supply of 3 A or more, for the coupler alone | The coupler's input. Not a hub port and not shared with the servos | Always on | 10 to 15 USD, estimate | Inferred from the sellers' 2 to 4 A |
| Pololu Micro Maestro 6-channel USB servo controller | Drives the two finger servos, and later the roll servo | A USB serial port. Three bytes set a servo position. Pololu's `UscCmd` tool does the same from a shell | 27.95 USD | Maker page and Pololu's user guide |
| Two micro servos with metal gears (MG90S class) and a 5 V supply for them | The fingers | Through the Maestro | 10 to 15 USD the pair, estimate | Inferred. Any 9 g servo with about 2 kg·cm will do |

A servo is preferred to a solenoid because OK must be held for seconds, where a solenoid heats, and because a servo's
travel is set in software. A SwitchBot Bot (about 25 to 30 USD, seller listings) is not preferred. It talks
Bluetooth, runs on its own battery, and one forum user reports unreliable presses.

No public Magic Lantern or CHDK rig that presses buttons was found in this search. Magic Lantern's builds page says
only that a failed emulator test must be settled on real hardware. The nearest prior art is a commercial shutter
finger (Image Engineering iQ-Trigger) and labgrid's lab drivers (section 5).

**Printed parts.** Measure the body before any CAD. The manual gives only the outer size, 109.8 x 64.2 x 33.8 mm
(page 117).

- **Cradle.** A base plate about 130 x 60 mm with a 6.5 mm hole for a 1/4-inch tripod screw, and two side cheeks that
  touch the body's ends. It holds the body so that a 5 N push on a button moves it less than 0.2 mm. The plate is
  cut away under the battery door so the door can open and the coupler lead can leave. Fit of the cheeks to the body
  0.3 mm, with felt on the faces. Give the plate a flat rear edge and two M4 holes, because the Tier 3 hood and the
  Tier 4 axle bolt to it.
- **Finger bridge.** An arch from one cheek over the top plate to the rear, about 120 mm long, with two servo
  pockets (a micro servo is about 23 x 12.5 x 29 mm). One servo sits above ON/OFF, one behind OK. Each pocket slides
  3 mm in two directions on slots and is clamped by screws, so the finger is centred by hand once.
- **Fingers.** Two levers about 25 mm long that fit the servo horn. The tip is a 3 mm round pad for ON/OFF and a
  5 mm pad for OK, with a slice of silicone tube on it. The tip must land within 0.5 mm of the button centre. Travel
  at the tip 2 to 3 mm. The servo's end positions are set in software so the tip stops about 0.5 mm past the click
  and never stalls on the body.
- **Lead clip.** A small clip on the plate that holds the coupler lead and the USB cable, so no pull reaches the
  door or the Multi-connector.

**Wiring in words.** The NUC's USB goes to the hub. One hub port carries the camera's own USB cable. Other ports
carry the relay board and the Maestro. The coupler's 5 V supply plugs into the wall. The coupler's barrel lead is
cut by a pair of barrel-to-screw-terminal adapters, and its positive wire runs through relay 1. Use the relay's
normally closed contact. The camera then has power whenever the relay board is idle or unplugged, its clock keeps
running, and a hard reset is "energise for 10 seconds". The servos take 5 V from a second small supply into the
Maestro's servo rail, not from the coupler's supply.

**Commands.**

```sh
uhubctl -l HUB -p PORT -a on                      # cable in: the camera starts into Storage
udisksctl mount -b /dev/disk/by-id/usb-CAMERA-part1
uv run epm2mod install --card /path/to/card --build NAME --allow-untested
uv run epm2mod cam ...                            # shell lines, settings snapshot
udisksctl unmount -b /dev/disk/by-id/usb-CAMERA-part1
uhubctl -l HUB -p PORT -a off                     # cable out: the camera switches off
UscCmd --servo 0,TARGET                           # a finger down or up
usbrelay SERIAL_1=1; sleep 10; usbrelay SERIAL_1=0   # hard reset
```

**A known state.** USB Mode is set to Storage once, by hand, so a cable start shows no selection screen (manual,
page 73; the project's own sheets already ask for it). Every job starts with a hard reset if the last job did not
end clean, then port on, then a `epm2mod cam` snapshot that must answer. A script sets every setting it relies on.
The go-back update file is kept in a folder beside `DCOLYMP` on the card and moved in before each flash.

**A flash today, done by the rig.**

1. Port on. Mount the card. Put the build at `DCOLYMP/E1019999.BIN`, read it back, compare the sha256. Take the
   settings snapshot. Unmount. Port off. The camera is off.
2. OK finger down and hold. ON/OFF finger down for half a second and up. Hold OK two seconds more, then up.
3. Wait five minutes. The write takes 1 to 1.5 minutes (project, `docs/user/flashing.md`). Nothing may cut power in
   this time, so the relay is locked out in software.
4. ON/OFF finger press to switch off. Port on. Read the firmware label with `epm2mod cam`. It must be the new one.

**Is the finger pair worth building?** Yes. The ON/OFF finger is needed in any case, because no cable or command
brings the camera into shooting. The OK finger is one more servo of about 6 USD on the same bridge and controller.
Together they are also the way back from a bad build. USB flashing is research with no date. Two limits apply. The
project's rule today is that the owner flashes, so an unattended flash is the owner's decision. And the emulator
gates (`hookcheck.py`, `boot-test`, `update-path-test`) must pass before the rig may press the buttons, because a
build that cannot start has no known way back.

### Tier 2: a fixed scene

**What it makes possible.** The same picture every run. RAW levels that can be compared between builds to a few
hundredths of a stop. Autofocus and snap focus against known distances. An interval run with something in the frame.
A coarse end-to-end check that a film simulation reaches a real photo.

**What accuracy color work needs.** The fits compare patches at about 1 ΔE. The medians are 1.04 on natural colors
and 1.72 on the ColorChecker, and the floor is about 0.7. For scale, a tenth of a stop of exposure moves the picture
about 1.2, and a 2 % white balance drift about 0.7 (project, `film-emulation.md` §4). Two developments of the
synthetic RAW are pixel-equal. No lamp and chart can match that, so the rig does not try. On the rig the color
checker answers a coarser question. Does a photo of the chart under the same lamp, with manual exposure and a fixed
white balance, come out the same as it did on the last pinned build, and does each film simulation move the patches
the way its fit predicts? That needs a repeatable lamp, not an exact one. **A cheap lamp of high color rendering
is good enough**, with three conditions. It is the only light in the box. It has warmed up for a fixed time. Its
frame-to-frame spread, measured by the camera itself in a burst, is under 1 %. A sensible alarm is a patch mean that
moves by more than 2 ΔE between builds. Absolute accuracy stays with the synthetic RAW.

| Part | Purpose | Driven from Linux by | Price | Source |
|---|---|---|---|---|
| Waveform Lighting D50 5000K A19 LED bulb (the maker sells the same bulb as NorthLux 95 CRI A19) | The one light. CRI 95, sold for ISO 3664 color matching | Its mains plug is switched | 28 USD | Maker page. Its flicker is unknown until measured |
| A lamp holder with a cord, and a diffuser sheet | Holds the bulb above and in front of the targets at about 45 degrees | n/a | 10 to 15 USD, estimate | Inferred |
| A Wi-Fi plug with a local HTTP interface (Shelly Plug class) | Switches the lamp. A certified plug keeps mains off the hobby relay board | `curl 'http://PLUG/relay/0?turn=on'` on the first-generation interface. The second generation uses `/rpc/Switch.Set` | 15 to 25 USD, estimate | Shelly's API docs for the commands |
| Other choice for the light: a 12 V LED strip of CRI 95 or more at 5000 K on a regulated 12 V supply, switched by relay 2 | Direct current with no driver gives light with no mains ripple | `usbrelay SERIAL_2=1` | Not checked | Inferred. Take this route if the bulb's spread is over 1 % |
| The owner's Spyder color checker | The color and gray patches | n/a | 0 | Owner |
| A 2020 aluminium extrusion, 1 m, or a straight board | The rail. A printer bed is too short for the distances | n/a | 10 to 20 USD, estimate | Inferred |
| Black foam board and tape | A box around the rail that keeps room light out | n/a | 10 to 20 USD, estimate | Inferred |

**Geometry.** With the owner's 17 mm lens the picture is about 54 degrees wide (inferred from the 17.3 mm sensor
width). At 500 mm that is a field of about 510 x 380 mm. The chart stands at 500 mm, square to the lens, and fills
the middle third. The lamp sits outside the field, above, aimed at 45 degrees, so the chart shows no glare.

**Printed parts.**

- **Rail foot for the cradle.** Bolts the Tier 1 cradle to the rail with the lens axis along it. Repeatable to
  1 mm and 0.5 degrees after removal. That is enough, because checks compare patch means and not pixels.
- **Chart frame.** Holds the color checker upright and square, with a lip of 2 mm so no patch is covered. Position
  on the rail to 2 mm.
- **Focus staircase.** Three or four small plates, about 60 x 60 mm, each with a printed high-contrast pattern (a
  slanted edge and fine text), standing at 300, 500 and 1000 mm from the sensor mark and stepped sideways so the
  camera sees all at once. Distance to 5 mm. The sharpest plate in a photo names the focus distance. A longer
  distance uses the room wall.
- **Gray card holder.** A flat neutral card beside the chart for the exposure and ISO checks.

**Wiring in words.** The lamp holder plugs into the Wi-Fi plug, the plug into the wall. Nothing else.

**Checks it unlocks.** ISO LOW against ISO 200 at one manual exposure, with the lamp's spread known (the camera
log of 2026-12-07 could not separate gain from light change by hand). Lowest shutter speed for ISO Auto at two lamp
levels, if the strip route with a second relay is taken. Autofocus lands on the nearest plate. Snap focus lands on
the plate at its set distance. Interval runs of 240 frames with a non-black frame.

### Tier 3: seeing the screen

**HDMI.** The body has an HDMI micro connector, type D, with 1080i, 720p and 480p/576p output (manual, pages 8 and
80). It is ruled out for the rig by three sentences of the manual. The camera monitor turns off when the cable is
connected. No pictures or movies can be taken with it connected. HDMI gives no output while the camera is connected
by USB. The manual describes HDMI for playback on a TV. Whether menus or live view appear on it is unknown, and
does not matter, because a cable that stays in stops all shooting. There is one more trap. A user's notes on the
cheap MS2109 capture sticks say they take no interlaced input, and the camera's default is 1080i (manual, page 113).

**The route is a webcam over the rear screen.**

| Part | Purpose | Driven from Linux by | Price | Source |
|---|---|---|---|---|
| A USB webcam that follows the UVC standard, with focus and exposure that can be fixed (Logitech C920 class), or one the owner already has | Photographs the rear screen | `v4l2-ctl` fixes focus, exposure and white balance. `ffmpeg -f v4l2 -i /dev/video0 -frames:v 1 shot.png` takes a frame | 0 to 70 USD, estimate | Inferred. The controls differ per model, so check with `v4l2-ctl -L` |
| Its built-in microphone | Hears the shutter, as an outside clock for interval timing and shot count | `arecord` | 0 | Inferred |

**Printed part.**

- **Screen hood.** A matte black tube with a rectangular mouth that sits around the rear screen and a seat for the
  webcam at the far end. Its length is the webcam's closest focus distance plus 10 mm, likely 100 to 150 mm. The
  mouth leaves the arrow pad and OK free for the finger. It bolts to the cradle's rear edge, not to the body, and
  stays within 0.5 mm of its place so a fixed crop works for every frame. It must be light-tight at the mouth with a
  foam strip. If the webcam shows moiré from the screen's pixel grid, set its focus slightly off.

**Checks it unlocks.**

- A frozen live view or a camera that did not start. Two frames one second apart that are equal mean a freeze.
- Focus peaking. Count the pixels of the peaking color near the in-focus plate of the staircase. None in S-AF,
  some in MF, none in the preview after a shot (the defect that eyes found on 2026-11-21).
- The level gauge's bar and marks, and the shooting information beside it.
- Menu rows and texts on the real panel, compared with the emulator's screenshot of the same step.
- A film simulation in live view, coarse only. A webcam does not measure color. It can show that Double-X is
  black and white and Velvia is not.

### Tier 4: motion

**What it makes possible.** The level gauge shown against a known roll angle, and Level Adjust and its Reset
tested on a real sensor.

| Part | Purpose | Driven from Linux by | Price | Source |
|---|---|---|---|---|
| A standard-size servo with metal gears, 20 kg·cm class | Rolls the cradle about the lens axis | A third Maestro channel | 15 to 25 USD, estimate | Inferred. The camera, lens, bridge and hood weigh about 0.6 kg |
| WitMotion WT901C tilt sensor with a USB serial adapter | The true angle. A hobby servo repeats to about a degree, so the sensor, not the servo command, is the reference | Reads lines from a serial port | From 15 USD, plus the adapter | Seller listings, which state 0.05 degrees static accuracy on two axes |

**Printed parts.**

- **Roll frame.** Two uprights about 150 mm tall on the rail, with a bearing each (608 size). The cradle hangs
  between them on two stub axles in line with the lens axis, so the picture rotates but does not shift. One axle
  takes the servo horn. Axle to lens axis within 2 mm. Free travel plus and minus 30 degrees with all leads attached,
  and 90 degrees if the leads get a loop, because the gauge has a vertical layout too.
- **Sensor seat.** A flat pad on the cradle, square to the base plate within 0.2 degrees, for the tilt sensor.

**Other motion.** Snap focus and autofocus need none, because the staircase puts every distance in one frame. A
motor on the lens's focus ring is the one other candidate. The crash of 2026-11-16 came at a focus-ring turn. Do not
build it until someone has checked whether a shell line can move the lens.

**Honest value.** The level gauge is Olympus's own feature, switched on by data edits. The emulator already draws
it level, tilted and vertical. Tier 4 proves the sensor path of stock code. Build it last, or not at all.

## 4. Risks and unknowns

The first five cost nothing and should be done before any order.

| # | Unknown or risk | Cheapest way to settle it |
|---|---|---|
| 1 | Does the camera switch on by itself when battery power returns? (Inferred no, because ON/OFF is a push button.) | Take the battery out with the camera on, put it back, watch. 1 minute |
| 2 | Is there a switch on the battery door, so the camera refuses to run with the door open? | Open the door with the camera on. 1 minute |
| 3 | With USB Mode on Storage, does a cable start reach Storage with no key? | Set it, switch off, plug in. 1 minute |
| 4 | Does a hub the owner already has switch power per port? | `sudo uhubctl` and `lsusb -v` on the NUC, then a port off with a phone on it. The phone must stop charging |
| 5 | Does a run armed over the cable survive the power-off at the cable pull? (Inferred no, from PLAN §15.) | One `epm2mod cam` session and a hand start. If no, section 2 row 3 needs firmware before the rig can test alone |
| 6 | Does the battery door close over the coupler's lead? No source says. The manual lists no mains adapter, so the body may have no cable gap | Buy one coupler and look. If the door stays open and probe 2 found a door switch, hold the switch down with a printed wedge. The cradle is cut away under the door in any case |
| 7 | Does the camera accept the coupler as a battery, and what does the battery symbol show at 8 V? ("Full decoded" is a seller's phrase.) | The same coupler. Run an interval set of 240 frames on it before any flash |
| 8 | Can the coupler hold up a flash? A power dip during the write is the worst case the project knows | Log the coupler's output with a multimeter during bursts and movie recording first. Give it its own 3 A supply. Do the first rig flashes with the stock file, where a retry is harmless |
| 9 | Does the camera read a powered-down hub port as a pulled cable? (Inferred yes when VBUS is cut. uhubctl's docs warn that some hubs cut data only.) | Port off, watch the camera switch off. If it stays on, cut the cable's power wire with relay 2 or use the YKUSH |
| 10 | Does a servo finger press the small buttons every time? | Print the bridge, press ON/OFF 200 times in a loop, and count starts by the hub seeing the camera with the port on. Then 20 held-OK starts with no update file on the card, which must all end in live view as `flashing.md` describes |
| 11 | What does the updater do when ON/OFF is pressed during the write? | Do not find out. Wait five minutes, which is three times the longest write seen |
| 12 | Heat with the camera on for hours in a closed box. The manual gives 0 to 40 °C and names a shut-down on internal temperature (pages 101, 117) | Lamp off between sets. A 30-minute live-view soak with a thermometer in the box. Add a vent or a small fan if the box passes 35 °C |
| 13 | Card wear and a damaged file system after a hard reset | Wear is small at a few flashes and some hundred photos a night (inferred). Run `fsck.vfat -n` on the card after every hard reset, and keep a second card formatted in the camera |
| 14 | Shutter wear. Each interval run is 240 actuations | The loop reads the shutter counter before and after each job and has a nightly budget. Use the oldest body |
| 15 | The clock is lost when power is cut for long, and the Time Lapse row is gray without a clock (project, TODO) | The normally closed relay contact keeps power on. The known-state step reads the clock and fails the job when it is unset |
| 16 | The lamp flickers at mains frequency | A burst of 15 RAW frames at 1/60 s. A spread of the frame means over 1 % sends the design to the 12 V strip |
| 17 | The webcam cannot hold focus and exposure fixed | `v4l2-ctl -L` on the model before printing the hood for it |
| 18 | The broken stabilizer of the owner's bodies | No effect on the rig. Every build the rig flashes is the Disable IBIS variant |
| 19 | A self-hosted build runner on a public repository runs other people's code | Let the camera job start only on pushes to main and manual starts, never on pull requests from forks |

## 5. Software the NUC needs that does not exist

| Piece | What it does | Size |
|---|---|---|
| udev rules | Fixed names for the camera's disk, the relay board, the Maestro and the webcam. Access without root for the hub and the relay (both projects ship an example rule) | About 15 lines |
| `rig` wrapper | One command for each action: cable on and off, hard reset, lamp on and off, finger press, finger hold, screen shot, roll to an angle | About 200 lines of Python over `uhubctl`, `usbrelay`, the Maestro's serial port, `curl` and `ffmpeg` |
| Lock | One job has the camera at a time | `flock /run/lock/epm2-rig.lock COMMAND`. No new code |
| Known-state step | Hard reset when needed, cable on, snapshot, clock check, card check, shutter budget | About 150 lines |
| Flash step | Section 3's four steps, with the emulator gates before and the label check after, and the camera log entry written before and after | About 150 lines |
| The loop | For a build, in order: make it, run the emulator gates, stage, flash, run each test script, read the log and the photos, write one report, go back to the pinned build if anything failed | About 400 to 600 lines. It calls the existing `epm2mod`, `script.py` and the film scoring scripts |
| Screen checks | Crop, compare with an emulator screenshot, count peaking pixels, detect a freeze | About 200 lines with OpenCV |
| Scene checks | Find the chart and the staircase in a photo, give patch means and the sharpest plate, compare with the last pinned build | About 250 lines. The chart finder of `read_mock.py` is the model |
| Trigger | Starts the loop when main changes, and reports back | A self-hosted Actions runner with its own label, or a 30-line poll of `git fetch` |

labgrid, an open test framework for embedded boards, already has drivers for uhubctl hubs, DCTTech relays, Shelly
plugs and USB video. It is worth a look before the wrapper is written. For three commands it is likely more than
the rig needs.

## 6. Recommended order

| Step | What | Cost | Effort | Gives |
|---|---|---|---|---|
| 0 | The five free probes of section 4 | 0 | 30 minutes | Decides the hub, the door plan, and whether step 3 blocks |
| 1 | Coupler, its supply, relay board, hub. No printing | 60 to 90 USD | One evening | Hard reset, hours of power, cable in and out by command |
| 2 | Cradle, finger bridge, Maestro, two servos | 45 to 55 USD | A weekend of printing and tuning | Power-on, flash and go-back with no hands |
| 3 | Firmware: a run that starts with no keys. Then the `rig` wrapper, the lock, the known-state step, the loop | 0 | The largest step. Days | The first unattended test: film simulations by RAW Data Edit, settings, Mysets |
| 4 | Rail, chart frame, staircase, box, bulb, plug | 80 to 120 USD | A weekend | Exposure, ISO, focus distance and interval checks |
| 5 | Webcam and hood | 0 to 70 USD | Two evenings | Freeze detection, peaking, gauge display, shutter sound |
| 6 | Roll frame, servo, tilt sensor | 40 to 60 USD | A weekend | The level gauge against true angles. Optional |

The whole rig is about 230 to 400 USD at these estimates.

**What not to build.**

- **HDMI capture.** The manual rules it out for a camera that must shoot and stay on USB.
- **A finger for every button.** The runner presses keys from inside. Two fingers reach what it cannot.
- **An SD card multiplexer** (SDWire at 89 EUR, USB-SD-Mux FAST at 98.70 EUR, maker and seller pages). Storage mode
  already hands the card to the NUC, and the card slot shares the door with the coupler lead. Think again only if a
  build breaks USB often.
- **A measured light, a spectrometer or a light booth.** The synthetic RAW does the color work.
- **A sliding focus target.** The staircase gives every distance in one frame.
- **A cable to the Multi-connector's remote release pins** (the RM-UC1 remote uses that connector, manual page
  120). The pinout is not confirmed, the connector is the USB port, and the runner already presses the shutter.
- **SwitchBot fingers, solenoids, a second camera for the front lamp.** A servo and a timed wait do the same.
- **Tier 4 before the first four steps pay off.**

## Sources

Project files read: `AGENTS.md`, `README.md`, `TODO.md`, `docs/dev/feasibility.md`, `docs/dev/film-emulation.md`,
`docs/dev/camera-shell.md`, `docs/dev/camera-scripts.md` (branch `feat/runner-2-pin`),
`experiments/2026-12-08-usb-live/PLAN.md` (branch `exp/usb-live-2`), `docs/user/flashing.md`, `docs/camera-log/`,
and the E-PM2 manual, pages 8, 11, 72, 73, 80, 81, 95, 101, 117, 118 and 120.

- [uhubctl, README with the list of hubs, the udev rule and the VBUS warning](https://github.com/mvp/uhubctl)
- [usbrelay, README with the supported boards, commands and udev rule](https://github.com/darrylb123/usbrelay)
- [labgrid, configuration reference](https://labgrid.readthedocs.io/en/latest/configuration.html)
- [Yepkit YKUSH, maker page](https://www.yepkit.com/products/ykush)
- [Pololu Micro Maestro 6-channel USB servo controller, maker page](https://www.pololu.com/product/1350)
- [Pololu Maestro user's guide, Linux software](https://www.pololu.com/docs/0J40/3.b)
- [Dummy battery listing, "full decoded BLS-1 BLS-5 BLS-50" coupler with USB cable](https://www.bestbuy.ca/en-ca/product/full-decoded-bls-1-bls-5-bls-50-dummy-battery-dc-coupler-with-usb-cable-for-olympus-om-d-e-m10-mark-ii-iii-iv/19904423)
- [Dummy battery listing, PS-BLS5 coupler that names the E-PM2](https://www.ebay.com/itm/203483283637)
- [OM System, power supply compatibility for PEN bodies](https://support.jp.omsystem.com/en/support/imsg/digicamera/compati/pen_power.html)
- [Waveform Lighting, D50 5000K A19 LED bulb](https://store.waveformlighting.com/collections/a19-bulbs/products/d50-5000k-a19-led-bulb-for-color-matching-iso3664-2000)
- [Waveform Lighting, NorthLux 95 CRI A19 bulb](https://store.waveformlighting.com/products/northlux-95-cri-e26-a19-led-bulb-for-artwork-painting)
- [Shelly API docs, first generation](https://shelly-api-docs.shelly.cloud/gen1/)
- [Shelly API docs, second generation, Switch](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/)
- [SwitchBot Bot, seller listing](https://ameridroid.com/products/switchbot-bot)
- [SwitchBot over an ESP32, project and user reports](https://community.home-assistant.io/t/switchbot-bot-curtain-meter-contact-motion-mqtt-esp32-bridge-local-control/286468)
- [WitMotion tilt sensors, seller listing](https://robotshop.com/products/witmotion-bluetooth-bwt901cl-200hz-mpu9250-ahrs-9-axis-gyroscope-005-xy-accuracy-magnetometer-kalman-filter)
- [WT901C, seller listing](https://www.desertcart.tw/products/55064986-wt901c-ttl-tilt-angle-sensor)
- [MS2109 capture stick, a user's notes that say it takes no interlaced input (found through a mirror of this gist)](https://gist.github.com/Iksas/a5db5a6551956854f89cf1dac1a01950)
- [MS2109 capture stick on Linux, a user's fix](https://www.mjt.me.uk/posts/fixing-missing-macrosilicon-ms2109/)
- [E-PM2 HDMI output format, a user's answer](https://www.uniquephoto.com/community/qa/what-hdmi-output-resolution-does-the-olympus-e-pm2-provide)
- [SDWire, seller page](https://shop.3mdeb.com/product/sdwire/)
- [USB-SD-Mux FAST, maker page](https://wwwlag2.kriton.pengutronix.de/catalogue/usb-sd-mux-fast_1/)
- [Magic Lantern builds page, on emulator tests against real hardware](https://builds.magiclantern.fm)
- [Image Engineering iQ-Trigger, a commercial shutter-button finger](https://image-engineering.de/en/products/measurement-devices/iq-trigger)
- [Datacolor Spyder Checkr 24](https://www.datacolor.com/spyder/products/spyder-checkr-24/)
- [Olympus RM-UC1 remote cable, seller page](https://www.adorama.com/iomrmuc1.html)
