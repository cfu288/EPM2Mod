# 2026-12-14: the first camera run of `file reboot` (no flash, build webcam-5)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-14 | No flash. Build webcam-5 (Disable IBIS), USB mode Storage on the Mac through the cable helper. `epm2mod camera run` of experiments/2026-12-14-usb-reboot/reboot.cam (commit 39b237e5). The run wrote setting 82 = 4 to both stores and read it back, then sent `file reboot` | Disable IBIS `23080b8e33491050ddfe3473fd36b8a866d3a970d3b3e92cabe3f2bc03ef6399` | A real restart with the cable in: the USB transfer ended with Errno 5, and the camera left USB at 6 s and came back at 8 s as Storage (0x012E). The shell answered, with no hang. Setting 82 read 0 in both stores, so the restart skipped the power-off save (experiments/2026-12-14-usb-reboot/results/camera-run-1.md). |
