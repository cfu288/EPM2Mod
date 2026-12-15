# 2026-12-15: rerun of three e2e scripts (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15: webcam-7 with card-looks-11; its build description and card-looks-11 spec copied into the checkout, not committed), USB mode MTP, this Linux host. `pytest tests/e2e --env camera -k "regression-shipped or stress" -m "not slow"` at 407b5e61, 02:15-02:28 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | 28 passed, 3 failed, 1 skipped (stress-2 MISSING: EPM2LOOK.BIN on the card). regression-shipped passes every criterion, LSS and ABK included. Failed: stress-1 UNSAVED, CONFLICT and SETS (35, 549, 555, 625). The run started with all eight Myset flags at 1 (the owner's Mysets, restored before), where part 4 started with Myset1 empty. The "reset Myset1" step ended at 0x5701 with no myset_press record, and the next save stored Myset2 (54) where 53 was expected. The end restore wrote every setting back (flash copies only differ), and a new MTP link's first shell line answered after the run. Records in the local run folder. |
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, this Linux host. `pytest tests/e2e --env camera -k "stress-1" -m "not slow"` at 56677a62 (the menu place put on Shooting Menu 1 before each script), 03:01-03:06 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | 9 passed: stress-1 PRE, UNSAVED, CONFLICT, PARTIAL, SHUT, SETS, CARD, LOG and WEAR. Shutter count 13535 and card 59 files before and after. The end restore wrote every setting back (flash copies only differ: 18, 46, 69, 80, 566, 616) and ended "menu place: back to tab 0, row 255". Records in the local run folder. |

The sealed records of these runs are in docs/camera-runs/ (2026-12-15-e2e-regression-shipped.json,
2026-12-15-e2e-stress-2.json and 2026-12-15-e2e-stress-1.json, written by the suite's record writer from each run's
checks).

Tested: tools/release-test/regression-shipped.src dce41db6c3f922130cd2a8853c72934b2460d80f9d5dde48cca2b86fb50d7600 PASS run at 407b5e61 (part 5)
Tested: docs/release-tests/regression-shipped.md 03191b27ca3aebba55ee23ee28494bfcc225bb159f6214f0138bdd080ae14913 PASS run at 407b5e61 (part 5)
Tested: tools/release-test/stress-2.src eeaba06f422c9c8f5f9b5cc563f819838233a2562e524c6a89c0b24610e4693f PASS run at 407b5e61 (part 5), MISSING skipped (look pack on the card)
Tested: tools/release-test/stress-1.src 1287664ac0e305ea4c1e519a2f58e75967eeb7b0bbd390c4fba16738047e4293 PASS run at 56677a62 (part 6)
