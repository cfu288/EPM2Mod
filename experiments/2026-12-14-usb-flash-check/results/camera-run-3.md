# Camera run 3: USB write of webcam-5, left to finish (2026-12-14)

The camera ran webcam-6 (label 2027.02.09, read from memory before the run) in USB mode Storage, on a dummy battery
at level 100 %. `flashwrite.py w5e build/webcam-5-no-stabilizer.BIN --i-flash-a-known-build` ran through the cable
helper: the guard passed, the 0x9121 check passed (passed 1), 0x9123 answered 0x2001, and the camera left USB 1.0 s
later. The raw log is in out/ (w5e).

The camera then showed the update screen below: the turning-arrows icon, "do not touch" and "do not pull the cable".
This time the cable stayed in.

![The E-PM2's update screen during the USB write](../../../docs/images/usb-flash/update-screen-2026-12-14.jpg)

When the write finished, the camera showed its result screen, "OK":

![The E-PM2's result screen after the USB write](../../../docs/images/usb-flash/result-ok-2026-12-14.jpg)

The owner switched the camera off and on with the cable in. Over the cable helper, a memory read of the build label
(`file memdump EPM2MEM.BIN 7ebb2ffa 82`) then read "EPM2Mod 2027.02.07": webcam-5's label, where the camera ran
webcam-6 (2027.02.09) before the run.

Result: PASS. The camera's firmware was replaced over USB, with no card and no button hold. The only hands step
was the power switch at the result screen.
