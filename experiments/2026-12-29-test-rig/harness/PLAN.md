# E-PM2 test harness: plan (v4.2)

State 2026-12-14: v4.2, ON/OFF only, pressed through a plunger: the OK lever, its servo and its stop are gone, because firmware updates, USB mode changes and key presses now run over the cable; the ON/OFF lever pushes a 6 mm plunger whose head stops on the cap (see "Why v4.2" and the change log). Before that, 2026-12-14: v4.1, the cage with its joints counted: the side frames print with the camera plate, the hanger with the top frame, and each stop screw lands on the cap at its nose's radius or past it (see the change log). Before that, 2026-12-13: v4, a cage holds both servos. Before that, v3.3: the levers press OK and ON/OFF directly (see "Change log" at the end). Before that, 2026-12-11: v3 with OK measured on the caliper photos (see Measurements), after the requirement loop ([PREPRINT.md](PREPRINT.md): R1 to R16 pass; 2026-12-11 later: the Pi camera ribbon and its clip, the levers fitted to the measured stock horn). Nothing of v3 printed yet.
M3 screws only. Up to v2.6 the whole model was the mirror image of the camera (see Datums); v3 exports the real geometry.
Source: [harness.scad](harness.scad). Gate: [release/check_release.py](release/check_release.py). Renders: [png/](png/).
Requirements: [REQUIREMENTS.md](REQUIREMENTS.md). Rig context: [../RIG.md](../RIG.md), [../BUILD.md](../BUILD.md), [../PARTS.md](../PARTS.md).

## Why v4.2 (2026-12-14)

The camera findings of 2026-12-14 (branch exp/usb-flash-check) change what the rig must press:

- Firmware updates run over USB with no OK + ON/OFF hold. The camera's own update operations (0x9121 check, 0x9123
  write) flashed webcam-5 over the cable on 2026-12-14 (camera runs 2 and 3), ending on the camera's "OK" result
  screen, which waits for the power switch.
- The USB mode switches without a replug: `prm psave 8` and then `file reboot` (10 of 10 runs, 2026-12-14).
- Menus, playback and keys are driven over the cable in the shooting session (`ui key`), so no test step needs a finger
  on OK.

So the only button the rig still presses is ON/OFF: after a USB update's result screen, to power on with the cable out
for card-script runs, and to switch off. The OK servo, its lever, its stop and their screws are gone, and the right
side frame, which held the OK servo, has one large window instead. The owner then asked (2026-12-14) for ON/OFF to be
pressed through a guided plunger: a 6 mm plunger slides in a bore in the cap straight over ON/OFF, the lever pushes its
head, and the head landing on the cap ends the press, so the lever, the frame, their joints and the servo's play do not
set where the press ends.

## What it holds

| Part | What it does |
|---|---|
| Camera plate (3 x 1), with both side frames (v4.1; v4.2 the right frame has one window and no servo) | The whole camera bottom lies flat on it, screwed down through the tripod socket. A low end stop and two low front fences locate it. A well under the battery door, with a cable channel, is the dummy-battery provision; a slot at the right side frame's foot lets its cable out. v4.1: the two side frames are part of it, each standing on the table beside the baseplate; the USB clip sits on the join to the right side frame |
| Cap | Rests on the camera's top on three 1 mm pads (v4.2: the middle one beside the plunger's bore). An end pad on the right end face and two back pads on the rear face are its datums (v4.2: the high back pad, the OK stop's, is gone); two 1.6 mm flexures (one on the camera's left end, one on the grip's front) hold it on them. The low back pad hangs from a column on the end plate, behind the camera's right end. v4.2: its platform over ON/OFF is solid, with a 6.3 mm bore straight over the button: the plunger's bushing, whose rim (the cap's top face) is the press's hard stop. Its left arm runs along the top's front edge, behind which the ON/OFF servo sits. Every opening leaves the other buttons free (R13) |
| Right side frame (v4, part of the camera plate in v4.1) | A 6.4 mm frame beside the camera's right end, joined to the plate's right end, where v4.1 held the OK servo; a tab on the cap's end plate (2 x M3 x 16), on a 45 degree gusset. v4.2: one window (Y 0 to 34, Z 13 to 98) for the USB plug, the open USB flap and the camera's USB cable, between a front post (the cap tab) and a rear post, under a rail that takes the top frame's three screws |
| Left side frame (v4, part of the camera plate in v4.1) | A 6.4 mm frame beside the camera's left end, joined to the plate's left end, its foot 0.5 mm off the baseplate's edge |
| Top frame (v4), with the ON/OFF hanger (v4.1) | Two beams (front, rear) and two rails, 24 mm deep (v4.1, was 12), 35 mm over the camera's top: screwed down into both side frames (6 x M3 x 16) through slots that let it slide 3 mm forward and 4 mm back along Y. v4.2: unchanged; set it in the middle of its slots (the nose then sits on the head's centre). 2026-12-18: set it at the front end of its slots, 3 mm toward the lens, because ON/OFF and the plunger moved 2.8 mm forward. A closed frame, so the two sides cannot lean |
| ON/OFF hanger (v4, part of the top frame in v4.1) | Holds the SG90 like the v3.3 cradle (tab supports above and below the body, a back plate behind its bottom end) and a rear wall that takes the press's bending |
| ON/OFF lever | A solid plate from the horn to the nose, 8.6 mm thick, 23.7 mm from shaft to nose tip, 22.1 mm of it across (6.2 N on the head at the lowest stall torque). The servo's stock single-arm horn sits on its spline with the bag's short screw; the horn's arm slides into the lever's tapered tunnel up to its tip, and one M3 x 8 holds it there. The tunnel walls carry the torque, so nothing depends on friction. v4.2: its rounded nose (1.5 mm) pushes the plunger's head and slides 0.35 mm across it over the stroke; it has no stop screw |
| ON/OFF plunger (v4.2) | 6 mm body, 10.1 mm head, rounded 1 mm tip; it slides in the cap's 6.3 mm bore and rests on ON/OFF by its own weight. The head lands on the cap when the tip has pushed ON/OFF 0.8 mm in (click 0.5, inferred, + 0.3). Printed as a set of five, 0.2 mm apart in length (1 to 5 dimples on the head; 3 is nominal). The button's own spring lifts it back when the lever lifts: it needs no return of its own |
| Pi bin, Pi camera arm, electronics bin | As in v2.5 / v3: the Pi Zero W, the Camera Module 3 Wide on a mast, the breadboard and relay 1 |
| Ribbon clip | Slides on the camera mast's front edge, 7 mm under the arm, and holds the camera ribbon flat against the mast |

The stop pushes the cap down onto its top pads on the camera. The servo stands on the cage, not on the cap. The cap is
screwed to the right side frame and lies on the camera, so the stop is backed by the camera itself.

## Layout on the 3x9 baseplate

Columns are left, middle and right seen from behind the camera (the screen side); rows count from the front (lens
side). With the camera plate on row 4, rows 1 to 3 stay free in front of the lens for the light target.

| Row | Left | Middle | Right |
|---|---|---|---|
| 4 | camera plate | camera plate | camera plate |
| 5 | Pi bin | (free) | (free) |
| 6 | Pi bin | electronics bin | electronics bin |
| 7 | Pi bin, camera mast | electronics bin | electronics bin |

Past the baseplate's right edge: the right side frame (12 mm, top frame 18 mm; v4.2 the OK servo no longer sticks out 21.6 mm); past its left
edge the left side frame (6.7 mm, top frame 12.7 mm); past its front edge the right side frame's foot (5 mm, 8 mm with
its screw heads). With the 3x3 baseplate in front, keep the back 8 mm of row 3's right cell free.

## USB, relay and cables

