# 2026-12-14: the first camera run of the e2e suite (no flash, build webcam-6)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-14 | No flash. Build webcam-6 (Disable IBIS), USB mode MTP. `pytest tests/e2e --env camera --build webcam-6 -k "stress or regression or release" -m "not slow"` at 9849689c | Disable IBIS `c3630f2fdf01ea229e22c3a0e046cc98946b44ae8ff69c63a5ad59b1d2a9882c` | 35 passed, 50 failed, 2 skipped. 30 failures are NO RECORD (scripts stopped early) and 6 are undeclared setting changes. Ctrl-C did not stop the run. Side effects: 2 shutter presses, 2 photos on the card, settings 82/447/31/19 unchanged, the whole table not checked (experiments/2026-12-14-e2e-camera-run-1/README.md). |
