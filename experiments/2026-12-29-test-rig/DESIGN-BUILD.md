# Building the first rig for EPM2Mod on a Raspberry Pi

**The rig that was built differs from this plan, and it has no relays.** See [RIG.md](RIG.md) and [BUILD.md](BUILD.md).

**Update 2026-12-30:** a relay in the USB cable's 5 V wire works as an unplug and a plug, measured on the camera
([`NOTES.md`](NOTES.md), addendum on the relay). The wiring that was built is in the same section: relay on pin 13 (GPIO27), lamp on pin 11 (GPIO17).

Written 2026-12-08, after `RIG.md` in this folder. This covers only the core of that study's Tier 1. That core is the hands and
the power, so that a computer can update the camera, start a test and recover from a hang. Nothing here is built or
bought. Labels are as before. **Manual** is the E-PM2 manual with its page. **Project** is this repository's notes.
**Maker**, **seller** and **project docs** name the web page behind a part's claim. **Inferred** is my reasoning.
A price marked "estimate" was not read on a page today.

## 1. What the rig must do to the camera

The rig has three ways to act on the camera. A **finger** is a servo that pushes a button. **Cable power** is the
5 V of the USB cable, switched by the Pi. **Battery power** is the dummy battery's supply, switched by a relay.

| # | Action | When a cycle needs it | How long, how hard | Done by |
|---|---|---|---|---|
| A1 | Switch on into Storage | Before every file copy, shell command and log read | The powered cable goes in. The camera starts by itself | Cable power on |
| A2 | Choose Storage on the selection screen | Only when USB Mode is Auto, which is the factory setting (manual, page 113) | One OK press if Storage is the entry already marked. The manual does not say which entry is marked | Nothing, once USB Mode is set to Storage by hand (manual, page 73). Else the OK finger |
| A3 | Switch off from Storage | After every copy. Before an update. Before a start into shooting | The cable comes out. The camera switches off | Cable power off |
| A4 | Start the update | Once per build | Hold OK. While it is held, press ON/OFF for about half a second. Keep OK down until the orange lamp is steady, about 3 seconds, then let go | OK finger and ON/OFF finger together |
| A5 | Wait for the update to end | Once per build | 1 to 1.5 minutes of writing, then the lamp blinks (project, `docs/user/flashing.md`). The Pi cannot see the lamp | A fixed wait of 5 minutes. No part |
| A6 | Switch off after the update | Once per build | One short ON/OFF press | ON/OFF finger |
| A7 | Switch on into shooting | Once per test run. The camera leaves Storage only by a power cycle with the cable out | One short ON/OFF press, cable out | ON/OFF finger |
| A8 | Start the scripted test | Once per test run | Today the row Run EPM2CMD.BIN, reached by MENU, ▶, ▼ and OK, about ten presses, then MENU until live view | With the armed start, nothing. Without it, four more fingers |
| A9 | End a test run and get the card back | Once per test run | The powered cable goes in. A camera in shooting goes to Storage | Cable power on |
| A10 | Clear a hang | When any step gets no answer | Cable out and battery power off for 10 seconds, then battery power on | Battery relay and cable power |

**The minimum set is two fingers and two switched power lines.** The fingers are ON/OFF and OK. The power lines
are the cable's 5 V and the dummy battery's supply.

**Is the owner's guess right?** Yes for the fingers, with one condition and one addition.

- The condition is the armed start. That is the firmware plan in which a run is armed over the cable and fires at
  the next power-on. It is not built. With it, action A8 needs no part, and ON/OFF and OK are the only buttons the
  rig ever touches.
- The addition is power. The rig switches on with the cable far more often than with ON/OFF, and a hang is cleared
  only by the battery. Neither is a button.
- OK is needed for one thing only, the update hold (A4). ON/OFF is needed three times per cycle (A4, A6, A7).

**Without the armed start** the rig would need fingers on MENU, ▶ and ▼ as well, and OK would get a second job.
That is five servos, three of them on an arrow pad whose keys sit a few millimeters apart around OK. The menu also
remembers where the cursor was, so ten blind presses do not always land on the same row. This is not reasonable.
Until the armed start exists, a person arms each run from the menu, and the rig does every other step.

## 2. The cycle the Pi runs

