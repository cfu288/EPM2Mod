# The first camera run of the e2e suite (2026-12-14, 05:28-05:39 UTC)

Build webcam-6 Disable IBIS (label 2027.02.09), mains power, cable in, USB mode MTP. Mac checkout at 9849689c
(test/webcam-5-regression). Command, run from `cli/`:

    uv run --no-sync pytest tests/e2e --env camera --build webcam-6 -k "stress or regression or release" -m "not slow" --html report.html --junitxml e2e.xml --checks-json checks.json -rA

`--build webcam-6` is needed, because the default build (the pinned one) refuses the camera's label. The
self-check passed. Result: 35 passed, 50 failed, 2 skipped (no lab run of release-1), and 11 deselected. The run
took 11 min. Raw output is in `out/` (not in git).

## Failures by cause

| Cause | Count | Criteria |
|---|---|---|
| NO RECORD: the script stopped before the step that records the criterion | 30 | release-1 C1-C8, C11, PNL, GRB, BTN, LINES, GATE, B50, LIST; release-2 FN, PMF, MOV, GRB; release-3 GRB, END; regression-shipped IBS, IV, LG, LBX, SPT, LSS, PK, LOOK |
| SETS: settings changed and not declared | 6 | release-1, release-2, release-3, regression-lss, stress-1, stress-2 |
| Step FAIL | 6 | release-2 PRE and ROWS, regression-lss PRE and LSS, stress-2 PMFMODES and MISSING |
| SHUT: fewer shutter presses than planned (the scripts stopped early) | 4 | release-1 (0 of 1), release-2 (0 of 1), regression-shipped (0 of 3), regression-lss (1 of 2) |
| Content | 3 | release-2 LOOK (no film names found), release-3 RAW (0 JPEGs, expected 1), regression-shipped ABK (1 JPEG, expected 3) |
| LOG: firmware error 0x2300023E | 1 | regression-lss |

## Suite defects (infrastructure)

- Ctrl-C (SIGINT to pytest) does not stop the session. Sent after release-2, the run went on to the end.
- Why each script stopped is not in the report. NO RECORD names neither the step nor its answer.
- The default `--build` is the pinned build, so a run on any other flashed build needs `--build`.

## Side effects

Shutter count 13533 → 13535 (2 presses). Card files 14 → 18: 2 photos, each JPG and ORF (PC130011, PC130012);
no MISC/ folder or print-order file. USB switches: 0. Settings 82, 447, 31 and 19 are the same after the run. The
SETS failures show other settings changed between scripts. Whether the whole table is back to its state before the
run is not known, because no snapshot was taken before it. The owner saw the camera "trying to print" during this
run or the LUT check after it. After a restart into MTP the camera showed GUI 0x6005, and `live 1` gave live view.
