# 2026-12-14: 10 switches between USB mode Storage and MTP with the cable in (no flash, build webcam-5)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-14 | No flash. Build webcam-5 (Disable IBIS), mains power, cable in. Five times `epm2mod camera usb-switch storage` (MTP, no root, commit 4e1dfc02) and five times its steps from Storage through the cable helper, alternating, ending in MTP. Settings 82, 447, 31 and 19 read after each switch | Disable IBIS `23080b8e33491050ddfe3473fd36b8a866d3a970d3b3e92cabe3f2bc03ef6399` | PASS. 10 of 10 switches came back in the asked class: MTP to Storage in 2.2-2.3 s (3.8-4.4 s per command), Storage to MTP in 5.0-6.6 s to the first MTP read. Only setting 82 changed (0 in Storage, 4 in MTP); 447 = 1, 31 = -7, 19 = 0 throughout (experiments/2026-12-14-usb-reboot/results/camera-run-3.md). |
