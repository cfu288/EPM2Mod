# E-PM2 harness v4.2: pre-print check

2026-12-14, v4.2: the rig presses ON/OFF only (the camera findings of 2026-12-14: PLAN.md, "Why v4.2"), through a 6 mm plunger in a bore in the cap; the plunger's head landing on the cap is the hard stop. The OK servo, `lever_ok` and the OK stop are gone. 2026-12-14, v4.1: the side frames print with the camera plate, the hanger with the top frame; check 11 counts 0.02 mm per screwed joint. 2026-12-13, v3.3: short levers pressed OK and ON/OFF directly ("v3.3" below). Before that: the v3 loop, OK measured on the caliper photos and the phone scan. Printer: Snapmaker U1 (270 x 270 x 270 mm). M3 screws only. Gridfinity 3 x 9
baseplate, rows 4 to 7 on a 3x4 (`print-now/baseplate_3x4.stl`), rows 1 to 3 on a 3x3 (`baseplate_3x3.stl`) for the light target. Pi camera: Camera Module 3 Wide.

Labels: **verified** = measured on the model by `preprint/preprint.py` or the gate; **inferred** = from a published
figure, a photo or a calculation; **estimate** = a button or screen place read off the owner's photos
([V3-LOOP-BRIEF.md](V3-LOOP-BRIEF.md)), with its uncertainty. The camera, its buttons, the SG90, the Pi and the boards are
drawn from measurements and published figures, not from real parts. Nothing of v4.2 is printed or camera-tested.

## Requirements ([REQUIREMENTS.md](REQUIREMENTS.md))

