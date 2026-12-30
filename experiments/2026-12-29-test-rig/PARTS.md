# Rig parts

**Update 2026-12-30:** a relay in the USB cable's 5 V wire works as an unplug and a plug, measured on the camera
([`NOTES.md`](NOTES.md), addendum on the relay). The rows below that say a relay there does not act as an unplug are wrong.

The parts of the test rig: what is ordered, what is here, and what each part is for. Update this file when a part
arrives, is tested or is replaced. The design is in [RIG.md](RIG.md), the build steps in [BUILD.md](BUILD.md).

State on 2026-12-29: one servo is wired to the Pi and presses ON/OFF (20 of 20). The relay is not wired yet.

## Ordered 2026-12-09

| Part | Source | Qty | Price | Role | State |
|---|---|---|---|---|---|
| SG90 micro servo, 180 degree, 4 pack (Miuzei) | Amazon B0HKVTDXGH | 4 | $9.99 | One presses ON/OFF, one holds OK for a flash; two spares | received 2026-12-10; one presses ON/OFF since 2026-12-29 |
| Breadboard, mini: two blocks of 5 x 20 tie points, no power rails (owner, 2026-12-13) | Amazon | 1 | – | 5 V and GND for the servos and the capacitor, on two of its 5-hole columns | received; stuck onto the printed `elec_bin` (owner photo 2026-12-13); about 47 x 35 mm from that photo against the Pi Zero (inferred), not measured |
| Jumper wires | Amazon | 1 | – | Pi pins to breadboard, servos and relay | ordered |
| 2x20 pin header, to solder | Adafruit 2822 | 1 | $0.95 | Gives the Pi Zero its pins | ordered |
| USB OTG host cable, micro-B male to A female | Adafruit 1099 | 1 | $2.50 | Camera to the Pi Zero with no hub | ordered |
| Jumper wires, female to male, 20 | Adafruit 1954 | 1 | $1.95 | Spare wires | ordered |
| STEMMA non-latching mini relay | Adafruit 4409 | 2 | $13.90 | 1: the dummy battery's lead (hard power cut). 2: free, for example the light target. Not the USB 5 V wire: the camera wakes when a cable is plugged into its socket even with nothing at the other end (owner, 2026-12-12), so cutting 5 V is likely not an unplug (inferred, untested) | ordered |
| JST PH 3-pin to female socket cable, 200 mm | Adafruit 3894 | 2 | $2.50 | Relay control side to the Pi's pins | ordered |
| White LED backlight module, 45 x 86 mm | Adafruit 1621 | 1 | $2.95 | A steady, even light target for exposure tests (about 3 V, 20 mA, needs a series resistor) | ordered |
| 220 ohm resistors, 25 | Adafruit 2780 | 1 | $0.75 | Series resistor for the LED module | ordered |
| 4700 uF 10 V electrolytic capacitor | Adafruit 1589 | 1 | $1.95 | Across 5 V and ground at the servos, against voltage dips when a servo starts | ordered |

Adafruit order total with shipping and tax: $36.64. Amazon: servos $9.99; breadboard and jumper wires not recorded.

## Ordered 2026-12-28

| Part | Source | Qty | Price | Role | State |
|---|---|---|---|---|---|
| innomaker camera module, OV5647 5 MP, M12 lens (f 2.8 mm, 72 degrees across, focus by hand) | Amazon B07G9VLPZH | 1 | $16.00 | Watches the camera's screen, in place of the Camera Module 3 Wide | ordered. The board is 39 x 39 mm, so the printed `cam_head` (Camera Module 3) does not fit. The listing includes a Pi Zero cable but does not give its length; the arm needs 195 mm or more. One review says that the mounting holes are off: measure the board first |

## Still missing

| Part | Why | Note |
|---|---|---|
| USB 2.0 extension cable, A male to A female | Dropped from the plan: a relay on its 5 V wire likely does not act as an unplug (see the relay row) | Not in either order. Any cheap one, or one from a drawer |
| Tape or heat-shrink | Insulates the cut cable | – |
| Pi power supply of 2.5 A or more | The servos' listing gives 1.3 A stall current each at 4.8 V | Check the rating of the supply in use |

## Already here

| Part | Role | State |
|---|---|---|
| Raspberry Pi Zero W with card and supply | Pins for servos and relays; USB host if its port is healthy | Works over Wi-Fi. USB host through the hub adapter failed on 2026-12-09 (link resets, read errors) |
| Micro-USB hub with Ethernet (Terminus 1a40:0101) | Was the camera's link to the Pi | Suspect: connects at full speed only since 2026-12-09. Not to be used for the camera |
| Camera's USB cable | Camera to the extension cable | – |
| 3D printer | Bracket for the two servos over the buttons | Bracket not designed |
| Old NUC | Fallback USB host if the Pi Zero's port is faulty | Not set up |
| Spyder color checker | Color tests | Needs a light of CRI 95 or better, not ordered |

