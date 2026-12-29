# Test rig harness: requirements

The rig holds the E-PM2 so the Pi can press ON/OFF, see its screen and power-cycle it, with no hand on the camera.

## v4.2 (2026-12-14): ON/OFF only

The camera findings of 2026-12-14 (branch exp/usb-flash-check) remove every reason to press OK:

- Firmware updates run over USB with no OK + ON/OFF hold: the camera's own update operations (0x9121 check, 0x9123
  write) flashed webcam-5 over the cable on 2026-12-14 (camera runs 2 and 3). The update ends on the camera's "OK"
  result screen, which waits for the power switch.
- The USB mode switches without a replug: `prm psave 8` and then `file reboot` (10 of 10 runs, 2026-12-14).
- Menus, playback and keys are driven over the cable in the shooting session (`ui key`).

So the rig presses only ON/OFF: after a USB update's result screen, to power on with the cable out for card-script runs,
and to switch off. The OK requirements are dropped: R2, R3, R14, R17 and R18 now name ON/OFF only, and R13 checks OK and
the arrow pad as free buttons. The owner then asked (2026-12-14) for ON/OFF to be pressed through a guided plunger, so
that the lever, its joints and the servo's play do not set where the press ends: R2 and R17 to R19 below say how.
Each requirement has the check that decides it. A design passes only when every check passes.

