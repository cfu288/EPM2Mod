# 2026-12-15: release-2 and the Mac webcam runs (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac. `pytest tests/e2e --env camera -k "release-2 or release-3 or regression-lss" -m "not slow"` at f3f659c2, 04:53-05:05 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | release-2 passes every criterion (15). release-3 failed RAW, END and SETS: from step 56 the camera stayed in playback (0x3000), and the walk to RAW Data Edit stopped. regression-lss failed every criterion at setup, because the camera was still in playback. Records in the local run folder. |
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac on mains power. `pytest tests/e2e/test_webcam.py` (soak, tether, photo pause, crash restore) at 5f858bfa, 13:16-14:21 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 3 passed and 1 xfailed. SOAK passes W2, W3, W4, W5, W7, W8, W9, W14 and RULE: 3654 s, longest gap 0.33 s, no restart. TETHER passes with 2 photos. CRASH_RESTORE[APP] passes. PHOTO_PAUSE is the accepted known issue W13: the stream came back after 5.13 s and 4.94 s. |
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac. The photo steps test at 5f858bfa, 14:22-14:24 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 1 passed and 1 xfailed. PHOTO_STEPS passes with 3 photos and every tether check. W13 (accepted): the stream came back after 5.33 s, 5.22 s and 5.44 s. |

The sealed records of these runs are in docs/camera-runs/ (2026-12-15-e2e-release-2.json, written by the suite's record
writer from the run's release-2 checks; 2026-12-15-webcam-7-pin-hole-wb-mac.json and
2026-12-15-webcam-7-pin-hole-wb-mac-steps.json, written by the suite with `--record`).

Tested: tools/release-test/release-2.src 1532bc6d2fe80d82b05e3a9d0bf075ad1d18e61c5b702c034506a7e6b038ee83 PASS run at f3f659c2 (Mac)
