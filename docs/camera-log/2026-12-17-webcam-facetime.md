# 2026-12-17: macOS Camera Extension, hardware decode, and FaceTime check on webcam-7-pin-hole-wb

No flash. Build on the camera: `webcam-7-pin-hole-wb` (Disable IBIS, label `2027.02.15`, sha256 `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b`).

## Measured runs on the Mac

- **Shutter press during a stream (2026-12-15, run 031):** One shutter actuation during a 60 s stream saved both JPEG and ORF and delivered both over tether. The picture paused for 6.63 s and resumed on its own.
- **Hardware H.264 decode in the camera extension (2026-12-17, run 040c):** A 195 s live session delivered 4,989 frames at 1920 × 1080 and 29.35 frames per second to an AVFoundation client through the installed `EPM2Mod E-PM2` camera extension, with a longest gap of 0.281 s and 7.3 ms median delay. Server plus extension CPU dropped from 77.9 % to 9.4 % (plus about 4.3 % in `VTDecoderXPCService`), with 752 movie writes skipped and 0 decode errors.
- **FaceTime human check (2026-12-17):** The owner confirmed that FaceTime on macOS showed the live picture from `EPM2Mod E-PM2` on the hardware-decode build.