| # | Requirement | Check |
|---|---|---|
| R1 | The camera body in the model matches the real camera: seen from the back (the screen side), the screen is left of center, and the arrow pad with OK, INFO, MENU, playback and Fn are on the right. ON/OFF and the shutter button are on the top plate, right end. | Render the back and the top next to the owner's photos and the manual's parts diagram (cite the page). The positions of the screen, each button and the lens mount agree within 1 mm with the measurements in PLAN.md. |
| R2 | v4.2: the servo's lever pushes a plunger that slides in a bore in the cap, straight over ON/OFF; the plunger's tip presses the button. The hard stop is the plunger's head landing on the bore's rim, the cap's top face, just past the click: the cap lies on the camera, so neither the lever nor the frame sets where the press ends. The plunger is at least 4 mm across (v4.2: 6 mm; the owner rejected a 4 mm x 18 mm pin in v3.3) and comes in a length set that picks the stop. | `preprint.py motion`: at lever angle 0 the nose touches the head and the tip rests on ON/OFF; the head lands on the cap when the tip has travelled click + 0.3 mm (within 0.05 mm, on the meshes); the tip is in the button at the stop. Servo overtravel up to 10 degrees past the press ends on the stop. |
| R3 | The press still works when the servo sits off its planned place. | Tolerance analysis: with the servo ±1.5 mm in each axis and ±3 degrees off, the nose stays on the plunger's head and still drives it onto its stop. State the actual margins, and the plunger tip's margin on the button. |
| R4 | No thin part carries load. | Every wall or beam on a load path is 1.6 mm or more (1.8 mm in the v4 cage parts, R21). The loads are sized for the received servo's highest stall torque, 1.9 kg·cm at 6.0 V (PARTS.md), with a safety factor of 2 for PETG. List the thinnest load-path section. |
| R5 | A lens can be changed with the camera in the rig. | The swept volume of a lens up to 65 mm across, twisted 60 degrees and pulled straight out, is free of every part and cable. Check the 17 mm and the 45 mm f/1.8. |
| R6 | The camera lifts out and goes back without taking the frame or the servos off, with at most three screws (v4: the camera screw and the side frame's two cap screws). | Assembly sequence check: list the steps and the screws touched. |
| R7 | The tripod screw can be reached and turned from below. | A screwdriver or thumb-screw access path is clear through the baseplate and the plate. |
| R8 | The Pi Camera Module 3 Wide sees the whole screen, sharp and unblocked. | At every keyframe: 100% of the screen's active area is in frame and in the focus range, with no part or cable in the line of sight. Report px/mm. |
| R9 | The battery door can stay open for a dummy battery, and the cable leaves cleanly. | The door rests on its ledge. Nothing reaches below the baseplate underside. The cable path is clear at the measured cable diameter. |
| R10 | The rig fits a standard 3x9 Gridfinity baseplate, 3x4 for rows 4 to 7 (`print-now/baseplate_3x4.stl`), plus a 3x3 for rows 1 to 3 when the light target is used (`baseplate_3x3.stl`); Gridfinity Rebuilt, thin style, no magnets. | The Gridfinity foot profile and the cell positions match. Anything overhanging the edge is listed. |
| R11 | Only M3 screws, apart from the 1/4"-20 camera screw and the SG90's own screws. | Fastener list with the engagement depth of each screw. |
| R12 | It prints on the Snapmaker U1 without needless filament. | Per-part grams, print time, supports, and bed fit. |
| R13 | Every other button stays reachable by hand. | A 15 mm fingertip cylinder along each button's normal is free; v4.2: OK and the arrow pad too (no OK lever). |
| R14 | The servo presses ON/OFF with force to spare. | At the servo's lowest stall torque, 1.4 kg·cm at 4.8 V, the lever gives at least twice the button's measured click force. Until the force is measured, report the force the lever gives. |
| R15 | The Pi Camera Module 3 connects to the Pi Zero W with one stock cable, held on the rig, with no adapter. | `preprint.py ribbon`: the drawn ribbon runs from the Pi's 22-pin connector to the module's 15-pin connector, leaves and enters each connector straight along its slot, and the Pi's connector end faces the mast. Its length at every arm setting (height, reach and tilt across their slots) is at most the cable bought. The collision, R5, R8 and R13 checks include the ribbon: it touches nothing but its connectors and its clip, and stays out of the lens keep-out, the screen view and every fingertip zone. |
| R16 | No part floats. | `preprint.py floating`: every printed part, reference body and cable reaches the baseplate through a chain of contacts (gap 0.2 mm or less, an overlap counts; screws are bodies of their own), levers at rest. A cable can hang on a part but holds nothing up. Keep-out zones are not parts and are left out. |

## Material (2026-12-14)

The stiffness check uses PETG at 1.5 GPa: the lowest printed-specimen tensile modulus in the Prusament PETG technical
data sheet, version 1.1, 16-02-2022 (1.5 +-0.1 GPa printed horizontal, 1.6 vertical xz, ISO 527-1; flexural 1.7 and
1.6 GPa, ISO 178;
[sheet](https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2023/10/9f8d2165-tds_prusament-petg_n_en.pdf)).
The sheet's values are already as printed (0.20 mm layers, 100 % infill), so no layer factor is applied on top. Which
filament the owner prints with is not known; with another PETG, take its sheet's lowest printed value.

## The frame does not give (v4 cage, 2026-12-13)

User stories (the owner's, first person). Each has the checks under it that decide it.

1. **When the lever presses ON/OFF, I want the frame's give not to matter, so that every press reaches the stop.**
   - R17. v4.2: the frame, the lever and their joints are in the drive path only. Under the stall force at the nose,
     their give (0.02 mm per screwed joint, assumed until measured) is under half of the nose travel the software
     commands past the stop (9 degrees), so the servo always drives the plunger's head onto its stop. Check:
     `preprint/stiffness.py` (finite elements, release gate check 11), validated on cantilevers.
2. **When the servo is driven past the stop, I want the stop to hold, so that the button never gets more than its stated
   travel.**
   - R18. The hard stop alone bounds the press: the plunger's head lands on the cap 0.3 mm past the click, and the cap
     lies on the camera. Under the servo's highest stall torque (1.9 kg cm, the received SG90), the stop path
     (plunger, the head on the cap, the cap) lets the tip go at most 0.105 mm further (0.15 mm with 30 % margin, the
     head's contact counted as one 0.02 mm joint). So ON/OFF is never pushed more than about 0.4 mm past its click.
     Check: `stiffness.py`, load case "stall".
   - Which plunger of the set ends the press 0.3 mm past the click depends on the button's height and click travel,
     both unmeasured: the set covers -0.4 to +0.4 mm in 0.2 mm steps.
   - The button force at that travel is the button's own spring force: unknown (no measurement). The smallest
     measurement that settles it: press ON/OFF on a kitchen scale in 0.1 mm steps to 0.5 mm past the click.
3. **When I put the camera in, I want the plunger on the button's centre, so that a press does not slip off.**
   - R19. The tolerance chain: camera plate fences and end stop to the camera (0.4 mm gaps); the cap's pads and
     flexures to the camera; the plunger in its bore (0.15 mm a side with the 0.3 mm fit). The tip may sit up to
     1.6 mm off ON/OFF's modelled centre before it meets the top plate; ON/OFF's place is an estimate (+-1.5 mm).
     The lever's nose may sit 3 mm off in X or Y and still drive the head (R3). Check: `preprint.py motion` (R2, R3).
4. **When the cage is on, I still want to use the camera by hand and change lenses, so that the rig does not get in
   the way.**
   - R20. Every keep-out stays clear: the fingertip zones (R13), the lens (R5), the tripod screw (R7), the USB plug
     (keep-out), the Pi camera's view of the screen (R8), and the camera's way out (R6: take out the two cap screws
     and the camera screw, lift 17 mm, slide 90 mm toward the lens). Check: `preprint.py`.
5. **When I print and build it, I want plain parts and my own screws, so that I need nothing new.**
   - R21. M3 screws that cut their own thread only (R11). Every wall in a cage part 1.8 mm or more, except round the
     SG90 tab pilots, whose 1.6 mm is set by the servo's own hole-to-body distance. Supports only where the print
     table says. Print the cage parts solid (100 % infill), as the stiffness check assumes. Check: `preprint.py
     printgeo`, the release gate.
6. **When a script presses a button, I want it to know the press happened, so that a missed press is never taken as
   done.**
   - R22. A script requirement, not a mechanical one: with USB in, the press counts when the camera's own key event
     arrives; with USB out, when the Pi camera sees the screen change (or a lamp, where one shows) within a timeout.
     A press without that confirmation is reported as a failure. v4.2: after a USB update the result screen ("OK")
     waits for the power switch: the ON/OFF press there is confirmed when the camera comes back on USB. Where the Pi camera must see: PLAN.md, "What the Pi
     camera must see". Optional, not required: a current sensor on the servo supply to see the stall at the stop
     (for example an INA219 breakout on the 5 V servo line).