`rig` is the small command set of section 6. `NAME.BIN` is a firmware file made on the build computer, with its
sha256. **Proven** means done on the owner's camera. **By hand** means the camera does this for a person, and no
machine has done it yet. **Unproven** means built and not yet seen working. **Not built** is what it says.

| # | Step | Action | Command | State |
|---|---|---|---|---|
| 1 | Get the camera to a known off state | A1, A3 | `rig cable on`, `rig wait-usb`, `rig cable off`, `rig wait-gone` | By hand. A cable start and a cable pull behave this way on the camera |
| 2 | Open the card | A1 | `rig cable on`, `rig wait-usb`, `rig mount` | Proven on Linux without root (project, 2026-12-08). Cable switching is not built |
| 3 | Stage the files | none | Copy `NAME.BIN` to `DCOLYMP/E1019999.BIN`, the test's `EPM2CMD.BIN` to the card's top folder, delete an old `EPM2LOG.BIN`, read each file back and compare its sha256 | Proven as copies. The staging command for a ready-made file is not built |
| 4 | Take the "before" snapshot | none | `rig umount`, then `uv run epm2mod cam snapshot` | Proven |
| 5 | Close the card, camera off | A3 | `rig cable off`, `rig wait-gone` | By hand |
| 6 | Update | A4, A5, A6 | `rig update-start`, wait 300 s with the battery relay locked, `rig press power` | By hand. The finger version is not built |
| 7 | Restart and confirm | A1 | `rig cable on`, `rig wait-usb`, `uv run epm2mod cam snapshot` | The shell's version read is proven. That it shows the EPM2Mod label is not checked. The Debug Log's build id is the sure route |
| 8 | Arm the self-test | none | `uv run epm2mod cam run arm.txt`, whose line is `app Set_CameraInfo 448 0` | Unproven on the camera. An arm that survives the power-off of step 9 is not built |
| 9 | Camera off | A3 | `rig cable off`, `rig wait-gone` | By hand |
| 10 | Start | A7, A8 | `rig press power` | The press is not built. The start from the menu row is proven (2026-12-08, status 0) |
| 11 | Wait for the end | none | Sleep for the script's own length plus a margin. The compiler knows the length from the script's waits and paces | Not built |
| 12 | Take the card back | A9 | `rig cable on`, `rig wait-usb --timeout 30` | By hand. If no device shows, go to step 15 |
| 13 | Fetch the log | none | `rig mount`, copy `EPM2LOG.BIN` and any photos, `rig umount`, `rig cable off` | Proven as a card read |
| 14 | Verdict | none | `uv run epm2mod script read EPM2LOG.BIN TEST.src --lab lab.json`. Exit status 0 is a pass | Proven |
| 15 | Hard reset when anything stalls | A10 | `rig reset`, then step 1. A second stall ends the job and leaves the camera off | Not built |

**How the Pi knows without eyes.** It has three signals. The first is the camera's USB device (id 07b4:012e,
project). It shows within seconds of cable power when the camera is alive, and it is absent when the camera hangs.
The second is time. Each wait has a limit, and a missed limit leads to the hard reset. The third is the log. A run
that finished has an end record with status 0. A run that never started leaves no new session. A run that was cut
short has records and no end record (project, `docs/dev/camera-scripts.md`). So a missed ON/OFF press is not
mistaken for a pass. It reads as "did not run", and the cycle repeats from step 9.

## 3. Parts for a Raspberry Pi rig

**The Pi's own USB ports replace the hub.** uhubctl lists the Pi 3B+, 4B and 5. On each the four ports switch
together, not one by one (project docs). On the 4B the commands are `uhubctl -l 1-1 -a 0` and `uhubctl -l 2 -a 0`,
and the USB chip's firmware must be at least version 00137ad. The camera is the only USB device on this rig, because
the relays and the servo driver hang on the pin header. So switching all ports together is enough, and no separate
hub is needed. uhubctl counts a hub as supported only when it cuts power, so the listing implies the 5 V really
goes off. Check it once (section 7, step 4). A Pi Zero has one port with no switching and is not suitable.