| # | Result | Numbers |
|---|---|---|
| R1 Camera body matches | pass | As in v4.1: every place equals the PLAN.md number (verified); OK measured, the other buttons estimates; overlays [7a7ee9fb](preprint/compare_r1_overlay.png), [acb2199f](preprint/compare_r1_overlay_acb.png) |
| R2 Plunger press, stop | pass | At lever angle 0 the nose (1.5 mm radius) touches the plunger's head (gap 0.013 mm) and the plunger's tip rests on ON/OFF (0.009 mm) (verified on the meshes). The head lands on the cap at 2.05 deg, when the tip has travelled 0.795 mm (target 0.8 = click 0.5, inferred, + 0.3); the tip is in the button at the stop. 10 deg past the press still ends on the stop. The nose slides 0.35 mm across the head over the stroke; the bore guides the plunger, so the tip does not slide. Plunger: 6 mm body in a 6.3 mm bore 8.8 mm long, 10.1 mm head, 1 mm tip radius, 10.1 mm tip to head (nominal; the set spans -0.4 to +0.4 mm) |
| R3 Servo off its place | pass | The lever at its stop moved sideways: at least 3 mm each way in X and Y with the nose still on the head and nothing else touched (verified). 2026-12-18, top frame 3 mm forward: 1.55 mm toward the right end (the lever meets the cap's rear tab), at least 3 mm the other ways (verified). The R3 corner (servo 1.5 mm too far from the head and 3 deg short) still pushes 1.7 mm, past the 0.8 mm stop. Rest gap 5.4 mm. Not gated, the plunger's own margin: its tip may sit 1.6 mm off ON/OFF's modelled centre each way before it meets the top plate or the bezel, against the estimate's +-1.5 mm |
| R4 No thin load path | pass | Cage walls 1.79 mm or more off the SG90 tab pilots (verified); 1.6 mm round them, set by the servo. The plunger's head (3 mm) lands on a 1.9 mm ring round the bore, the cap's platform is solid round it. At twice the received servo's highest stall torque (0.37 N m): 16.8 N on the head (inferred) |
| R5 Lens change | pass | The 65 mm lens cylinder is free of every rig part and cable (verified) |
| R6 Camera out and back | pass (at most three screws) | Close the USB flap, take out the two M3 x 16 that hold the cap to the right side frame, unplug USB and the coupler, park the lever up (-80 deg, software), take out the tripod screw, lift 17 mm, slide 90 mm toward the lens: the camera with its cap and the plunger is clear at every 1 mm step (verified). Lift the plunger out before tilting the rig on its back |
| R7 Tripod screw from below | pass | As in v4.1 (verified) |
| R8 Pi camera view | pass | At all 31 checked keyframes: 100 % of the 66 x 37 screen and of the 72 x 41 margin in frame and unblocked; 57 to 87 mm away; 24.8 px/mm across, 16.6 px/mm up (verified) ([view](preprint/camera_view.png)) |
| R9 Door and cable | fail as written, no consequence found | As in v4.1: the door rests on the table at 18.1 deg, 13.0 mm free-end gap (verified) |
| R10 Baseplate | pass | Feet on their cells (verified). Past the right edge: the right side frame (12 mm) and the top frame's rail (18 mm); the OK servo no longer sticks out 21.6 mm |
| R11 M3 only | pass | 3 x M3 x 8, 2 x M3 x 10, 10 x M3 x 16; every screw seats its head and cuts 3.3 to 10 mm of thread, except the lever clamp, whose head sits on the lever's top face beside the tunnel as in v4.1 (`preprint.py fasteners`, verified) |
| R12 Prints on the U1 | pass | Every part fits the bed. Solid volume x 1.27 g/cm3, no slicer run: camera plate 148 g (v4.1: 161), top frame 240 g (unchanged), cap 16.5 g, ON/OFF lever 5.1 g, plunger set 3.0 g, fit_bore 7.3 g. Supports: cap (under the low back pad), top frame (under the hanger's lower tab support) |
| R13 Free buttons | pass | The 15 mm fingertip cylinder is free for INFO, MENU, Movie, playback, erase, Fn, shutter, OK and the four arrows, with the lever at rest and parked (verified) |
| R14 Force to spare | pass if the click is 3 N or less | 6.2 N on the head at the lowest stall torque (0.137 N m over the nose's 22.1 mm horizontal arm; inferred). The click force is not measured |
| R15 Pi camera ribbon | pass | As in v4.1 (verified) |
| R16 No floating part | pass | 35 bodies reach the baseplate through contacts of 0.2 mm or less, the plunger through ON/OFF (verified) |
| R17 Frame give does not matter | pass | The drive path's give under the stall force, with three joints: 0.113 mm, under half of the 3.62 mm the software commands past the stop. See "Stiffness" |
| R18 Stop holds under the stall torque | pass | Stop path (plunger, its head on the cap, the cap on the camera): 0.003 + 0.020 = 0.023 mm against 0.105 |
| R19 Plunger on the button's centre | pass | R2 and R3; the tip's margin on the button 1.6 mm (verified geometry; ON/OFF's place is an estimate) |
| R20 Keep-outs clear | pass | Fingertip zones (R13), lens (R5), tripod screw (R7), USB plug, Pi camera view (R8), camera out (R6) (verified) |
| R21 Plain parts, own screws | pass | M3 only (R11); cage walls as in R4; the plunger is 6 mm across, not a thin pin |
| R22 Press confirmed | script requirement | The Pi camera sees the whole screen (R8); after a USB update the press is confirmed when the camera comes back on USB |

## Stiffness (R17, R18): pass

`preprint/stiffness.py` (release gate check 11): finite elements (1 mm hex cells, scikit-fem, validated on cantilevers),
the servo with its horn exactly rigid, the camera rigid. PETG 1.5 GPa: the lowest printed value of the Prusament PETG
sheet, version 1.1 (REQUIREMENTS.md, "Material"). Joints: 0.02 mm each (an assumption; settle it with a dial indicator).
Stall: the head lies on the cap and the servo stalls at its highest torque (0.186 N m): 8.4 N down on the head and up on
the nose. Press: the lever's push at the lowest torque, 6.2 N, up on the nose before the stop. Travel, mm (FEA + joints):

| Path | Bodies | Joints | Case | Travel | Limit |
|---|---|---|---|---|---|
| Stop: where the press ends | plunger, cap (on the camera) | the head on the cap | stall: the tip past the stop | 0.003 + 0.020 = **0.023** | 0.105 (85 % margin) |
| Drive: how far the servo must turn on | lever, servo, top frame, side frames, camera plate | SG90 tabs on the hanger, top frame on the side frames, horn clamp | stall | 0.053 + 0.060 = **0.113** | 1.81 (half of the 3.62 mm commanded past the stop) |
| Drive | as above | as above | press | 0.036 + 0.060 = **0.096** | 1.81 |

The plunger is drawn 3.5 mm across in this check so that its cells stay apart from the bore's (a thinner body is softer:
conservative). Not counted: the tripod screw (steel into the camera's metal socket) and the cap's pads on the camera
(contact, no screw). The SG90's gear play is not in it: the stop is the plunger's head on the cap, so the servo's play
changes when the stop lands, not where. v4.1 for comparison: ON/OFF 0.093 / 0.026 mm (press / stall), when the frame
was in the stop path.

## What changed (v3 draft to v3.3)

| Iteration | Found | Changed |
|---|---|---|
| 1 | OK at 20 mm, not 53.5 mm, above the bottom (brief); no free-button check | New camera model with every button; OK bar on the cap, its plunger head behind the arrow-pad fingertip zone; OK servo upside down above its lever, behind the screen's right edge; ON/OFF servo above the camera's rear; one servo block with an upright for both brackets; block_ok and its boom dropped |
| 2 | OK bracket screws inside the OK servo; the cap's arm on the USB clip and the cable | Bracket screws above the OK servo; clip 8.6 mm wide between MENU's zone and the arm; arm floor raised |
| 3 | 0.4 mm between the two upright slots; 1.3 mm lug walls; a 1.4 mm lever wall; the ON/OFF bushing's slot into its bore; the open door hits a fence on the way out | Slots and lug moved; horn tunnel 1 mm shorter; bushing screws beside the bore; lift-out path up 15 mm, then forward |
| 4 | Fn and shutter about 3 mm further forward in photo ae37085e than in the brief; OK 2.4 mm nearer the end in photo 7a7ee9fb | Bridge moved behind Fn and the shutter; OK arm 2 mm further out; per-button R13 report; R8 checked on a 72 x 41 area |
| 5 | The shoe's place differs between photos by 4 mm; the camera body hid the lens in renders | The X flexure bears on the camera's left end instead of the shoe; lens drawn as its own body |
| 6 | 3.3 mm for the coupler cable at the plate edge | Plate 2 mm thicker (camera 2 mm higher), 5.3 mm; a fresh look at every view found nothing more |
| 8 (2026-12-11) | Phone scan: lens axis 8.7 mm toward the left end and 3.3 lower; shutter 2.4 mm forward; tripod socket 3.8 mm further back (+-1.5); strap lugs on both ends, the right one through the cap's end plate and under its end pad | Lens and shutter moved; screw hole and head pocket slotted 3.8 mm toward the rear (camera_plate, fit_datum); lugs drawn; cap end plate notched for the right lug (open at the bottom for a strap), end pad moved behind the lug |
| 7 (2026-12-11) | OK measured: 11.0 from the end, 19.5 from the bottom (was 11.5 / 20); the arrow-down zone then reached the USB clip; a 0.3 mm sliver of the bridge's top pad; the thumb rest missing from the camera, and the high back pad's gusset in it | OK bar, plunger, lever, OK servo and bracket follow OK; clip 1.5 mm further out; bridge pad 4 mm across; thumb rest drawn; gusset starts past the camera's end |
| v3.3 (2026-12-13) | The owner: a 4 mm x 18 mm printed pin is too thin to print reliably, and the bore fit adds a calibration step. Then: 3.3 N per nose is too little, and ON/OFF's place may be 3 mm off | Plungers, OK bar, ON/OFF bushing plate and nut bar, and fit_plunger removed. Each lever presses its button with a rounded nose; levers 22 mm for 6 N at the lowest stall torque, the tip sliding at most 0.29 mm sideways. An M3 x 10 stop screw in each lever lands on the cap. OK servo behind the camera's right end; ON/OFF servo behind the screen's top in a cradle that slides -3 to +4 mm along Y under its bracket. Cap: no OK arm, tunnel or nut pocket; back pads on a column; the left arm moved to the top's front edge (the end flexure now points back); the rear tab moved right of the ON/OFF lever; a corridor and a wider window for the ON/OFF lever. Pi camera pose lowered to 102 / 44 / 55 |

## Estimated values and their margins

| Value | Estimate | What absorbs the error |
|---|---|---|
| OK, arrow pad | measured, +-0.5 | v4.2: free buttons, nothing presses them; nearest rig part as in R13 |
| ON/OFF X, Y | 35.6 mm from the end, 12.5 from the rear, +-1.5 (photo ae37085e: Y about 15.7) | The plunger's tip covers 1.6 mm each way (R3); the cap is the plunger's only guide, so a button further off needs `onoff_x` / `onoff_y` corrected and the cap reprinted. Smallest check: calipers from the right end and the rear face to the button's centre |
| ON/OFF X, Y (2026-12-18) | Re-measured on the top photo 17abe401: 35.8 +-1.4 mm from the end (model keeps 35.6), 15.3 +-1.2 from the rear (model was 12.5): PLAN.md, "ON/OFF, re-measured" | The cap's bore moved 2.8 mm forward; the top frame sits at the front end of its slots (3 mm), so the lever is unchanged. The tip stays on the 4.5 mm button within 1.1 mm of its centre, less than the photo's uncertainty: `fit_onoff` (the cap's bore on the cap's datums) confirms the place before the cap is printed. Release check 6b: bore and test hole within 0.5 mm of the estimate |
| ON/OFF height and click | 0.5 mm proud, click 0.5 mm (inferred) | The plunger set: five lengths 0.2 mm apart, -0.4 to +0.4 mm |
| Fn, shutter | 13 / 18.4 mm from the rear, +-1.5 / +-1 | Bridge behind them: 1.1 mm (Fn), 1.2 mm (shutter) |
| Tripod socket Y | 0 to 3.8 mm toward the rear | Screw hole slotted over both; the end stop and the fences locate the camera |
| Strap lugs | phone scan, +-1.5 | Right lug: 1.8 to 2.3 mm to the cap's notch, 2.3 mm to the end pad; 3.7 mm to the right side frame |
| INFO, MENU, Movie, playback, erase | +-2 | Nearest rig parts as in R13 |
| Screen | 66 x 37, +-2 | R8 passes for 72 x 41 |
| Grip front, left end | 34.3 mm from the rear face; 53.6 mm from the socket | The cap's flexures: 1.5 mm preload, work from 0 to 3.5 mm |

## 1. Motion

Keyframes for the viewer: [viewer/animation.json](viewer/animation.json), 61 frames over 3 s: the battery door opens
(0 to 1 s), the lever pushes the plunger onto ON/OFF until its head lands on the cap (1 to 1.5 s) and holds (to 2 s),
returns (2 to 2.5 s) and parks up (2.5 to 3 s).

| | ON/OFF |
|---|---|
| Shaft | along X, at Y 31, Z 82.3, behind the screen's top; servo toward -X, in the top frame's hanger |
| Lever | 23.7 mm shaft to nose tip (22.1 mm across), 8.6 mm thick, over the cap's platform; the nose reaches 10 mm across onto the head |
| Plunger | 6 mm body in the cap's 6.3 mm bore (8.8 mm long), 10.1 mm head, 1 mm tip on the 4.5 mm button in its 6.3 mm bezel (inferred) |
| Force at the lowest stall torque | 6.2 N |
| Stop | the head on the cap's top face round the bore |
| Click / stop (travel of the tip) | 0.5 / 0.8 mm |
| Lever angle: stop / commanded press | 2.06 / 11.1 deg |
| Rest | -15 deg, nose 5.4 mm over the head; the plunger rests on ON/OFF |
| Lever clearance at rest / at press | 1.3 mm (the top frame) / 1.3 mm (the top frame); 2026-12-18: 1.3 mm (the top frame) / 1.11 mm (the cap's chamfered rear edge) |
| Park | -80 deg (up): the cap and plunger lift out |

The servo is commanded 9 deg past the stop. Past it the lever cannot turn; the servo holds the head on the cap with up
to its stall torque (8.4 N at 6 V, inferred). ON/OFF sees no more than its travel at the stop, which the plunger's length
sets: pick it from the set at setup (README.md, "Assembly").

## 2. Collisions

Pairwise intersection volume of every viewer body (static, at all 61 keyframes, and the lever with the plunger swept in
0.5 deg steps from 5 deg past its park to 10 deg past the press). Touching faces give zero volume. Defects: none
(verified). Intended contacts with their volumes: [preprint/collisions.txt](preprint/collisions.txt).

## 3. Free buttons (R13)

Each zone is a 15 mm cylinder from the button's face, 20 mm along its normal (a fingertip to its first joint), cut at the
camera plate's top. v4.2: OK and the four arrows (5.2 mm from OK, inferred) are free buttons, checked with the lever at
rest and parked. Numbers in the R13 row above.

## 4. Pi camera view

Raspberry Pi camera documentation (Camera Module 3 Wide: IMX708, 4608 x 2592, 1.4 um pixels, 2.75 mm lens, 102 x 67 deg,
focus from about 5 cm). Rays from the lens to 1 mm points on the screen, every 0.1 s of the motion. The ON/OFF servo
sits behind the screen's top edge, so the pose moved down: a search over the arm's slots (every lever pose, both screen
sizes, 55 mm or more away) gives 54 poses that see the whole 72 x 41 area; 102 / 44 / 55 has the most pixels per mm.

## 5. Gridfinity

kennetek gridfinity-rebuilt-openscad `standard.scad` (42 mm pitch, foot 0.8 / 1.8 / 2.15 mm, 41.5 mm top, r 3.75).
Every foot is 35.62 / 37.18 / 37.2 / 41.48 mm wide at 0 / 0.8 / 2.6 / 4.75 mm, exactly on its cell (verified).

| Part | Cells (seen from the screen side: left, middle, right; rows from the lens side) |
|---|---|
| Camera plate | row 4, all three (its side frames stand on the table beside the baseplate) |
| Pi bin | left, rows 5-7 |
| Electronics bin | middle and right, rows 6-7 |

The middle and right cells of row 5 stay empty.

## 6. Printability and filament

No slicer run for v4.2: grams are solid volume x 1.27 g/cm3 (the parts print solid). Every part is closed and fits the
bed (verified).

| Part | State | Size on the bed (mm) | Pose | Supports | g (solid) |
|---|---|---|---|---|---|
| `fit_bore` | new v4.2 | 50 x 14 x 10 | flat | no | 7.3 |
| `plunger_long` | new v5.1 | 52.3 x 24.2 x 17.9 | heads on the bed, tips up | no | – |
| `plunger_set` | new v4.2 | 66.4 x 10.1 x 13.5 | heads on the bed, tips up | no | 3.0 |
| `cap` | changed v4.2 | 119.6 x 42 x 65 | upside down | under the low back pad | 16.5 |
| `lever_onoff` | changed v4.2 | 32.7 x 19.1 x 12.5 | servo-side face on the bed | no | 5.1 |
| `camera_plate` | changed v4.2 (a v4.1 print works) | 144.5 x 63 x 112 | feet down | no | 148 |
| `top_frame` | unchanged since v4.1 | 156.5 x 63 x 64.4 | top face on the bed | under the hanger's lower tab support | 240 |
| `pi_bin`, `elec_bin`, `cam_mast`, `cam_arm`, `cam_head`, `cam_bar`, `rb_clip`, baseplates | unchanged | | | | |

Mirror images (`preprint.py handedness`, also release gate check 10, verified): every print file that has an assembly
mesh is its assembly part turned, not mirrored. `plunger_set`, `fit_bore`, `fit_datum`, `fit_servo` and the baseplates
have no assembly mesh and are not judged (the plunger is round; its dimples are on the head's top).

Enclosed voids (`preprint.py voids`, verified): no part has a hole that material closes both below and above; the
lever's horn tunnel opens at its edge.

Walls (rays from 4000 surface points per part, verified): the cage parts 1.79 mm or more off the SG90 tab pilots. The
plunger set 1.84 mm or more (the dimples sit 1.85 mm in from the head's rim). The lever has feather edges under 1.6 mm
on 0.3 % of its surface where the horn tunnel and the clamp pilot exit, as in v4.1.

## 7. Fasteners

Holes: M3 clearance and slots 3.4 mm; pilots for screws that cut their own thread 2.8 mm; SG90 tab pilots 1.5 mm. Thread
length measured along each screw's axis in the assembly (verified).

| Screw | Qty | Where | Thread cut |
|---|---|---|---|
| M3 x 16 | 6 | top frame down into the side frames' top edges | 10.0 mm |
| M3 x 16 | 2 | right side frame and its tab into the cap's end plate; take out to take the camera out | 3.3 mm |
| M3 x 8 | 1 | lever clamp on the horn arm | 4.9 mm |
| M3 x 10 | 2 | Pi camera mast foot into the Pi bin | 6.0 mm |
| M3 x 16 | 2 | Pi camera arm through the mast into its screw bar | 7.0 mm |
| M3 x 8 | 2 | Pi camera head pivot and tilt lock | 4.0 mm |

Not M3, on purpose: the 1/4"-20 x 3/8" camera screw (buy one) and the SG90's supplied screws (2).

## Measurements that would shrink the margins (none blocks printing)

| Measure | Settles |
|---|---|
| ON/OFF's centre from the right end and the rear face (calipers) | the plunger tip's 1.6 mm margin on the button |
| Click force of ON/OFF | R14: the lever gives 6.2 N at the lowest stall torque, twice a 3 N click |
| ON/OFF's travel to the click | which plunger of the set to start with |
| One screwed joint's play under 7 N (dial indicator) | the 0.02 mm assumed per joint |
| Fn and shutter centres from the rear face | the bridge's 1.1 mm |

## Print order

1. `fit_bore` and `plunger_set`: pick the bore fit (README.md, "Assembly", step 1).
2. `cap` (with the bore you picked) and `lever_onoff`.
3. `camera_plate` only if you have no v4.1 print. Keep `top_frame` and every other part.
No longer used: `lever_ok`, the second SG90.

Assembly: [README.md](README.md).

Re-run: `viewer/export.sh` (from `viewer/`), then
`uv run --no-project --with trimesh --with manifold3d --with numpy --with embreex --with rtree --with scipy --with pillow --with shapely --with networkx python preprint/preprint.py`,
then `uv run python viewer/pack.py`. Renders: `uv run python preprint/views.py OUT [cam]`; photo comparisons:
`uv run --with pillow python preprint/compare.py OUT PHOTOS` ([back](preprint/compare_back.png),
[top](preprint/compare_top.png), [front](preprint/compare_front.png), [side](preprint/compare_side.png),
[3/4](preprint/compare_three_quarter.png)).
