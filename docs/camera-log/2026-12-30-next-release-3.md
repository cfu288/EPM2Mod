# 2026-12-30: next-release-3, playback over USB with the right list of photos

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-30 | `data/builds/next-release-3.json`, label 2027.04.01: next-release-2 with `playback-cable-2` in place of `playback-cable`, and with `next-release-3-log` | Standard `d6476d2bebc78276e9223ae969eda567dee4198eb4c6a133c9ccbbb5dfe4a4e9`; Disable IBIS `ae2058c28932123bbb1b82a76be0bc490bdb65b327bb862d349b3e5cba73714f` | Disable IBIS written over USB in MTP about 01:50 UTC on 2026-12-31. Its start and its camera cases are not recorded yet. |

On next-release-2 the camera kept a photo in its list after the computer had deleted it over USB. In this build the camera reads
the card again, with Olympus's own functions, before playback or a menu opens. While a photo or a menu shows, the computer cannot
delete a file: the camera answers that it is busy ([plan](../../gen/playback-cable/PLAN.md)). The Debug Log has two new events,
`photo_list` and `delete_refused`.

The other features are the same specs as in [next-release-2](2026-12-30-next-release-2.md).