The camera's USB/AV port is on its right end face. Nothing printed comes within a 30 mm straight plug plus 20 mm of
bend room of it (checked as a keep-out body). The port position is inferred (`usb_y` 7 mm behind the socket, `usb_z`
32 mm above the camera bottom): measure it. A snap-in clip on the camera plate (8.6 mm wide, beside the arrow pad's fingertip zone), behind the camera's right end, holds
the cable after a slack loop, so a tug pulls on the plate, not on the plug or the camera.

Routes (drawn as tubes in the renders; all behind the camera, so none crosses the light path in front of the lens or
a servo lever):

| Cable | From | Route | To |
|---|---|---|---|
| Camera USB cable | camera USB/AV port | out of the right end, loop back to the clip, then along the right edge of rows 5 and 6 | relay 1 corner of the electronics bin, A plug into the extension's socket |
| USB A extension, red 5 V wire cut through relay 1 COM/NO; data and ground intact, insulated | relay 1 | along the right edge to the rear of row 7, across the rear to the left edge, forward to the Pi | Adafruit 1099 OTG cable into the Pi Zero's inner micro-USB (data) port |
| Pi supply, 2.5 A or more | wall | from the left edge, over the USB extension | Pi PWR IN (outer micro-USB) |
| ON/OFF servo lead (brown GND, red 5 V, orange signal), 200 mm | servo, its +X end | back past the upright's right side, down, over the electronics bin | breadboard |
| Servo signal | breadboard | jumper | pin 12 (GPIO18) ON/OFF (v4.2: pin 33, the OK servo's, is free) |
| Servo power, as BUILD.md wires it now | Pi pin 2 (5 V), pin 6 (GND) | jumpers | breadboard + and - rails, 4700 uF across them, stripe to - |
| Servo power, separate 5 V supply (BUILD.md section 5) | 5 V 2 A supply | in at the rear-right edge | breadboard + and - rails; then remove the pin 2 jumper and keep pin 6 for a common ground |
| Relay 1 control, JST PH 3-pin (Adafruit 3894) | relay 1 | short, inside the bin | pin 11 (GPIO17) signal, pin 1 (3.3 V), pin 9 (GND) |
| Pi camera ribbon, 300 mm Pi Zero camera cable (22-pin 0.5 mm to 15-pin 1 mm) | Pi camera connector, on the Pi's end that faces the mast | a flat loop back over the Pi (the spare length), up in front of the mast's gusset, a 45 degree fold inside the ribbon clip, across the mast's front face, a second 45 degree fold down, a U up into the module | Camera Module 3 connector, from below |

The relay (34.3 x 21.6 mm, maker page; no hole data given) sits in a shallow pocket on foam tape. The breadboard lies on a
2 mm step, against its front edge, on its own adhesive; no screws.

## Press-force path

v4.2: the nose pushes the plunger's head; the tip pushes ON/OFF; past the click the head lands on the cap's top face
round the bore, and the cap's top pads lie on the camera's top. The servo's reaction goes through the hanger, the top
frame and both side frames into the camera plate's ends: that drive path only has to bring the head onto its stop. The Gridfinity feet only
locate. Each tip's travel under the press and under the stall torque at the stop: `preprint/stiffness.py`, PREPRINT.md.

## Dummy-battery provision

A well through the camera plate under the battery door (door 42 x 17.4 mm plus 0.5 mm margin, from 6.9 to 49.9 mm
right of the socket) lets the door hang open. The E-PM2 runs with its battery door open; it has no door switch
(owner-verified 2026-12-10). The open door's free end rests on a 2 mm ledge at the far end of the well: it opens
15.2 degrees, an 11.0 mm gap at its free end. The coupler cable leaves through that gap, lies on the ledge and runs out
along an 8 mm channel to the plate's right edge, with 5.3 mm over the baseplate's rim there (v3: the plate is 2 mm
thicker for this). Whether the E-PM2 door has a cable notch is unknown.

## Taking the camera out (R6)

Unplug the USB cable and the coupler. Park the ON/OFF lever up (software: -80 degrees). Take out the tripod screw from below
(tilt the rig up; the plunger can slide out of its bore when the rig lies on its back, so lift it out first). v4: first close the USB flap and take out the two M3 x 16 that hold the cap to the right side frame.
Lift the camera with its cap (and the plunger in it) 17 mm, over the fences, then slide it forward toward the lens. Put it back the same way,
against the end stop and the fences. Three screws are touched: the camera screw and the two cap screws.

## Parts

| Part | STL | Size on the bed (mm) | Print |
|---|---|---|---|
| Camera plate with both side frames | `camera_plate.stl` | 144.5 x 63 x 112 | feet down, solid, no supports |
| Top frame with the ON/OFF hanger | `top_frame.stl` | 156.5 x 63 x 64.4 | as exported (top face on the bed), solid, supports under the hanger's lower tab support |
| Cap v5 with the ON/OFF insert pocket | `cap.stl` | 58.7 x 38.1 x 24.8 | as exported (top face on the bed), solid, supports on |
| ON/OFF inserts (four offsets) | `onoff_inserts.stl` | 57 x 12 x 9.3 | as exported (flanges on the bed), solid, no supports |
| ON/OFF lever | `lever_onoff.stl` | 32.9 x 19.1 x 12.5 | as exported (servo-side face on the bed), solid |
| ON/OFF long plunger set (eight lengths) | `plunger_long.stl` | 52.3 x 24.2 x 17.9 | as exported (heads on the bed), solid |
| ON/OFF plunger set (five lengths) | `plunger_set.stl` | 66.4 x 10.1 x 13.5 | as exported (heads on the bed), solid |
| Bore fit test | `fit_bore.stl` | 50 x 14 x 10 | as exported |
| ON/OFF go/no-go plate (2026-12-19) | `fit_onoff.stl` | 39 x 17.2 x 2.6 | as exported (top face on the bed, lips up), no supports |
| Pi bin | `pi_bin.stl` | 41.5 x 125.5 x 14.6 | feet down (v2.5 print) |
| Camera mast, arm, head, screw bar | `cam_mast.stl`, `cam_arm.stl`, `cam_head.stl`, `cam_bar.stl` | 150 x 30 x 25, 12 x 110 x 4, 30 x 38.2 x 32, 8 x 32 x 7 | as exported |
| Ribbon clip | `rb_clip.stl` | 32 x 22 x 11.4 | as exported (front plate on the bed) |
| Electronics bin | `elec_bin.stl` | 83.5 x 83.5 x 9 | feet down (v2.5 print) |
| Other fit tests | `fit_datum.stl`, `fit_servo.stl` | 64.4 x 32.6 x 6.4, 41.5 x 41.5 x 9 | as exported |

STLs are in `stl/`, already mirrored to the real camera. Rebuild one with
`openscad -D 'part="cap"' -o stl/cap.stl harness.scad`. `part = "assembly"` shows everything with the camera, servos, Pi
and Pi camera as ghosts. Plastic: 125 g and about 13 h for the parts still to print
([PREPRINT.md](PREPRINT.md), check 6). Printer: Snapmaker U1, 270 x 270 x 270 mm.

## Datums

- Handedness: `harness.scad` is written in a frame where +X is the camera's right end (grip, ON/OFF, OK), +Y the screen
  side and Z up. That frame is the mirror image of the real camera; every part is exported through `mirror([1, 0, 0])`.
- Origin: the tripod socket centre. Z up from the table (the baseplate's underside). The camera's bottom is 13 mm up.
- The camera is located by its bottom on the plate, its left end against the end stop, and its front face against two
  fences left and right of the lens. Stop and fences are 4 mm high and 0.4 mm off the body (`seat_gap`).
- Screw: 1/4"-20 x 3/8" from below, head in a 12 mm pocket. 4.5 mm of plastic under the camera leaves 5 mm of thread in
  the socket. Reach it from below through the baseplate's open cell, with the rig tilted up.

## Measurements

Read from the 12 caliper photos (0.05 mm vernier). Most photos are at an angle, so a jaw on an edge can be off by a few
tenths.

| Photo | What the jaws span | Reading | Confidence |
|---|---|---|---|
| ae37085e | Top, front of grip to rear face | 34.3 | medium |
| b6bb6760 | Top, right end to far edge of the ON/OFF bezel | 38.7 | medium (angled) |
| acb2199f | The photo is turned 90 degrees: the jaws span the camera's bottom to the arrow ring's top edge (V3-LOOP-BRIEF.md) | 27.2 | medium to high |
| c4b7cff3 | OK button diameter | 5.4 | medium |
| fe21c6ee | Arrow ring outer diameter | 15.2 | medium to high |
| 6927c76f | Battery door width (front to back) | 17.35 | medium |
| 4d84badf | Bottom, right end to far edge of the tripod socket | 60.0 | low (vernier unreadable, main scale only) |
| 3eaebc12 | Bottom, left end to far edge of the tripod socket | 57.2 | medium |
| 653c6123 | Back, height, top jaw on the accessory-port cover | 65.7 | low (angled) |
| 50eb57e0 | Front: the jaws span the 17 mm lens, not the body | 57.0 | medium to high |
| ecfd46a5 | Bottom, front face to rear face | 28.2 | medium to high |
| 409b1cf1 | Bottom, length | 110.0 | medium |
| owner | Battery door length | 42 | owner-measured |
| owner | Door hinge edge to edge of the tripod socket | 4.2 | owner-measured |
| owner (2026-12-18) | Shutter button's outer ring: diameter; height above the raised top strip | 12; 1.5 | owner-measured |
| owner (2026-12-18) | Fn button's ring: diameter; height above the strip | 7; 0.25 | owner-measured |

Derived, and what the model uses:

| Value | Model | How |
|---|---|---|
| Socket centre to left / right end | 53.6 / 56.4 | 57.2 and 60.0 overlap the 110.0 length by 7.2, the rim both jaws touched; half of it off each |
| Socket centre to front / rear face | 6.8 / 21.4 for the body; the screw hole is a slot from there to 3.8 mm toward the rear | 24 % of the 28.2 bottom depth from the front, from two bottom photos (inferred, +-1). The phone scan puts the socket 10.6 / 17.6 (+-1.5): see "Phone scan" |
| ON/OFF centre from the socket | X +20.8, Y +8.9, top 64.7 | 38.7 minus half the bezel (bezel 6.3); 12.5 from the rear face (brief, +-1.5) |
| ON/OFF centre from the socket (2026-12-18) | X +20.8, Y +6.1, top 64.7 | re-measured on photo 17abe401: 35.8 +-1.4 from the right end (model keeps 35.6), 15.3 +-1.2 from the rear face (see "ON/OFF, re-measured") |
| OK centre from the socket | X +45.4, Z 19.5 above the bottom, top of button at Y +22.9 | 11.0 from the right end, measured (below); 1.5 proud (inferred, +-1) |

Against published sizes (task: 109.5 x 63.7 x 33.8; manual p. 117: 109.8 x 64.2 x 33.8):

- Length 110.0 is 0.2 to 0.5 mm over: jaw placement on a rounded end.
- Height 65.7 is 1.5 to 2 mm over. The top jaw sat on the accessory-port cover. Nothing printed depends on it.
- Depth 34.3 at the top includes the grip; 28.2 at the bottom is the bare body. The published 33.8 lies between.
- Photo 50eb57e0 is labelled height but measures the lens: 57.0 matches the M.Zuiko 17 mm f/2.8's 57 mm diameter.

Buttons and screen (V3-LOOP-BRIEF.md, read off photo 7a7ee9fb at 16.3 px/mm; estimates, the uncertainty after +-):

| Feature | From the right end / from the bottom (back) or from the rear face (top) |
|---|---|
| OK and arrow pad centre | 11.0 +-0.5 / 19.5 +-0.5, measured (below); pad 15.2, OK 5.4, 1.5 proud (inferred, +-1) |
| INFO, MENU, Movie | 16 / 34, 15 / 7, 25 / 60 (+-2) |
| Playback, erase | 99 and 90 / 59 (+-2) |
| Screen, active | 66 x 37 (16:9), centre 4.5 left of the socket, 27 up (+-2) |
| Fn, shutter, ON/OFF | 9, 21, 35.6 from the end; 13, 18.4, 12.5 from the rear face (+-1.5; shutter +-1 from the phone scan, which agrees with ae37085e); Fn 5.7, shutter 8 in a 10.7 ring |
| Hot shoe | 24 wide, right side 54 from the end (+-2) |
| Thumb rest (rubber, above INFO) | 0 to 18.8 / 40.8 to 53, 1.5 proud (inferred, +-1.5), placed from INFO and OK on 7a7ee9fb |

### Phone scan (2026-12-10)

Two phone scans of the camera (lens 17 mm off, battery door shut, USB flap open, a wrist strap on the right lug):
`../scan/camera-scan-2026-12-10.stl` (standing on its bottom) and `../scan/camera-scan-upward-2026-12-10.stl` (lying on
its back). Each is scaled so the body is 109.5 mm long and aligned by its bottom, its back (scan 1) and its ends; scan 2
is registered on scan 1 by ICP (median gap 0.43 mm, 90 % under 1.3 mm). The merged scan,
`../scan/camera-scan-aligned.stl`, is in the viewer as a reference body. Surfaces scatter by about +-1.5 mm, so only
differences over that count. Overlays: `../scan/overlay-back.png`, `-top.png`, `-front.png`.

| Feature | Scan (merged) | Model before | Now |
|---|---|---|---|
| Height, depth with grip, bare depth | 63.2, 32.9, 28.1 | 64.2, 34.3, 28.2 | unchanged (within the scan's scatter) |
| Lens axis | 8.8 mm toward the left end from the socket, 33.0 up (both scans agree to 0.5) | 0, 36.6 (no source) | 8.7, 33.3 |
| Shutter | 18.4 from the rear face | 16 | 18.4 |
| Tripod socket | 0.9 toward the right end, 3.8 toward the rear (+-1.5; scan 2 only) | 0, 0 | screw hole slotted over 0 to 3.8 |
| Strap lugs | right: 8.6 out, Y -3.7 to 7.2, 45 to 57.5 up; left: 5.7 out, Y -3.5 to 14, 39 to 56 up | none | drawn; cap end plate notched for the right lug, end pad moved to Y 9.5 to 13.5, 51 to 56 up |
| OK and arrow pad, hot shoe | pad 12.4 from the right end, 18.4 up (model 11.0 / 19.5, measured +-0.5); shoe centre on the model's | | unchanged: within the scan's scatter |
| INFO, MENU | visible at the model's places | | unchanged |
| ON/OFF, Fn, Movie, playback, erase, screen | not resolved | | unchanged |
| USB flap (open) | soft flap on the right end, attached above the port opening (port opening Y 1 to 15, 20 to 40 up); open, it lies at Y 9 to 22, 30 to 49 up and sticks out up to 20 mm | | camera upright (scan 1): 0.5 mm below the cap's end plate; lying on its back (scan 2): 0.3 mm into its lower edge, within the scan's scatter. It overlaps the USB plug keep-out: the plug pushes it aside |

### OK, measured (2026-12-11)

Two readings of the OK centre, each at the photo's own scale, plus a check:

| Photo | Scale | OK from the right end | Dial centre from the bottom |
|---|---|---|---|
| 7a7ee9fb (black body, head-on) | 16.3 px/mm (published width) | 9.0 +-0.5 to the visible right edge; that edge reads short (below) | 19.5 +-0.5 |
| acb2199f (silver body, turned 90 degrees) | 15.6 px/mm: the 15.2 mm ring is 237 px and the 5.4 mm OK is 84 px | 10.7 +-0.5 (at the caliper's own 14.8 px/mm: 11.3) | 19.6 +-0.4: the jaws read 27.2 to the ring's edge, minus its 7.6 radius |
| fe21c6ee (silver body, check) | 14.6 px/mm: the jaws span the 15.2 mm ring | 11.3 +-0.5 | not in frame |

The right edge of 7a7ee9fb is not the end: the Movie button reads 14.3 mm from OK there and 14.2 mm in acb2199f, but
22.6 mm from that edge against 24.9 mm from the end in acb2199f. The model takes OK at 11.0 from the right end (the mean
of the two silver-body readings) and 19.5 from the bottom. The OK bar keeps its +-3 mm in X and +-3.5 mm in Z.
Overlays: [7a7ee9fb](preprint/compare_r1_overlay.png), [acb2199f](preprint/compare_r1_overlay_acb.png) (its scale holds
along OK's row only: the top of the body is farther from the lens). Photo ae37085e puts Fn, shutter and ON/OFF about
3 mm further forward than the brief; the bridge and the ON/OFF bushing plate cover that ([PREPRINT.md](PREPRINT.md),
"Estimated values").

### ON/OFF, re-measured (2026-12-18)

The printed v4.2 cap (owner's photo 1fc56730) put its bore behind ON/OFF and toward the right end. The owner's near
straight-down photo of the bare top, 17abe401 (2576 x 2317 px), is now the source; the caliper photos are the
cross-check. Edges read on 2x crops with a pixel grid, +-3 px.

| Feature (17abe401) | Centre (px) | Size (px) |
|---|---|---|
| ON/OFF bezel | 1652, 1224 | 124 across (button 93) |
| Shutter ring | 1934, 1185 | 216 |
| Fn ring | 2148, 1252 | 135 |
| Top plate | right end x 2301, left end x 379; front edge y 1110, rear edge y 1337 | 1922 long; 234 deep at the left end, 222 at the right (a 5 % tilt along X) |
| Hot shoe | lips x 1000 to 1241, rails x 927 to 1318 | 241, 391 |

ON/OFF's centre is 649 px from the right end. The scale in the top plane decides the distance:

| Ruler | px/mm | ON/OFF from the right end (mm) |
|---|---|---|
| Top plate = the body's 109.8 mm (published), tilt corrected | 17.2 to 17.5 | 37.1 to 37.7 |
| Hot shoe: lip gap 12.5 (ISO 518) and rails 20.7 (a measured shoe), 5 mm above the top | 18.5 | 35.1 |
| b6bb6760: its 38.7 mm jaws end on the bezel's far edge in the photo (checked; the jaw sits about 3 mm above the top, 0.5 mm of parallax), carried over by the Fn to ON/OFF spacing | 18.6 | 34.9 |
| Shutter ring 10.7 and bezel 6.3 (the brief's estimates, read at b6bb6760's jaw scale, so too small) | 19.7 to 20.2 | 32.1 to 33.0, not used |

From the right end: 35.8 +-1.4 mm (34.9 to 37.7). The model keeps 35.6.

From the rear face: 17abe401 does not show the rear face (the rear shoulder is rounded), so Y comes from features in
the same plane. ON/OFF's centre is 39 px, 2.1 +-0.2 mm, behind the shutter ring's centre (Fn: 3.6 mm).

| Method | ON/OFF from the rear face (mm) |
|---|---|
| Shutter at 18.4 from the rear face (phone scan, +-1) minus 2.1 | 16.3 |
| ae37085e: 195 px from ON/OFF to the rear jaw, at the caliper's 12.9 px/mm | 15.1 |
| ae37085e: the same at its top plane's 14.2 to 15.0 px/mm (bezel and ring against 17abe401) | 13.0 to 13.7 |
| 1fc56730: the printed bore (designed 12.5) is 4.5 +-1.5 mm behind the shutter, ON/OFF 2.1 | 14.9 |

From the rear face: 15.3 +-1.2 mm (was 12.5, the brief's estimate). The model moves ON/OFF and the cap's bore 2.8 mm
forward. The top frame slides 3 mm forward in its slots (their front end) and carries the servo with it, so the v4.2
lever is unchanged, its nose lands 0.2 mm off the head's centre, and it keeps its 22.1 mm reach and 6.2 N. A lever
2.8 mm longer instead would give 5.5 N, under R14's 6 N. Further forward, the lever passes 1.2 mm over the platform's
rear top edge; a 45 degree chamfer there (3 mm) gives it room again.

Left or right: in 1fc56730 the bore is 1.06 shutter-ring diameters from the shutter's centre, in the model 1.26, and
ON/OFF is 1.31 in 17abe401. So the model's X is right within 0.6 mm, and the bore sat about 2 mm (+-1) further toward
the right end than the model puts it: the cap was off its end pad (its tab is screwed to the right side frame), or
the photo's parallax (the bore's top is 9.8 mm above the camera). `fit_onoff` sits on the cap's datums with no screws
and tells these apart.

What the cap needs: the plunger's tip (1 mm radius, 0.15 mm of play in the bore) stays on the 4.5 mm button within
1.1 mm of its centre. The photo's +-1.4 / +-1.2 is more than that, so print `fit_onoff` first: its hole is the cap's
bore, at the new place. Reprint the cap when ON/OFF sits in the middle of the hole (an offset of 0.5 mm
shows as an uneven bezel ring). If it sits off, measure the offset on the grooves and correct `onoff_x` / `onoff_y`.
The release check (6b) holds the cap's bore and the plate's hole within 0.5 mm of `onoff_x` / `onoff_y`.

### ON/OFF, the 2026-12-18 cap on the camera (2026-12-18, later)

The owner's photo aeb8d302 (2576 x 2317 px) shows the reprinted cap (`print-onoff-fix/cap.stl`, confirmed by the owner)
fitted to the camera. The button appears in the upper-left part of the bore, so the bore still misses ON/OFF. Labels:
V verified, I inferred, U unknown.

The cap file is correct (V). In `print-onoff-fix/cap.stl` the bore's centre sits 35.60 mm from the end pad's face and
15.30 mm from the rear tab's face (circle fit on 128 vertices, r 3.15). That matches `onoff_x` / `onoff_y` to within
0.01 mm. After mirroring the frame, the export flips the part over with a rotation, so the part has no transform fault.
The cap STLs in `stl/`, `print-now/` and `print-onoff-fix/` have the same sha256 (a7209b80...).

Bore against button, measured in aeb8d302 (I, +-0.4 mm). The top of the button (0.5 mm above the top plate) and the
lower end of the bore (1 mm above it) are at almost the same height, so the offset between them has no parallax:

| Feature (aeb8d302) | Centre (px) | How |
|---|---|---|
| Bore, top end | 1670, 1182 | its edge in the cap's top face, 114 px across (18.1 px/mm, the cap's top: 6.3 mm) |
| Bore, lower end | 1659, 1190 | the right and top edges of the window seen through the bore (the bore's far walls show right and above) |
| ON/OFF button | 1625, 1140 | circle through its lit right edge and the dark gap below it, r 43 px |
| Shutter ring | 1889, 1107 | 198 px across |

Scale in the top plane: 16.9 px/mm. The shutter ring is 216 px across in 17abe401 at the hot shoe's 18.5 px/mm, which
makes it 11.7 mm; here it is 198 px. As a check, the button is 15.6 mm left of and 2.0 mm behind the shutter here, and
15.2 and 2.1 mm in 17abe401.

The bore's axis is 2.0 mm toward the right end and 2.9 mm toward the screen from the centre of ON/OFF. With a 6.3 mm
bore and a 4.5 to 5 mm button, the plunger's tip lands on the edge of the bezel.

The first print agrees (I). In 1fc56730 the top of the v4.2 bore is 12.0 mm left of and 8.5 mm behind the shutter
(ring 134 px), and none of the button shows through it. The same seating with the bore 2.8 mm further back predicts 13.6
and 7.7 (parallax at the cap's top +-1.5). So the v4.2 bore was about 5.7 mm behind ON/OFF, not 3 mm, and the 2.8 mm
move fixed half of the error. The 1fc56730 row in "ON/OFF, re-measured" assumed the model's seating, so it could not
show this.

Hypotheses:

| | Hypothesis | Result |
|---|---|---|
| a | Wrong cap on the camera | Ruled out: the owner confirms the new cap; the bore is 13.6 mm from the platform's front edge in aeb8d302 (model 12.7 new, 15.5 old) |
| b | Bore off ON/OFF | V: +2.0 mm toward the right end, +2.9 mm toward the screen |
| c | Body datum | I, the cause: see below |
| d | Cap seated off its pads | Not seen: the two prints, seated separately, give the same offset within the photos' +-1.5 mm. A wrong seating would not repeat. U: no photo shows the end pad or the rear tab touching |
| e | Mirror, rotation or printer scale | Ruled out: the STL check above; the bore is 114 px against 18.0 px/mm from the platform's 23 mm width (6.3 mm, under 1 % off) |

The cause (c): the model measures the position of ON/OFF from the wrong faces.

- X: the 35.6 mm figure was measured in the photos from the visible right edge of the top plate. But the cap's end pad
  presses on the end face 8 to 13 mm lower down, where the body is wider. In 17abe401 the top plate is 1922 px long,
  which is 104 mm at the hot shoe's scale, against the body's 109.8 mm. So each end face sticks out about 1.4 to 2.9 mm
  beyond the edge of the top plate. The re-measure's own ruler, "top plate = 109.8 mm", gave 37.1 to 37.7 but was
  outvoted. The print says 37.6.
- Y: the 15.3 mm figure relies on the phone scan's 18.4 mm for the shutter, and on the first print, which assumed the
  model's seating. The rear tab presses on the rear face 0 to 9 mm below the top, and the top photo cannot see that
  face. The print says ON/OFF is 18.2 mm from it.

Fix: `onoff_x = at_end(37.6)`, `onoff_y = at_rear(18.2)` (this moves the bore 2.0 mm toward the left end and 2.9 mm
toward the lens). The top frame already sits at the front end of its slots (`on_dy = -3`), so the lever or the frame's
slots must absorb the extra 2.9 mm before a new cap is exported.

The check that would have caught this: print a pass/fail test plate before the cap, seat it on the camera, and
photograph the button through it. `fit_onoff` was that check, but the cap was printed before it was used. Rule: no new
bore position, unless there is a photo of `fit_onoff` on the camera that shows the button centred in its hole.

Gates to pass before any STL is released (2026-12-18, later):

| Gate | Result |
|---|---|
| 1 Export round trip | Pass. With `fit_onoff.stl` turned back over about X, the window centre is 37.60 mm from the end pad's face and 18.20 mm from the rear tab's face (0.00 mm off `fo_c`). Release check 6b: the opening is 0.00 mm off, and the negative test (window 1 mm off) is blocked |
| 2 Photo overlay, 17abe401 | Partial. A similarity fit of the model's shutter, Fn and both hot-shoe lips (18.08 px/mm, -2.3 degrees) places ON/OFF 36.5 mm from the end and 16.2 mm from the rear. A window at 37.6 / 18.2 would therefore land 2.2 mm off. No datum face is visible in the photo, so it cannot test the datum offset. Under both layouts the button sits inside the plate's 12 mm window with at least 2.5 mm to spare: [overlay](preprint/onoff_overlay_17abe401.png) (red: the model's layout; green: shifted by the print's offset) |
| 3 Reproduce the bad prints | Fails with the model's layout. It predicts the second cap 1.3 mm off and the first 3.9 mm off, but about 3.5 and 6 mm were seen. With the datum offset of 1.1 / 2.0 mm, the first cap is 2.0 / 5.7 mm off, so none of the button shows (as seen). The offset comes from the second cap, so that cap is not an independent check |
| 4 Model datum check | Fails. Residuals after the fit are 0.66 for the shutter, 0.60 for Fn and 0.51 / 0.47 mm for the shoe lips (limit 0.5). Every top feature sits about 1.1 mm further from the end face and 2.0 mm further from the rear face than the model says |
| 5 Blind second measurement | Pass. An agent given only the photos and the datum definition measured 37.7 +-0.3 from the end face and 18.3 +-0.4 from the rear face (this analysis: 37.6 / 18.2). It also found the top plate's rear edge 12.9 to 13.3 mm from the rear face in both cap photos, so both caps were seated the same way |

The cap therefore stays unreleased. `fit_onoff` is now a measuring plate that uses the cap's datums: a 12 mm window around `fo_c`
(37.6 / 18.2), with 1 mm scales engraved on its edges and numbers every 2 mm. What it reads sets the bore of the next cap.

Options for the lever and top frame, for a bore 2.0 mm toward the left end and 2.9 mm toward the lens (inferred, model not run):

| Option | Reprints | Result |
|---|---|---|
| Lengthen the top frame's 6 slots by 3 mm by hand | none | Fixes Y only; the nose stays 2.0 mm off the head's centre in X (limit 0.5). The slots' 1.8 mm counterbore walls may break through |
| Reprint only the lever, with the nose 2.9 mm longer | lever | Reach 25.0 mm: 5.5 N, under R14's 6 N |
| Reprint the lever with its nose 2.0 mm closer to the servo (`on_za` 10 to 8), and lengthen the slots by hand | lever | Fixes X and Y, force unchanged (6.2 N); the tip ends 0.4 mm past the lever's face |
| Reprint the top frame with slots -6 to +4 and the hanger moved 2.0 mm | top frame (the largest print) | Fixes X and Y, lever unchanged |

The third option needs the fewest reprints, but only if a fit check with the frame at -5.9 is clean and the
counterbore walls hold. If not, use the fourth.

### The measuring plate on the camera (2026-12-18, evening)

The owner's photo 0e9c04ba shows `fit_onoff` held by hand over the camera, at an angle. Labels: V verified, I inferred,
U unknown.

- Reading (I): the bezel is 153 px across (6.3 mm, 24 px/mm). The button's centre is (+24, +16) px from the window's
  top outline. The window's walls show 15 px (left) and 22 px (front) for 1.2 mm, so the button, 2.2 mm under the top
  face, is (+28, +40) px of parallax off. ON/OFF sits 0.1 +-0.6 mm toward the left end and 1.0 +-0.9 mm toward the lens
  from the window's centre. That holds only for the plate where the owner held it: it is not good to 0.5 mm.
- Seating (I): the rear tab hangs past the plate's rear edge, roughly level with the camera's rear edge (+-1 mm). The
  end pad cannot be seen. The strap lug shows only 2 mm past the plate's right edge, so the plate is not shown to bear
  on the end face.
- The engraved scales do not show in the photo (V): 0.4 mm grooves in the textured bed face did not print legibly.
- Why it is loose (V, from the model): the plate's only locating features are one-sided stops (end pad, rear tab) and
  three top pads. Nothing pushes it onto them: the cap's two flexures are not on the plate, and its shutter and Fn
  cutouts (14 and 11 mm round the 11.7 and 7.3 mm rings, at two places each) are clearances. The cap uses the same
  stops, held by flexures and then by the side-frame screws, so its place on the camera depends on the end face and
  the rear face, which no photo shows.

Proposal: locate the plate (and then the cap) on the shutter ring and the Fn ring, the two precise round features on
the top, with holes 0.3 mm over each ring, and no top pads near them. ON/OFF is 15.2 +-0.2 mm toward the left end and
2.1 +-0.2 mm behind the shutter's centre in both top photos (17abe401, aeb8d302), so the bore is placed from the
shutter, not from the end face or the rear face. Scales become through-notches in the window's edges. Needed first
(U): the shutter ring's and the Fn ring's outside diameters and their height above the top plate (calipers).

### Tracings of the right end (2026-12-18, evening)

Three owner photos traced in `preprint/trace-2026-12-18/` (`draw.py` redraws them; labels I unless marked). Scale: the
ON/OFF to shutter spacing, 15.2 mm (16.5 px/mm, top view b5ad942a); body height 64.2 mm (end view 4eac13e9).

- The end face has two levels: the end panel with the strap-lug screws (11 to 24 mm from the rear face) is 22.5 mm
  from the shutter's centre (model 21.0); the rear part (USB door) ends 0.9 to 2.8 mm short of it. The end pad
  (7.9 to 11.9 mm) bears on the end panel over its last 0.9 mm only.
- The rear face is 18.2 mm behind the shutter (model 18.4), but only from 11.5 mm below the top: above that a
  shoulder (R 9 mm) and a 1.4 mm step down to the raised top strip. In the rear tab's top 9.2 mm the body is 2.8 to
  5.9 mm in front of the rear-face plane: the tab touches nothing.
- In plan the rear part's corner is R 5 mm and ends 2.8 mm short, so the low back pad (0 to 2 mm from the end) is in
  air too. Nothing locates the cap toward the screen.
- Top-right corner in the rear view: R 7.4 mm; grip corner in plan: R 18 mm; front top corner in the end view: R 4 mm.
- ON/OFF traced: 15.0 mm toward the left end and 2.4 mm behind the shutter, so 37.5 mm from the end panel (the
  print gave 37.6) and 15.8 mm from the rear face.

### The second measuring plate (2026-12-18, night)

`fit_onoff` now locates on the top's own features (I: drawn from photos, not yet on the camera). Position: a 12.3 mm
hole over the shutter's 12 mm ring, which stands 1.5 mm above the strip; the plate is 2 mm thick and lies on the strip.
Rotation: two lips 1 mm deep either side of the strip, a 14.0 mm channel centred 2.2 mm behind the shutter (the strip
is 13.6 mm at its foot in b5ad942a and its edges run within 0.25 degrees of straight in 17abe401). Fn gets a 9.5 mm
clearance hole. The window (12 x 10 mm) centres on ON/OFF's predicted place, 15.7 mm toward the left end and 2.3 mm
behind the shutter (+-0.3: 17abe401 15.7 / 2.2, b5ad942a 15.6 / 2.5, aeb8d302 16.0 / 2.0, each at the 12 mm ring's
scale). The ring's scale replaces the 15.2 mm ON/OFF to shutter spacing of the hot-shoe scale, which read the top
3 % large; the tracings' mm values above are 4 % low for the same reason. Scales are notches through the window's
edges (the engraved ones did not print). Fit: `fit_onoff` against the model's flat top is skipped, because the model
has no raised strip; ref_features 0.005 mm3. Overlays: [17abe401](preprint/fit_onoff_overlay_17abe401.png) (ON/OFF
0.14 mm from the window's centre), [b5ad942a](preprint/fit_onoff_overlay_b5ad942a.png) (0.25 mm); both photos are
inputs to the prediction, so these only check the drawing.

### The top is not flat (2026-12-18, night)

The second plate (photos 29241dba, b612c05c) sat on the shutter ring but rocked: the owner found the top rising toward
the hot shoe. Labels: V verified, I inferred, U unknown.

- Reading (I): in 29241dba the window's edges (the rear one has no notches; the side envelopes are symmetric) put
  ON/OFF 0.5 +-0.4 mm toward the right end and 0.9 +-0.4 mm toward the lens of the window's centre. Against the 12 mm
  ring in the same photo (22.3 px/mm), ON/OFF is 16.2 mm left of and 2.8 mm behind the shutter's centre, while the
  window reads 16.7 / 3.65 from it instead of 15.7 / 2.3: the plate sat turned and shifted on the ring, so the window
  reading is not a reading against the ring. Not within 0.5 mm. The plate's 0.7 mm notches at 1 mm pitch left 0.3 mm
  fins, which did not print cleanly.
- The rise (I): traced column by column on 470b42fb (`3b-rear-470b42fb-old-vs-new.png`): flat within 0.15 mm to 20 mm
  left of the shutter's centre, then 0.4 mm at 22, 0.7 at 23, 1.0 at 24 and a 2.2 mm step at 25 (23.4 px/mm from the
  12 mm collar). The second plate reached 25 mm, so its left end sat on the step and its lips rode up.
- Why the tracings missed it (V): in `draw.py` the top edges of the rear and end views were straight lines typed
  between two hand-picked points; only the corners were read point by point. The top view came from a plan silhouette,
  which has no heights. So every surface a part rests on was flat by construction. Also missed the same way: a
  front-to-back crown of the strip (U: the end view's top silhouette is the shutter collar and the rise behind it, so
  it cannot show the crown; a photo straight along the strip at strip height would), and the hot-shoe base (the step
  at 25 mm).
- Check that would have caught it: every surface a printed part rests on or presses against gets a profile traced
  point by point from the image (an edge found per column, not typed) in two views, drawn against the model's surface
  in the same overlay, before the part is exported.

Third plate: ON/OFF at 15.9 / 2.4 from the shutter (mean of 17abe401, b5ad942a, aeb8d302 and 29241dba, sd 0.3);
plate from 23 mm left of the shutter to 16 right; lips from 19 left; the underside follows the rise with 0.3 mm to
spare (0.3 at 20 mm, 0.7 at 21.6, 1.0 at 23); V notches on the front and right edges only, 1 mm apart.

### The rail and the body beside it (2026-12-18, night)

The owner: the raised strip is an elevated middle rail that runs over the top and wraps down the camera's ends. Traced
as two surfaces (`preprint/trace-2026-12-18/5-rail-rear-470b42fb.png`, `6-rail-end-4eac13e9.png`; I):

- Rail: 13.5 mm wide at the end face (end view, 16.5 px/mm), 13.6 mm at its foot in plan (b5ad942a), centred 2.2 mm
  behind the shutter. Its top is the rear view's top silhouette: flat within 0.15 mm from 17 mm right of the shutter
  to 20 mm left, rising 0.4 mm at 22, 0.7 at 23, 1.0 at 24 and 2.2 mm at 25 toward the hot shoe. From 17 mm right it
  rounds over and runs down the right end as the end panel that carries the strap-lug screws.
- Body beside the rail: at the end face 1.5 mm below the rail's top behind it (the rear step) and 1.1 mm in front (the
  front shoulder). The rear view's second edge, 0.6 mm under the rail's top near the shutter, is the rail's rear foot or
  its rounded edge; it cannot be told apart from the body behind it in that photo (U).
- The third plate against both: the underside lies on the rail only (the relief clears the rise by 0.3 mm; its end at
  -23 clears the 2.2 mm step at -25); its right end at +16 stops before the rail rounds over at +17; the channel is
  0.25 mm wider than the rail a side. Its 1 mm lips would have cleared the front shoulder by only 0.1 mm, so they are
  now 0.6 mm (the plate resent, 2.6 mm overall).

### Go/no-go plate (2026-12-19)

The owner printed the third plate (8ed3d2f6): it looked the same as the second and its notches were not legible, so
the scales are gone. `fit_onoff` keeps the shutter-ring hole, the 0.6 mm rail lips and the relieved underside, and has
a round 7.4 mm hole on ON/OFF's predicted centre (15.9 / 2.4 from the shutter) instead of the window, plus a
through-cut arrow toward the lens. Bezel diameter (I): d1ebf7af 6.84 mm (95 to 100 px against the 12 mm ring's
171 px), 17abe401 6.89, b5ad942a 6.69, 29241dba 7.1; mean 6.9, sd 0.17, so the hole is 6.9 + 0.5 with nothing
added. The bezel stands 0.15 mm or less above the rail (rear view 470b42fb shows no bump there, U at that size), so
the check is by eye: an even ring of gap round the bezel; an offset of 0.25 mm or more puts the hole's edge on it.
Fit (2026-12-19, later): `onoff_x` / `onoff_y` now sit at the same 15.9 / 2.4 from the shutter and `onoff_bezel` is
6.9, so the model and the plate agree; the model's bezel ring was drawn 2 mm wider than the bezel with no source and is
now drawn at its measured diameter. `fit_onoff` against `ref_features` is checked again: clear.
The STLs are exported as binary STL: an ASCII export failed the gate's shape comparison on import.

### Go/no-go plate on the camera (2026-12-20)

The owner's photos of go/no-go plate 1 (56ffb393): "Close". Labels: V verified, I inferred, U unknown.

- Offset (I): in 86d2931c, in the plate's own frame (the 16.08 mm between its two hole centres is 513 px, 31.9 px/mm;
  the 7.4 mm hole is 239 px wide, which agrees), the bezel's centre sits 0.75 +-0.3 mm toward the shutter from the
  hole's centre and 0.05 +-0.2 mm toward the screen. The bezel reads 6.6 mm. Error: hole edges +-8 px, bezel edge
  +-5 px, the 2 mm deep hole's parallax +-0.15 mm.
- Flat (I): in 70059d06 no light shows under either end of the plate (+-0.1 mm); its left end sits behind the rail's
  rise, as designed.
- So ON/OFF is 15.15 mm left of and 2.45 mm behind the shutter's centre. The plate measures this against its own
  holes, independent of any photo scale. The hot-shoe-scaled photos (15.2) were right, and the 12 mm ring's scale read
  the photos 4 % small: the ring seen from above is wider than the caliper's 12 mm (bevel; U).
- The error (0.3) is not under 0.3, so a second go/no-go plate (the same, hole at 15.15 / 2.45, a 1.5 mm mark hole at
  its left end) comes before the cap. `onoff_x` / `onoff_y` follow.

### Cap v5 (2026-12-21)

The cap now locates like `fit_onoff`: the 12.3 mm hole over the shutter's 12 mm ring, 0.6 mm lips beside the rail, an
underside that clears the rail's rise toward the hot shoe (+0.3 mm, 2.5 mm from 24.7 mm left of the shutter on). The
end pad, rear tab, back pads, both flexures and the top pads are gone: nothing bears on the end or back faces. The end
plate keeps the side frame's two screw pilots, its inner face 1 mm further out (1.5 mm off the traced end panel). The
plunger's bore is in a flanged insert (`onoff_inserts`: the bore 0, 0.4, 0.8 or 1.2 mm off its axis) in an 11.0 mm
pocket on ON/OFF's estimate (15.15 / 2.45 from the shutter), locked by an M3 x 8 from the platform's front face; the
insert's top is the cap's top (`cap_z1`, v4.2's height), so the plunger set is unchanged. Turning an insert puts the
bore anywhere on a circle of its offset; the four reach 1.2 mm, against the go/no-go plate's 0.3 mm error. The lever,
its hanger and the top frame keep their printed X (`on_x0`): their STLs regenerate identical to the printed ones; the
nose lands 0.45 mm (Y) and 0.55 mm (X) from the head's centre, up to 1.9 mm with the largest insert, inside the
10.1 mm head (I). Not printed, not camera-tested. Assumed (I): the side frame's tab may stand off the end plate by up
to about 1.5 mm, because the cap now follows the shutter, not the end; the screws are snugged, not pulled tight.
The model's camera body now carries the rail (13.6 mm wide, 2.2 mm behind the shutter; the body beside it 1.1 mm
lower in front and 1.5 mm behind), so the cap's and the plate's lips are checked against it rather than skipped. The
stiffness model takes the centred insert as part of the cap (locked by its screw).

## Servo positions and adjustment

Source frame (see Datums). v4.2: the lever pushes the plunger; the plunger's head landing on the cap ends the travel,
so the software angle only has to go past the stop: 9 degrees past it is the plan, 10 more is still safe. The nose is
22.1 mm across from the shaft, so it pushes the head down with 6.2 N at the lowest stall torque. The plunger is guided by
its bore, so the nose's slide over the head (0.35 mm over the stroke) does not move the tip.

| | Shaft | Lever | Adjustment |
|---|---|---|---|
| ON/OFF | along X, at Y +31, Z +82.3, behind the screen's top; body toward the left end, length up | v4.2: 23.7 mm forward over the cap's platform, nose across onto the plunger's head (Z 90.8) | the top frame's Y slots (-3 / +4 mm; 2026-12-18: at -3, the front end); the plunger set picks the stop |

The servo tabs sit on 1.5 mm pilots, 1.6 mm from the body's ends.

## What the Pi camera must see (R22)

A script confirms each press without USB by what the Pi camera sees: the screen changes (a menu opens, the screen
lights or goes dark). The Camera Module 3 Wide at its planned pose (arm 102 mm up, reach 44, tilt 55) sees the whole
screen, 100 % of the 66 x 37 active area and of the 72 x 41 margin, at every keyframe with the cage in place
(`preprint.py view`, R8). The camera's lamps: the self-timer and AF lamp is on the front, beside the lens (inferred,
not checked against the manual), so the Pi camera behind the screen cannot see it; no lamp on the back or the top is
known. Unknown: whether any lamp lights where the Pi camera looks. The smallest check: film the camera's back and top
during a card write and a power-on.

## Pi and Pi camera

- Pi Zero W: four printed pegs 2.5 mm through its 2.75 mm holes, on 5 mm standoffs. If they are loose, set
  `pi_fix = "m25"` for 2.1 mm pilots and use M2.5 x 6 screws (not in the owner's stock). M3 does not pass the
  Pi's holes.
- Camera Module 3 Wide (same board and holes as the standard one): four 2.0 mm pegs into its 2.2 mm holes; a dab of glue holds it. With M2 x 6 screws set
  `cam_fix = "m2"`.
- Arm: height 37 to 152 mm above the baseplate (mast slots), reach 40 to 89 mm from the mast (arm slot), tilt -5 to
  65 degrees down (arc slot). Set it to height 102, reach 44, tilt 55: the whole screen in frame, 57 to 87 mm away
  (the Wide module focuses from about 50 mm), clear of the ON/OFF servo behind the screen's top. See [PREPRINT.md](PREPRINT.md), check 4.
- Ribbon: a 300 mm Pi Zero camera cable, 22-pin 0.5 mm pitch into the Pi, 15-pin 1 mm pitch into the module; no
  adapter. Before you plug in the Pi end, thread it up through the ribbon clip. Route: out of the Pi toward the mast,
  a flat loop back over the Pi for the spare length, up in front of the mast's gusset into the clip, a 45 degree fold
  inside the clip, across the mast's front face, a second 45 degree fold down, and a U up into the module's connector
  from below. Each end goes in straight, contacts toward its board. The path is 167 mm at the planned setting and at
  most 281 mm anywhere in the arm's slots ([PREPRINT.md](PREPRINT.md), R15); the common 150 mm cable never reaches.
  When you move the arm, slide the clip with it and keep its top 6 mm or more under the arm.
- Servo horns: use each servo's stock single-arm horn (PARTS.md, "Stock horns"); the cross and double-arm horns are
  spares. Press the horn onto the spline at the angle that puts the lever at rest, fix it with the bag's short screw,
  slide the lever on and tighten its M3 x 8 onto the horn arm.

## Hardware

| Item | Qty | Where |
|---|---|---|
| M3 x 16 | 10 | top frame into the side frames (6); right side frame into the cap (2); camera arm through the mast into its screw bar (2) |
| M3 x 10 | 2 | camera mast foot into the Pi bin |
| M3 x 8 | 4 | ON/OFF lever clamp (1); camera head pivot and tilt lock (2); cap v5's insert lock (1) |
| SG90 self-tapping screws | 2 | come with the servo |
| 1/4"-20 x 3/8" camera screw | 1 | camera to plate. **Buy one** (a pack of camera mounting screws). A tripod quick-release screw also works if its head fits the 12 mm pocket |

No nuts, no M2 and no inserts are needed.

## Before the rest, and what to measure

1. `fit_datum`: screw the camera on, push it into the corner. The gaps at stop and fence should be about 0.4 mm.
2. `fit_servo` (v2.5): the foot in the baseplate and the SG90 in its window.
3. v4.2, `fit_bore` and `plunger_set`: drop a plunger, tip first, into each bore (6.1, 6.2, 6.3, 6.4 mm; a dimple
   in the top marks 6.1). Take the smallest bore in which it slides down by its own weight and does not rock, and set
   `bore_fit` in harness.scad to that bore minus 6 before printing the cap. The cap as shipped has 6.3 (`bore_fit` 0.3),
   which works unmeasured: 0.15 mm of play a side moves the tip at most 0.15 mm on the 4.5 mm button.
4. Optional, each shrinks a margin ([PREPRINT.md](PREPRINT.md), last table): Fn and shutter from the rear face; the button travel to the click; the coupler cable's diameter.

## Setting up

1. Put the cap on the camera: rear pads against the back, the end pad against the right end (behind the strap lug), the flexures sprung.
2. Put plunger 3 (three dimples) in the bore, tip down, onto ON/OFF.
3. Press its head down with a finger until it lands on the cap. If ON/OFF does not click, take the next longer one
   (4, then 5). If it clicks well before the head lands, try the next shorter one (2, then 1). Keep the shortest that
   clicks every time: it ends the press 0 to 0.2 mm past the click, the next longer one 0.2 to 0.4 mm.
4. Set the top frame at the front end of its slots (toward the lens), so the nose sits on the head's centre.
5. Command the servo to its stop angle plus 9 degrees; check the click on the camera.

## Gate results (2026-12-13, v3.3; v4.2 results: PREPRINT.md)

See `release/check_release.py`; the run's output is in the final report. Real reference geometry stays blocked, as in
v2.5: the Gridfinity foot is the published standard, not the owner's baseplate file; the SG90 and its horn are envelopes
from published figures; the Pi and camera module are outlines from their hole patterns; the camera is a box with OK
measured and the other buttons at the brief's estimates. The fit prints settle the servo, foot and camera datum.

## Change log

- 2026-12-14, v4.2: ON/OFF only, through a plunger. Reason: the camera findings of 2026-12-14 (see "Why v4.2"):
  firmware updates over USB with no button hold (0x9121, 0x9123; webcam-5 flashed, camera runs 2 and 3), USB mode
  switches by `prm psave 8` and `file reboot` (10 of 10), keys over the cable (`ui key`); the rig only needs ON/OFF.
  Removed: the OK servo, `lever_ok`, its M3 x 8 clamp and M3 x 10 stop screw, the cap's high back pad (the OK stop),
  the OK servo's lead and signal. The right side frame has one window where it had the OK servo's window and pilots
  (13 g less plastic). The owner then asked for a guided press: a 6 mm plunger slides in a 6.3 mm bore through the cap's
  platform, straight over ON/OFF; the ON/OFF lever's nose pushes its 10.1 mm head, and the head landing on the cap ends
  the press 0.3 mm past the click. The lever lost its stop screw; the cap lost the nose window and the lever corridor.
  The plunger prints as a set of five lengths (0.2 mm apart) and `fit_bore` picks the bore fit. The top frame and the
  ON/OFF servo's place are unchanged. Not released; not camera-tested.
- 2026-12-14, v4.1: with each screwed joint given 0.02 mm and PETG its data-sheet modulus, the v4 cage failed check 11
  (OK 0.24 / 0.30 mm, ON/OFF 0.26 / 0.23 mm, press / stall): each stop landed near its shaft, so the shaft's play and
  give reached the nose several times over. Now each stop screw lands on the cap at the nose's radius or past it (OK on
  the low back pad, 30 mm from the shaft; ON/OFF on the corridor floor beside the nose, 22 mm, over a top pad moved
  there), so the lever turns about its stop and the shaft's play reaches the nose smaller. The levers are solid plates
  from the horn to the nose, 6 mm deeper; the ON/OFF lever is 8.6 mm thick in a wider corridor and kept within 29 mm
  of its shaft (parked up, it passes under the top frame). The side frames print as one part with the camera plate and
  the hanger as one part with the top frame, now 24 mm deep and screwed down with 6 screws in Y slots that take the
  ON/OFF slide; the USB clip moved beyond the camera's right end. PETG 1.5 GPa (REQUIREMENTS.md, "Material"). Not
  released; not camera-tested.
- 2026-12-13, v4: the owner found the v3 upright (one 4 mm trunk on one Gridfinity cell) and its brackets flex under a
  press. A cage replaces the upright, both brackets, the cradle, both screw bars and the cap clamp: two 6.4 mm side frames
  screwed into the camera plate's ends, a closed top frame, an ON/OFF hanger. The levers' nose feet are as deep as the
  levers, each horn arm sits in its lever up to the hub, the OK lever has a web under its stop pad, and a cross member in
  the top frame ties the ON/OFF hanger to both beams. `preprint/stiffness.py` (finite elements, release gate check 11)
  with PETG at its data-sheet modulus and 0.02 mm play per screwed joint: fails, because each stop lands close to its
  shaft (PREPRINT.md, "Stiffness"). Not released.
- 2026-12-13, v3.4: the owner printed v3.3; the cap did not stay in place on its pads and flexures. New `cap_clamp`
  screws it to the camera plate's front face and the cap end plate's outer face, in pilots drilled at assembly. No printed
  part changes. Camera out now takes the clamp's two cap screws as well (R6 fails as written: 3 screws).
  The owner found v3.3's `lever_ok` horn tunnel closed at the shaft end (the horn cannot go in): `lever_ok` now has the
  horn's way in cut out (reprint it); `preprint.py voids` checks every part for such pockets. The owner's printed cap came
  out mirrored: its print pose used `mirror([0, 0, 1])` to turn it upside down, a reflection; it is now `rotate([180, 0, 0])`
  (reprint `cap`). `preprint.py handedness` and release gate check 10 fail any print file that is a mirror image.
- 2026-12-13, v3.3: the 4 mm x 18 mm printed plungers (too thin to print reliably, and the bore fit needed a fit test)
  are gone, with the OK bar, the ON/OFF bushing plate and nut bar, and `fit_plunger`. Each lever presses its button
  with a rounded nose (tip radius 1.5 mm on OK, 0.8 mm on ON/OFF). The levers are 22 mm long: 6.2 / 6.1 N at the
  lowest stall torque, the tip sliding 0.29 / 0.18 mm sideways over the stroke. An M3 x 10 stop screw in each lever
  lands on the cap 0.3 mm past the click (the hard stop) and sets it at setup. The OK servo sits behind the camera's
  right end; the ON/OFF servo behind the screen's top, toward the left end, in a new cradle that slides -3 to +4 mm
  along Y. Changed parts: `cap` (OK arm, tunnel and nut pocket out; back pads on a column; left arm moved to the top's
  front edge, end flexure turned to point back; rear tab right of the ON/OFF lever; corridor and wider window for the
  ON/OFF lever), `bracket_ok`, `bracket_onoff`, new `cradle_onoff`, `lever_ok`, `lever_onoff`. The Pi camera's
  planned setting moved to 102 / 44 / 55 so it sees past the ON/OFF servo. Re-checked the camera plate of 2026-12-12:
  the door misses its ledge and rests on the table at 18 degrees; nothing collides and the camera seats; lift 17 mm to
  take the camera out ([PREPRINT.md](PREPRINT.md), R9). The pre-print check gained measured R2 (press, stop, force,
  sideways travel), R3 (sideways margin) and door checks. Left open: both click forces and the click travel.
