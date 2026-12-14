# Camera run 3: USB write of webcam-5, left to finish (2026-12-14)

The camera ran webcam-6 (label 2027.02.09, read from memory before the run) in USB mode Storage, on a dummy battery
at level 100 %. `flashwrite.py w5e build/webcam-5-no-stabilizer.BIN --i-flash-a-known-build` ran through the cable
helper: the guard passed, the 0x9121 check passed (passed 1), 0x9123 answered 0x2001, and the camera left USB 1.0 s
later. The raw log is in out/ (w5e).

The camera then showed the update screen below: the turning-arrows icon, "do not touch" and "do not pull the cable".
This time the cable stayed in.

![The E-PM2's update screen during the USB write](../../../docs/images/usb-flash/update-screen-2026-12-14.jpg)

Result: pending (the label read after the update finishes and the owner switches the camera off and on).
