# 2026-12-17: RawTherapee 12-film look pack camera check (run 042c)

No flash. Build on the camera: `webcam-7-pin-hole-wb` (Disable IBIS, label `2027.02.15`, sha256 `0e52efc0f1254b16be6f8eadb637fc67ec5acaab55c65ebe31fff07e5d95050b`). Look pack sha256 `b178a6f43a5194b735103def032b50307f6e2d4eff609dcbd327ba5b62256949`.

## Run

Developed `PB130001.ORF` and eight site RAWs over USB MTP one RAW at a time using `epm2mod.lutcheck` primitives with `lutcheck.DEVELOP` settings and Keep Warm Color Off (`429 = 0`). The ninth site RAW (`PA300151.orf`) came from run 042b on the same build and look pack. Every JPEG checked out with Gradation Normal (User-Selected), Noise Filter Off, WB Auto (Keep Warm Color Off), and CompressionFactor 4. Card free space before and after matched to the KiB, and the owner's look pack and settings were restored.

## PB130001 camera scores

Natural against the model reading: **0.00 ΔE2000**. Eleven of twelve film simulations passed every color region. Moonlight passed All colors at 0.47 (limit 1.33) and exceeded only Oranges and yellows at 1.25 (limit 1.13).

| ART | Film | Verdict | Camera vs model (All colors) | Camera vs LUT (All colors) |
|---|---|---|---|---|
| 1 | Time Zero | PASS | 0.59 | 0.69 |
| 2 | PX-100 Cold | PASS | 0.54 | 0.73 |
| 3 | PX-70 | PASS | 0.55 | 0.78 |
| 4 | Soft Warming | PASS | 0.61 | 0.83 |
| 5 | Edgy Ember | PASS | 0.61 | 1.02 |
| 6 | Polachrome | PASS | 0.60 | 0.99 |
| 7 | Fuji 160C | PASS | 0.61 | 1.11 |
| 8 | Elite Color 400 | PASS | 0.58 | 1.12 |
| 9 | Crisp Winter | PASS | 0.76 | 1.36 |
| 10 | Futuristic Bleak | PASS | 0.65 | 1.03 |
| 11 | Moonlight | Oranges and yellows 1.25 (lim 1.13) | 0.47 | 0.87 |
| 12 | Smokey | PASS | 0.58 | 1.03 |
