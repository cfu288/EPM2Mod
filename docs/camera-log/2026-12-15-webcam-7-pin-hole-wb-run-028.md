# 2026-12-15: release-3, regression-lss and release-1 on the Mac (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac on mains power. `pytest tests/e2e --env camera -k release-3 -m "not slow"` at e0fca2f6, 14:33-14:37 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Fail: exit 1, 6 of 9 criteria pass. RAW, END and SETS fail. In the RAW step (line 107), the Playback key press (`ui key skey 135` 0 then 1) did not leave playback: the GUI state stayed 0x3000, the walk to RAW Data Edit found no menu screen, and the run stopped. No JPEG was developed. SETS: setting 78 went from 1,1,1,0,0 to 0,0,0,0,0 because the END step did not run. The end restore put back every setting (only flash copies differ), but not the menu place. Card files 87 before and after. The same stop as the f3f659c2 run. |
| 2026-12-15 | No flash. Same build and Mac. `pytest tests/e2e --env camera -k regression-lss -m "not slow"` at e0fca2f6, 14:37-14:39 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 7 of 7 criteria. Wear: 2 shutter actuations, 2.27 min live view (budget 4). Card files 87 before and after. |
| 2026-12-15 | No flash. Same build and Mac. `pytest tests/e2e --env camera -k release-1 -m "not slow"` at e0fca2f6, 14:39-14:47 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 24 of 24 criteria. Wear: 1 shutter actuation, 8.04 min live view (budget 11). The end restore put the menu place back. Card files 87 before and after. |

In each run, the only firmware error in the Debug Log is the stock 0x2300023E at each shutter release. The sealed
records of the two passing runs are in docs/camera-runs/ (2026-12-15-e2e-regression-lss.json and
2026-12-15-e2e-release-1.json, written by the suite with `--record`). `camruns.problems` prints `[]` for each. The
release-3 record is in the local run folder only, because the run failed.

Tested: tools/release-test/release-1.src 1decd7f3b2ed56b74e69874a540fd7dc0e4d5eded156a38b2afceae42b6855d4 PASS run at e0fca2f6 (Mac)
Tested: tools/release-test/regression-lss.src bd81bf3774e7071a1771cc45436e7c735fa4dbc890eb719a8053aa43b95f4399 PASS run at e0fca2f6 (Mac)
