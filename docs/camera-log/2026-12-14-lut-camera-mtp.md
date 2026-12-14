# 2026-12-14: `epm2mod lut camera-check` over the cable, run 1 (no flash, build webcam-6)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-14 | No flash. Build webcam-6 (Disable IBIS), USB mode Storage, cable helper running. `epm2mod lut camera-check` at 50c6b9a2 | Disable IBIS `c3630f2fdf01ea229e22c3a0e046cc98946b44ae8ff69c63a5ad59b1d2a9882c` | Exit 6 before any camera step: the request `lut-check-to-mtp` ran `tools/lut_camera_shell.py`, which failed to import `repo_paths` from `epm2mod.paths`. The tool left the test RAW and the test look pack on the card; they were put back by hand from its backup. Settings unchanged (experiments/2026-12-01-lut-camera-test/results/README.md). |