## Wanted, not ordered

| Part | Why |
|---|---|
| Raspberry Pi Camera Module 3 **Wide** | Owner chose the Wide on 2026-12-10: on the harness arm the screen is 66 to 106 mm from the lens: closer than the standard module can focus (about 10 cm), within the Wide's range (from about 5 cm) (harness/PREPRINT.md, check 3). Watching the camera body: the orange lamp during a flash, the card lamp, a frozen or black screen, whether a servo pressed. On the CSI connector, so the Pi Zero's one USB port stays free for the camera (a webcam would need a hub; the hub broke the camera's USB link on 2026-12-09) |
| Pi Zero camera cable, 300 mm: 22-pin 0.5 mm pitch at one end, 15-pin 1 mm pitch at the other (sold as a "Pi Zero camera cable, 30 cm"). No adapter: the 22-pin end goes into the Pi Zero W, the 15-pin end into the Camera Module 3 | On the harness the cable runs 195 mm at the planned arm setting and up to 281 mm at the far ends of the arm's slots (harness/PREPRINT.md, R15). The common 150 mm Zero cable is too short at every setting. The spare length lies in a flat loop over the Pi |

## Not ordered, on purpose

| Part | Why not yet |
|---|---|
| USB dummy battery for the BLS-5 | Hang recovery and no battery drain. Whether its cable can leave the battery door is unknown |
| Lux sensor (Adafruit 4162) | An independent brightness reading for exposure tests. Wanted only when those tests move to the rig |
| Second LED module | Two modules give three brightness levels |

## First tests when the parts arrive

1. The Pi Zero's USB port with the OTG cable and no hub: the camera connects at high speed, and a 43 MB write to the
   card reads back with the same checksum. This decides whether the Pi Zero can be the one box.
2. Relay 1 on the dummy battery's lead: opening it cuts the camera's power, as a battery pull does. Whether the camera starts again by itself when power returns with the cable plugged in is unknown: test it when the dummy battery arrives
   in Storage. Unproven until tried.
3. One servo from a Pi pin with the capacitor in place: the Pi does not reset when it moves.
4. Done 2026-12-29: the servo on ON/OFF, 20 presses, each confirmed by the camera's own button byte.
5. Two servos: OK held, ON/OFF pressed, the update starts.

## Servo specification (from the box, received 2026-12-10)

Miuzei "Digital Servo". The box gives:

| Item | Value |
|---|---|
| Size (length x width x height) | 32 x 12 x 30 mm |
| Weight | 14 g |
| Horn spline | 21 teeth, 4.9 mm |
| Wire | 250 mm, FUT or JR plug |
| Speed, no load | 0.08 s per 60 degrees at 4.8 V; 0.06 s at 6.0 V |
| Peak stall torque | 1.4 kg·cm at 4.8 V; 1.9 kg·cm at 6.0 V |
| Stall current | 500 to 750 mA, ±10 % |
| Pulse range | 500 to 2500 µs for 180 ± 3 degrees; dead band 5 µs |
| Temperature | -25 to 70 °C |

The box says the servo is digital and gives 1.4 kg·cm at 4.8 V, less than the 1.8 kg·cm of a stock SG90. The stall
current of 0.75 A is lower than the listing's 1.3 A.

## Stock horns (from the servo bags, measured 2026-12-11)

Each bag holds a 4-arm cross horn, a single-arm horn, a double-arm horn, one short screw (horn to shaft) and two longer
flanged screws (servo mounting tabs). Vernier readings of the owner's photos, +-0.15 mm unless stated:

| Horn | Reading |
|---|---|
| Single-arm | 19.5 long (tip to hub end); hub 6.95 across; 3.9 high in all (the hub stands 2.6 past the arm); arm 1.30 thick (+-0.1). Off the photo at its own scale (+-0.3): arm 4.5 wide at the hub, 3.7 at the tip; six 1.05 mm holes, 2.07 apart, the first 4.6 from the shaft |
| Cross | 34.45 across the long arms, 17.0 across the short arms |

The harness uses the **single-arm horn on both servos**: it slides into its lever's tunnel. Fix each horn to its shaft
with the bag's short screw, and each servo to its bracket with the two flanged screws. The cross and double-arm horns
are spares.


