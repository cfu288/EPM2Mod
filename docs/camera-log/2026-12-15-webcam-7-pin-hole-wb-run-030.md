# 2026-12-15: release-3 on the Mac with the live 1 fix (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15), USB mode MTP, the owner's Mac on mains power. `pytest tests/e2e --env camera -k release-3 -m "not slow"` at 6e408994, 15:13-15:16 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | Pass: exit 0, 9 of 9 criteria. In the RAW step, the Playback key press in playback went out as live 1 (result 65), the GUI state went from 0x3000 to 0x5100, and the walk reached RAW Data Edit's list. Wear: 1 shutter actuation, 2.23 min live view (budget 6). The end restore left only flash copies different and put the menu place back. Card files 60 before and after. |

The only firmware error in the Debug Log is the stock 0x2300023E at the shutter release. The sealed record is
docs/camera-runs/2026-12-15-e2e-release-3.json, written by the suite with `--record`. `camruns.problems` prints `[]`.

Tested: tools/release-test/release-3.src 00a9f494003cc8e0c40196f5800df156f7662e7fd6bef8225c60dce78224dfdc PASS run at 6e408994 (Mac)
