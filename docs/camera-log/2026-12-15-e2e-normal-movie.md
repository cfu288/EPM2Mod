# 2026-12-15: e2e normal movie (no flash, build webcam-7-pin-hole-wb)

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-15 | No flash. Build webcam-7-pin-hole-wb (Disable IBIS, label 2027.02.15: webcam-7 with card-looks-11; its build description and card-looks-11 spec copied into the checkout, not committed), USB mode MTP, this Linux host. `pytest tests/e2e --env camera -k "test_normal_movie"` at 855b91fb, 02:56-02:57 | Disable IBIS `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b` | 1 passed. NORMAL_MOVIE passes: one new movie file (PC140022.MOV, 42,574,790 bytes in 20.56 s, 2.07 MB a second), no movie check failed (every byte read back, `ftyp` at bytes 4 to 8, a `moov` box). No setting changed, the shutter count stayed at 13535, and the card gained only the MOV (58 to 59 files). Records in the local run folder. |