| Part | Purpose | How the Pi drives it | Price | Source |
|---|---|---|---|---|
| Raspberry Pi 4 Model B, 2 GB | The rig's computer | n/a | 45 to 75 USD, estimate. The maker's page says "from $35" for the range and one seller lists the 2 GB at 60 USD | Maker page, seller listing. In production until at least 2034 (maker) |
| USB-C supply for the Pi, 5.1 V 3 A | Powers the Pi | n/a | 8 to 12 USD, estimate | Maker page gives the rating |
| microSD card, 32 GB | The Pi's disk | n/a | 8 to 12 USD, estimate | Inferred |
| Adafruit 16-channel 12-bit PWM/servo driver, PCA9685, product 815 | Makes the servo pulses | I2C, two wires. Adafruit's ServoKit Python library | 14.95 USD | Maker page |
| TowerPro MG90S micro servo, four pieces (two are spares) | The two fingers | Channels 0 and 1 of the driver | 10 to 20 USD for four, estimate | Seller pages give 1.8 kg·cm at 4.8 V and a body of 22.8 x 12.2 x 28.5 mm. Stall current about 0.7 A (secondary sources, not a maker figure) |
| 5 V 2 A supply with bare leads or a USB-to-terminal adapter | Power for the servos alone | Into the driver's power terminal | 8 to 12 USD, estimate | Inferred from two stalled servos at 0.7 A each |
| Two relay modules that switch from a 3.3 V signal, DFRobot Gravity Digital 10A Relay (DFR0473) | Relay 1 cuts the dummy battery. Relay 2 is spare: the cable's 5 V wire is likely no use, because the camera wakes from the plug alone (owner, 2026-12-12; inferred, untested) | One GPIO pin each, through `gpiozero` | About 4 USD each | Seller pages (3.83 USD at one distributor, 3.3 V and 5 V compatible). Check before ordering that its terminal has a normally closed contact |
| Dummy battery for BLS-5 with a USB lead ("PS-BLS5" and "full decoded BLS-1 BLS-5 BLS-50" couplers) | Power for hours, on a line a relay can cut | Through relay 1 | 15 to 30 USD, estimate. The listings refused the fetch | Seller listings name the E-PM2, 5 V in at 2 to 4 A, 8 V out, a 5.5 x 2.1 mm plug |
| 5 V 3 A USB charger | The coupler's input, for the coupler alone | Always on | 10 to 15 USD, estimate | Inferred from the sellers' 2 to 4 A |
| A pair of 5.5 x 2.1 mm barrel-to-screw-terminal adapters, one plug and one socket | Puts relay 1 in the coupler's lead without cutting it | n/a | 3 to 6 USD, estimate | Inferred |
| The camera's own USB cable | Data, and the 5 V that starts the camera | A Pi USB port | 0 | Owner. The Multi-connector is not a standard plug |
| Jumper wires, M3 screws and nuts, one 1/4-inch-20 screw 10 to 12 mm long, felt | Wiring and assembly | n/a | 10 to 20 USD, estimate | Inferred |

