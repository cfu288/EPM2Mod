# 2026-12-31: raw-edit-colors-1 to -4, color, grain, and halation rows in RAW Data Edit

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-31 | `raw-edit-colors-1` (its description is in commit 307b9649e), label 2027.04.03: next-release-3 with `raw-edit-colors` and `raw-edit-colors-log` | Standard `562782aebf0653e06f8415434b88cfe76a89de65eec3c7fabf31d9a79a6ba97f`; Disable IBIS `25d1c49f6a4b3f86a7fdf8f33475a80635194fd49d1ab1eef0cda70c69fb8903` | **Not flashed.** The next row replaces it. |
| 2026-12-31 | `raw-edit-colors-2` (its description is in commit 45f1a0c79), label 2027.04.04: natural-regions-1 with `raw-edit-colors` and `raw-edit-colors-log` | Standard `e7d111c588f9300ca56056f991fddecf181a2f0eeea3e7e6acdfc2dbbae122c0`; Disable IBIS `164e6e0c206e9cb70c5328f81087e649c7968e9d06c49c5147b236678f9bbbed` | **Not flashed.** The next row replaces it. |
| 2026-12-31 | `raw-edit-colors-3` (its description is in commit 4eb9306b2), label 2027.04.05: raw-edit-colors-2 with other pictures for the eight colors | Standard `94cab150d38e810560e2d09936a933c8b355b524b43194fd7580e9a5d7b15f3c`; Disable IBIS `0cd17e5bf920de3a7b5a1eac8d236a29018a3482bf2389ddaa4fbfda85aa2a99` | **Candidate until the next row is ready, not flashed.** |
| 2026-12-31 | `data/builds/raw-edit-colors-4.json`, label 2027.04.06: raw-edit-colors-3, and one step of a color no longer takes away half of what a neighbor of the opposite sign does | Standard `6e765a19aef2bf5b817fad25c966d9a1ec22258bc4b19258027510ca8bab458f`; Disable IBIS `5857fc52cdc951471e32101979d256968e2cf0fcc6cf29dfc5bd5a53a142aa92` | **Flash started 2026-12-31 03:36 UTC** from the Raspberry Pi, over next-release-3, Disable IBIS image. Result: flashed 2026-12-31 03:36 UTC, update ended, all settings back, the loaded look pack (8 film simulations, 4 Olympus filters) unchanged. |

`raw-edit-colors-2` to `-4` also have `natural-regions`, so a film simulation of a look pack can keep the color regions of Natural.

The emulator results are in section 6 and the camera cases in section 4 of
[the notes](../../experiments/2026-12-30-raw-edit-colors/NOTES.md).
