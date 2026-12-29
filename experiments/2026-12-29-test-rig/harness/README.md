# E-PM2 harness v4.2

This harness holds an Olympus E-PM2 so a single SG90 servo can press its ON/OFF button. The servo's lever pushes a 6 mm plunger that slides inside a bore in the cap, directly above ON/OFF. The press stops when the plunger's head lands on the cap, 0.3 mm past the click. Because the cap rests directly on the camera, the lever, frame, and servo play do not affect where the press ends.

v4.2 (2026-12-14) removes the OK button. Firmware updates, USB mode changes, and key presses now run over the USB cable, so the rig only needs to press ON/OFF: after a USB update's result screen, to turn the camera on with the cable unplugged, and to turn it off. The reasons, along with dates, are in [PLAN.md](PLAN.md), "Why v4.2".

## What to print

`print-now/` contains every part to print, already oriented for printing. Use PETG with 0.2 mm layers and print the parts solid (100 % infill), as the stiffness check assumes.

| Part | File | Print | Compared with v4.1 |
|---|---|---|---|
| Bore fit test | `fit_bore.stl` | flat, no supports | new: determines the plunger's bore fit |
| ON/OFF go/no-go plate | `fit_onoff.stl` | top face on the bed, lips up, no supports | new (2026-12-19): shows whether the cap's bore will sit on ON/OFF |
| Plunger set (five lengths) | `plunger_set.stl` | heads on the bed, no supports | new |
| Long plunger set (eight lengths) | `plunger_long.stl` | heads on the bed, no supports | new (2026-12-29): the screws hold the cap about 3 mm above the camera, where the first set is too short |
| Cap v5 with the ON/OFF insert pocket | `cap.stl` | top face on the bed, supports on | reprint (2026-12-21): locates on the shutter ring and the rail; the plunger's bore is in a turnable insert |
| ON/OFF inserts (four offsets) | `onoff_inserts.stl` | flanges on the bed, no supports | new (2026-12-21): set the plunger's place on the bench |
| ON/OFF lever | `lever_onoff.stl` | servo-side face on the bed, no supports | reprint: the nose pushes the plunger; removes the stop screw |
| Camera plate with both side frames | `camera_plate.stl` | feet down, no supports | optional: a v4.1 print works just as well. v4.2 replaces the OK servo's window with a single window in the right side frame and uses 13 g less plastic |
| Top frame with the ON/OFF hanger | `top_frame.stl` | top face on the bed, supports under the hanger's lower tab support (inside the servo pocket) | unchanged: reuse a v4.1 print |

Print `fit_bore` and `plunger_set` first: the bore test shows which bore size the cap needs (see "Assembly", step 1).

To print cap v5 and set its insert, follow [print-onoff-fix/README.md](print-onoff-fix/README.md).

You no longer need the OK lever or the second SG90. Keep your existing prints of the Pi bin, the Pi camera mast, arm, head, and screw bar, the ribbon clip, the electronics bin, and the baseplates.

## Screws

All M3 screws cut their own threads, so no nuts or drilling are needed.

| Screw | Qty | Where |
|---|---|---|
| M3 x 16 | 6 | top frame down into both side frames, through its slots |
| M3 x 16 | 2 | right side frame into the cap's end plate (remove these to take the camera out) |
| M3 x 8 | 1 | lever clamp on the horn arm |
| M3 x 10 | 2 | Pi camera mast foot into the Pi bin |
| M3 x 16 | 2 | Pi camera arm through the mast into its screw bar |
| M3 x 8 | 2 | Pi camera head pivot and tilt lock |

You also need the 1/4"-20 x 3/8" camera screw and the 2 screws included with the SG90.

## Assembly

1. Drop a plunger tip-first into each bore of `fit_bore` (6.1, 6.2, 6.3, and 6.4 mm; a dimple in the top marks the 6.1 end). Note the smallest bore where it slides down under its own weight without rocking. The shipped cap uses a 6.3 mm bore. If you need a different size, set `bore_fit` in `harness.scad` to your bore diameter minus 6, then export and reprint the cap.
2. Set the camera plate on row 4 of the baseplate, letting its side frames rest on the table beside the baseplate. Place the Pi bin on the left of rows 5 to 7, and the electronics bin across the middle and right of rows 6 and 7.
3. Fasten the camera to the plate from underneath using the camera screw.
4. Seat the cap on the camera: top pads down, back pads against the camera back, end pad against the right end, and its tab against the right side frame. Drive 2 x M3 x 16 screws through the frame and tab into the cap.
5. Insert plunger 3 (marked with three dimples on its head) tip-down into the cap's bore so it rests on ON/OFF.
6. Press the plunger's head down with a finger until it lands on the cap. If ON/OFF does not click, try plunger 4, then 5. If it clicks well before the head lands, try plunger 2, then 1. Use the shortest plunger that clicks reliably every time.
7. Mount the ON/OFF servo in the top frame's hanger using its two screws.
8. Place the top frame onto both side frames, push it toward the lens to the end of its slots, and tighten the 6 x M3 x 16 screws. The nose then sits on the plunger's head.
9. Clamp the lever onto the servo's horn with the M3 x 8 screw. At rest, the lever's nose sits over the plunger's head.
10. Mount the Pi camera mast, arm, head, and screw bar at height 102, reach 44, and tilt 55.
11. Place the Pi, relay, and breadboard into their bins and connect the cables. Route the camera's USB cable through the window in the right side frame and into the clip beside the camera's right end.
12. Command the servo to its stop angle plus 9 degrees and confirm that ON/OFF clicks on the camera.

To remove the camera, unplug the USB cable and coupler, then close the USB flap. Remove the 2 x M3 x 16 screws securing the cap to the right side frame. Park the lever up and lift the plunger out before tilting the rig to reach the camera screw, as the plunger will slide out of its bore when the rig lies on its back. Remove the camera screw, lift the camera and its cap together by 17 mm, and slide them toward the lens. The frames remain in place.

For checks and numbers, see [PREPRINT.md](PREPRINT.md). For design, measurements, and setup, see [PLAN.md](PLAN.md). For requirements, see [REQUIREMENTS.md](REQUIREMENTS.md). To view every part in position, see `viewer/parts.json`, with the lever, plunger, and battery door motion in `viewer/animation.json`.