**The servo driver.** Three ways exist. Pulses made by the Pi's own pins cost nothing, but the pins float while the
Pi starts, and a servo that twitches then has a button under it. Software pulses also jitter when the processor is
busy (gpiozero's own warning). The PCA9685 board makes the pulses in its own chip. Its outputs stay off until the
program sets them, it has a screw terminal for separate servo power, and it works the same on every Pi model.
A USB servo controller (Pololu Micro Maestro, 27.95 USD, maker page) does the same over USB and is the right part
if the computer has no pin header. **Take the PCA9685.**

**The servos, and how a finger cannot hurt a button.** The button forces are not known. Small camera buttons are
tactile switches, which usually click at 1.5 to 3.5 N (inferred). Measure both (section 4). Four limits stack.

1. **Lever length caps the force.** A 1.8 kg·cm servo with a 30 mm lever cannot push harder than about 6 N at the
   tip, stalled. That is a firm thumb press.
2. **The finger bends.** The lever is a printed strip 0.8 to 1 mm thick over its last 15 mm, so 1 mm too far adds
   about 1 N, not a hard stop on the button.
3. **A printed stop.** A lug on the mount stops the lever 1.5 mm past the click point.
4. **Software limits.** The rest and press angles are in one file. The program refuses any angle outside them. At
   30 mm, one degree is 0.5 mm, and a press is 4 to 6 degrees past first touch.

The driver's steps are about 0.2 mm at the tip (12 bits at 50 Hz, computed), and a cheap servo repeats to about
0.3 to 0.5 mm (inferred). The bending finger takes up both.

**The NUC against the Pi.**

| | Old NUC | Raspberry Pi 4 |
|---|---|---|
| Builds the firmware and runs the emulator checks | Yes. It is the processor type the project's tools run on today | Not shown. The emulator check took 66 s on a 24-core computer, and nobody has run the tools on a Pi |
| Runs `epm2mod cam`, reads the card and the log | Yes | Likely. The USB library the tool bundles has had Pi builds (PyPI). Its newest release is not confirmed, so try `uv sync --extra usb` first |
| Servos and relays | Needs a USB servo controller and a USB relay board, about 40 USD | Pin header, about 23 USD of boards |
| Switching the cable's power | Needs a hub that uhubctl lists, 30 to 45 USD | Its own ports |
| Room to grow: more servos, a tilt sensor, a camera for the screen | Each one is another USB device | Sixteen servo channels, I2C and a camera port are already there |
| Cost on top of the shared parts | About 70 to 85 USD | About 85 to 120 USD |
| Size and power | A box beside the rig | Bolts onto the rig, a few watts |

**Recommendation.** Use the Pi as the rig's computer, and keep building on a larger computer. The Pi gets a
finished firmware file and its sha256 over SSH, and does everything in section 2. The NUC is then free to be the
build computer, or is not needed at all if the present build computer stays. The Pi costs a little more than
adapters for the NUC. It earns that with the pin header, which is what the owner expects to need as the rig grows.

## 4. Printed parts

Nothing can be modeled before the owner measures his camera. The manual gives only the outer size,
109.8 x 64.2 x 33.8 mm (page 117).

### Measurements to take first

Use calipers. Three faces are the references for every number. **Bottom** is the bottom face. **Rear** is the rear
face of the body shell, not the screen glass. **Right end** is the end face on the right when the screen faces
you. Accuracy 0.2 mm unless the row says otherwise.

| # | Measure | Why |
|---|---|---|
| M1 | Width, height and depth of the body at its base | Checks the manual's numbers on this body |
| M2 | Tripod socket centre, from the right end and from the rear | Place of the clamp screw |
| M3 | Battery door: its four edges from the right end and from the rear, which edge has the hinge, how far the open door hangs below the bottom, and whether the latch stands proud | The plate must stay clear of it |
| M4 | Any gap, notch or rubber flap at the door's edge | Tells whether a lead can leave with the door shut |
| M5 | ON/OFF button: centre from the right end and from the rear, height of its top above the bottom, diameter, how far it sits below or above the top plate (0.1 mm), travel to the click (0.1 mm) | Place and stroke of the first finger |
| M6 | OK button: centre from the right end and from the bottom, how far its top stands off the rear face (0.1 mm), diameter, outer diameter of the arrow ring, travel to the click (0.1 mm) | Place and stroke of the second finger. The pad must miss the arrows |
| M7 | Click force of ON/OFF and of OK. Stand the camera so the button faces up on a kitchen scale, press with a pen until the click, read the grams. To 20 g | Sizes the lever. 100 g is about 1 N |
| M8 | The screen's frame: its lower edge above the bottom, its right edge from the right end | Nothing printed may touch the screen |
| M9 | Lowest 8 mm of the front face: is it flat for 40 mm or more, and where | The front fence sits here |
| M10 | Strap lugs: how far they stand out of the end faces, and their height above the bottom | The end stop must pass under them |
| M11 | Multi-connector: which face, centre from two reference faces, and the room the plug and the open cover take | Cable relief, and nothing printed in the way |
| M12 | Shutter button and mode dial: nearest edge to the ON/OFF centre, and height above the top plate | The lever must not brush them |
| M13 | Photos of the top, rear and bottom, each square-on with a steel ruler in the plane. 0.5 mm is enough | Outlines for the model |

### The parts

Material PETG for everything. It bends without cracking, which the fingers and clamps need. Walls at least 2.4 mm
(four lines of a 0.4 mm nozzle), 30 to 40 % fill. Expect 0.2 mm error from the printer. That is why every position
that matters has a slot.

| Part | What it does | Shape and size | What it must hold |
|---|---|---|---|
| P1 Base plate | Locates the body and carries everything else | About 150 x 80 mm, 6 mm thick. A 6.5 mm hole at M2 for the tripod screw, with a pocket below for the screw head. Cut away over the whole door area of M3, with 3 mm to spare and room for the door to hang open | The bottom face sits on the plate. That fixes three of the body's six movements |
| P1 front fence | Stops the body sliding forward and turning | A wall 8 mm high and 40 mm long at the flat of M9, part of the plate. The OK finger pushes the body toward it, so it carries the press | Two more movements. Line it with 1 mm felt and model it 1.3 mm off the body |
| P1 end stop | Fixes the last movement | A post 8 mm high at the right end, lower than the strap lug (M10), with felt | Seat the body by hand against fence and stop, then tighten the screw. Target is the same place within 0.3 mm after every removal |
| P2 Top tower | Carries the ON/OFF servo | A post from the plate up past the top plate, about 85 mm tall, 20 x 20 mm in section, with a servo pocket (23.2 x 12.6 mm opening, two M2 screw lugs). The servo's shaft is level, and the lever swings down onto the button | Less than 0.2 mm of bend at the pocket under a 6 N push. The pocket slides 3 mm each way in two directions on M3 slots |
| P3 Rear mount | Carries the OK servo | A low block on the plate behind the body, clear of the screen (M8). The servo's shaft is upright, and the lever swings forward onto OK | The same stiffness and the same slots |
| P4 Fingers, two | Push the buttons | A lever that screws to the servo's horn, 30 mm from shaft to tip. The last 15 mm are 0.8 to 1 mm thick and 6 mm wide. The tip is a 3 mm round pad for ON/OFF and a pad 1 mm smaller than OK's diameter for OK, each with a slice of silicone tube | The pad lands within 0.5 mm of the button's centre. At the click the lever is square to the button's travel |
| P4 stop lugs | Limit over-travel | A lug on each mount, 1.5 mm past the lever's click position, set by a screw in a slot | Takes the servo's full stall force |
| P5 Cable clips, two | Take the pull off the plugs | A clip on the plate 30 mm from the Multi-connector (M11) for the USB cable, with a gentle loop between. A second clip at the edge of the door cut-out for the coupler's lead | A 10 N pull on either lead moves nothing at the camera |

The Pi, the driver board and the relays go on a plain board beside the plate, on standoffs. They need no printed
part.

**If the door must stay open.** The plate's cut-out already lets it hang. Raise the plate on four feet taller than
the open door (M3). If the first check of section 8 finds a door switch, add a small printed wedge that holds the
switch down, shaped after looking at it.

## 5. Wiring and power

In words. The Pi's supply plugs into the Pi. The camera's USB cable plugs into a Pi USB port. The driver board gets
3.3 V, ground and the two I2C wires from the pin header, and 5 V for the servos from its own supply at the screw
terminal. Each servo plugs into a three-pin channel of the driver. Each relay gets 5 V and ground from the header
and one signal pin. The coupler's charger plugs into the wall, and the coupler's lead passes through relay 1.

| From | Wire | To |
|---|---|---|
| Pi pin 1 (3.3 V) | red jumper | Driver VCC |
| Pi pin 3 (GPIO 2, SDA) | jumper | Driver SDA |
| Pi pin 5 (GPIO 3, SCL) | jumper | Driver SCL |
| Pi pin 6 (ground) | black jumper | Driver GND |
| Servo supply, plus and minus | two leads | Driver power terminal, V+ and GND |
| Driver channel 0 | servo plug | ON/OFF servo |
| Driver channel 1 | servo plug | OK servo |
| Pi pin 2 (5 V) | red jumper | Relay 1 power |
| Pi pin 9 (ground) | black jumper | Relay 1 ground |
| Pi pin 11 (GPIO 17) | jumper | Relay 1 signal |
| Pi pin 4 (5 V), pin 14 (ground), pin 13 (GPIO 27) | three jumpers | Relay 2, only if the fallback is needed |
| Coupler lead, plus side, from the charger end | through the barrel adapters | Relay 1 common |
| Relay 1 normally closed contact | wire | Coupler lead, plus side, toward the camera |
| Coupler lead, minus side | straight through the adapters | not switched |

Use the normally closed contact. The camera then has battery power whenever the Pi is off, starting or idle, and
its clock keeps running. A hard reset is the only time the relay pulls in. If the coupler's lead has no barrel
joint, put the relay in the 5 V wire of a short USB extension between the charger and the coupler instead.

| Supply | Feeds | Worst case | Rating to buy |
|---|---|---|---|
| Pi supply, 5.1 V | The Pi, both relay coils, the driver's logic, the cable's 5 V to the camera | Under 1.5 A (inferred. The camera does not charge from USB) | 3 A (maker) |
| Servo supply, 5 V | Two servos | 1.4 A with both stalled | 2 A |
| Coupler charger, 5 V | The coupler alone | 2 to 4 A by the sellers | 3 A or more |

Three wall plugs, on one power strip. The coupler has its own supply so that no servo stall or Pi load can dip the
camera's power during an update.

## 6. Software on the Pi

**Packages.**

- Raspberry Pi OS Lite, 64-bit. Switch on I2C with `raspi-config`.
- `sudo apt install uhubctl udisks2 exfatprogs i2c-tools git`. The owner's card is exFAT.
- uv, then a checkout of the project and `uv sync --extra usb` for `epm2mod cam`.
- `adafruit-circuitpython-servokit` and `gpiozero` for the servos and relays.
- Three rule files. The project's camera rule gives the group `plugdev` the device 07b4:012e and its disk. The
  project's polkit rule lets `udisksctl` mount a drive whose vendor is OLYMPUS and model E-PM2. Both exist on the
  computer the camera is on today, in `/etc/udev/rules.d/70-epm2mod-camera.rules` and
  `/etc/polkit-1/rules.d/50-epm2mod-card.rules`, and are not in the repository. Copy them. The third is uhubctl's
  example rule, for the vendor ids 2109 and 1d6b on a Pi 4 (project docs).

**The command set `rig`.** One Python file of about 200 lines and one settings file of about 20 lines (channels,
pins, rest and press angles, limits, hold times).

| Command | What it does |
|---|---|
| `rig cable on`, `rig cable off` | Runs uhubctl on both of the Pi's hubs. With the fallback, switches relay 2 |
| `rig battery on`, `rig battery off` | Switches relay 1. Refuses `off` while an update wait is running |
| `rig reset` | Cable off, battery off, 10 s, battery on |
| `rig press power`, `rig press ok` | Rest, press angle for 0.5 s, rest, then pulses off so the servo is limp |
| `rig update-start` | OK down, 0.5 s, ON/OFF down for 0.5 s and up, 3 s, OK up |
| `rig wait-usb [--timeout S]`, `rig wait-gone` | Polls `lsusb -d 07b4:012e` until the device shows or is gone. Exit status 1 at the timeout |
| `rig mount`, `rig umount` | Finds the camera's disk by its id and calls `udisksctl` |
| `rig angle CHANNEL DEGREES` | For tuning. Stays inside the limits |

**The loop program.** About 300 lines of Python on top of `rig` and the project's commands.

```text
take the lock (flock)
receive NAME.BIN, its sha256, TEST.src, EPM2CMD.BIN, lab.json
steps 1 to 5 of section 2      known state, stage, snapshot, off
write the camera log entry "candidate"
step 6                         update, 300 s, off
step 7                         on, confirm; on a wrong label stop here
steps 8 to 14                  arm, off, start, wait, fetch, verdict
on any timeout                 step 15 once, then give up and say so
write the report and the camera log result
leave the camera off, release the lock
```

Two things are not in the loop yet and are added when the first cycle works. They are going back to the pinned build after a failed test, and
a count of shutter actuations per night.

## 7. Bring-up order

Each step stands alone. Do not go on until it passes.

| # | Step | "Works" means | Failure to watch for |
|---|---|---|---|
| 1 | Cradle and the ON/OFF finger, tuned with `rig angle`, the owner watching | 50 presses in a row toggle the camera 50 times. Remove and refit the body, and 20 more do the same | A press that touches without a click. A double toggle from a press that is too long. The lever brushing the shutter button. The body creeping on the plate |
| 2 | The OK finger | With a menu open, 50 presses each act once, and no arrow key is ever pressed | The pad sliding onto the arrow ring. The body lifting off the front fence |
| 3 | The update hold, with **no** update file on the card | `rig update-start` 20 times, and each time the camera starts straight into live view. That is what the camera does when OK is held and no file is found (project, `flashing.md`). It proves the timing without writing anything. Then one real update with the pinned build, the owner watching the lamp | OK letting go before ON/OFF clicks. The camera staying off |
| 4 | Cable power | `rig cable on` starts the camera into Storage and the disk shows on the Pi. `rig cable off` switches the camera off. Ten rounds. A USB lamp or a meter on a second port shows 0 V when off | The camera staying in Storage after "off", which means the 5 V was not cut. Then wire relay 2. The selection screen showing, which means USB Mode is still Auto |
| 5 | The coupler and relay 1 | The camera runs from the coupler through 100 photos and a 5-minute movie. `rig reset` switches a running camera off, and it starts again with the cable. The clock is still set afterward | A battery warning on the screen. The camera refusing the coupler. The camera off while the Pi restarts, which means the wrong relay contact |
| 6 | The first full cycle, the owner present but hands off | Section 2 from step 1 to step 14 with the pinned build and one short script, armed by hand at step 8 until the armed start exists. Then the same with the cable pulled out of the Pi during step 11, which must end in a clean "did not answer" and a hard reset | A stall with no timeout. A verdict of pass from an old log, which means step 3 did not delete it |

## 8. What could stop this, and the cheapest check

Do the first five before ordering anything. Each takes a few minutes and needs only the camera.

| # | Question | Check | If the answer is bad |
|---|---|---|---|
| 1 | Does the camera run with the battery door open? | Open the door while the camera is on. Then switch on with it open | A door switch exists. Find it, and plan the wedge of section 4 |
| 2 | Can a lead leave with the door shut? | Look for a notch or flap at the door's edge (M4). Close the door on a piece of thin wire | The door stays open. Section 4 already allows for it |
| 3 | Is one OK press enough for Storage? | Set USB Mode to Auto, plug the cable into the camera when it is off, and see which entry is marked. Then set USB Mode to Storage and plug in again | It does not matter while USB Mode stays on Storage. It matters after a settings reset, which the return to Olympus's firmware includes. If Storage is not the marked entry, the owner sets USB Mode again by hand after a reset |
| 4 | Do the buttons need more than a micro servo gives? | The kitchen scale of M7 | Over 400 g, shorten the lever to 20 mm or take a stronger servo |
| 5 | Does the camera come on by itself when battery power returns? Does a sleeping camera answer the cable? | Pull and refit the battery with the camera on. Let the camera fall asleep (Sleep is 1 minute by default, manual page 113), then plug the cable in | If it comes on by itself, the reset ends with a cable round to switch it off. If a sleeping camera ignores the cable, set Sleep to Off for the rig |
| 6 | Does a micro servo press these buttons reliably? | Bring-up steps 1 and 2. Cost so far is one servo, the driver and a print | Stiffer tower, shorter lever, or a standard-size servo |
| 7 | Does the camera read a switched-off port as a pulled cable? | Bring-up step 4, on a Pi the owner can borrow, or right after the Pi arrives | Relay 2 in the cable's 5 V wire. It needs a short USB extension to cut, because the camera's own cable should stay whole |
| 8 | Does the camera accept the coupler, and does the coupler hold through an update? | Bring-up step 5 before any update on coupler power. Do the first updates with the pinned build, where a repeat is harmless | Run updates on a real battery, and keep the coupler for tests |
| 9 | Do the project's tools run on the Pi? | `uv sync --extra usb` and `uv run epm2mod cam snapshot` on the Pi | Use the NUC with a USB servo controller, a USB relay board and a listed hub |

One rule of the project also stands in the way. Today the owner flashes the camera. A rig that updates by itself
needs his decision, and the emulator's three start-up checks must pass on the build computer before the Pi may run
step 6.

## 9. Cost, and what is left out

| Group | Parts | Range |
|---|---|---|
| Computer | Pi 4, its supply, the card | 60 to 100 USD |
| Fingers | Driver board, four servos, servo supply | 33 to 47 USD |
| Power | Two relays, coupler, its charger, barrel adapters | 36 to 60 USD |
| Small parts and filament | Wires, screws, felt, PETG | 15 to 25 USD |
| **Total** | | **about 145 to 230 USD** |

Most of these prices are estimates. Three were read today. They are the driver board, the relay and one Pi listing.

Left out on purpose:

- A separate USB hub. The Pi's ports do the job.
- Fingers for MENU and the arrows. The armed start replaces them.
- A sensor for the orange lamp. A wait of five minutes is three times the longest write seen.
- The scene, the lamp, the screen camera and the tilt stage of `RIG.md`. They come after the first cycle runs.
- Building firmware and running the emulator on the Pi.
- Going back to the pinned build automatically, and a shutter budget. Both are small additions to the loop.

## Sources

Project files: `docs/user/flashing.md`, `docs/dev/camera-shell.md`, `docs/dev/camera-scripts.md` and
`docs/reference/cli.md` (branch `feat/runner-2-pin`), `experiments/2026-12-08-usb-live/PLAN.md` (branch
`exp/usb-live-2`), `RIG.md` in this folder, and the E-PM2 manual, pages 11, 73, 92, 95, 113 and 117.

- [uhubctl, README: the Raspberry Pi sections, the list of supported hubs and the udev rule](https://github.com/mvp/uhubctl)
- [Raspberry Pi 4 Model B, maker page](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/)
- [Raspberry Pi 4 Model B 2 GB, seller listing](https://www.sparkfun.com/raspberry-pi-4-model-b-2-gb.html)
- [Raspberry Pi 15W USB-C power supply, maker page](https://www.raspberrypi.com/products/type-c-power-supply/)
- [Adafruit 16-channel 12-bit PWM/servo driver, PCA9685, product 815](https://www.adafruit.com/product/815)
- [Adafruit guide to the 16-channel servo driver](https://learn.adafruit.com/16-channel-pwm-servo-driver)
- [Pololu Micro Maestro, maker page](https://www.pololu.com/product/1350)
- [TowerPro MG90S, seller page](https://www.getfpv.com/towerpro-mg90s-digital-servo.html)
- [TowerPro MG90S in a servo database](https://www.servodatabase.com/servo/towerpro/mg90s)
- [MG90S notes with torque and stall current, secondary source](https://components101.com/motors/mg90s-metal-gear-servo-motor)
- [DFRobot Gravity Digital 10A Relay Module, DFR0473, maker page](https://www.dfrobot.com/product-1572.html)
- [The same relay at a distributor](https://uk.farnell.com/dfrobot/dfr0473/digital-relay-module/dp/2946071)
- [gpiozero discussion with its warning about servo jitter](https://www.github.com/gpiozero/gpiozero/discussions/1141)
- [A comparison of GPIO libraries, on pigpio and the Pi 5](https://deepbluembedded.com/raspberry-pi-gpio-library-comparison/)
- [libusb-package on PyPI, the wheel list](https://pypi.org/project/libusb-package/)
- [Dummy battery listing, "full decoded BLS-1 BLS-5 BLS-50" coupler with USB cable](https://www.bestbuy.ca/en-ca/product/full-decoded-bls-1-bls-5-bls-50-dummy-battery-dc-coupler-with-usb-cable-for-olympus-om-d-e-m10-mark-ii-iii-iv/19904423)
- [Dummy battery listing, PS-BLS5 coupler that names the E-PM2](https://www.ebay.com/itm/203483283637)
- [usbrelay, for the NUC route](https://github.com/darrylb123/usbrelay)

## Wiring with the parts ordered 2026-12-09 (pin numbers are physical header pins)

- USB: camera → its USB cable → USB A extension (red 5 V wire cut through relay 1 COM/NO; data and ground intact; insulate) → Adafruit 1099 OTG cable → Pi Zero USB (data) port. Pi powered on PWR IN from a 2.5 A+ supply.
- Relays (Adafruit 4409, JST PH 3-pin cable 3894): signal relay 1 → pin 11 (GPIO17), relay 2 → pin 13 (GPIO27); V+ → pin 1 (3.3 V); GND → pin 9. Check the COM/NO labels on Adafruit's pinout before wiring.
- Servos (SG90: brown GND, red 5 V, orange signal) via the breadboard: pin 2 (5 V) → one 5-hole column as the + bus, pin 6 (GND) → another column as the − bus (the mini breadboard has no rails); 4700 µF capacitor across the two buses, stripe (−) to −; ON/OFF signal → pin 12 (GPIO18, PWM0); OK signal → pin 33 (GPIO13, PWM1). Move one servo at a time (supply headroom).
- Pi camera (optional): 300 mm Zero camera cable (22 to 15 pin) into the CSI connector; on the harness it runs up the mast through the ribbon clip (harness/PLAN.md, "Pi and Pi camera").
- LED panel 1621: + via resistor (100 Ω full, 220 Ω about half) to 5 V, − to GND; switch through relay 2 if wanted.
- Still to get: USB A-to-A extension to cut, heat-shrink, 1/4"-20 x 3/8" camera screw, 300 mm Zero camera cable.
