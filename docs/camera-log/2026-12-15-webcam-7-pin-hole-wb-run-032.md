# 2026-12-15: the release plan's camera session on the Mac (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac on mains power. `pytest tests/e2e/test_camera_scripts.py --env camera -k "release-1 or release-2 or release-3 or regression-shipped or test_label or test_flow" -m "not slow" --record e2e-release-plan` at 8bd31d01, 17:16-17:40 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 65 passed in 1435 s, every criterion of release-1, release-2, release-3 and regression-shipped, LABEL and FLOW PASS, each script ended with status 0. Wear: 6 shutter actuations (13554 to 13560), 0 flashes, 23.66 min live view (budget 53). The end restore left only flash copies different and put the menu place back. Card files 60 before and after. |

The only firmware error in the Debug Log is the stock 0x2300023E at the shutter release (6 times). The sealed record
is docs/camera-runs/2026-12-15-e2e-release-plan.json. `epm2mod release record` wrote the plan's Result and
docs/camera-log/2026-12-15-webcam-7-pin-hole-wb-release-record.md with the plan's Tested line.
