# Camera run 4: USB write of webcam-7 (2026-12-14)

The camera ran webcam-5 (label 2027.02.07) in USB mode Storage, with the cable helper running.
`flashwrite.py w7a build/webcam-7-no-stabilizer.BIN --i-flash-a-known-build` (sha256 25f80244…) passed its guard and
the 0x9121 check (683 chunks in 5.5 s); 0x9123 answered 0x2001 and the camera left USB 1.0 s later. The owner left the
cable in, pressed ON/OFF at the camera's "OK" screen, and switched the camera on again. A memory read of the build
label (`file memdump EPM2MEM.BIN 7ebb2ffa 82`) then read "EPM2Mod 2027.02.11", webcam-7's label.

Result: PASS, the second complete firmware update over USB.
