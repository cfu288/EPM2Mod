# 2026-12-30: next-release-3, playback over USB with the right list of photos

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|
| 2026-12-30 | `data/builds/next-release-3.json`, label 2027.04.01: next-release-2 with `playback-cable-2` in place of `playback-cable`, and with `next-release-3-log` | Standard `d6476d2bebc78276e9223ae969eda567dee4198eb4c6a133c9ccbbb5dfe4a4e9`; Disable IBIS `ae2058c28932123bbb1b82a76be0bc490bdb65b327bb862d349b3e5cba73714f` | Disable IBIS written over USB in MTP about 01:50 UTC on 2026-12-31. All 26 camera cases that were due passed. One needed a repeat because of a fault in the test (below). |

On next-release-2 the camera kept a photo in its list after the computer had deleted it over USB. In this build the camera reads
the card again, with Olympus's own functions, before playback or a menu opens. While a photo or a menu shows, the computer cannot
delete a file: the camera answers that it is busy ([plan](../../gen/playback-cable/PLAN.md)). The Debug Log has two new events,
`photo_list` and `delete_refused`.

The other features are the same specs as in [next-release-2](2026-12-30-next-release-2.md).

## The camera run

The Pi drove the camera over MTP on 2026-12-31, from 02:11 to 03:09 UTC, in two parts:

- The first part was stopped on purpose, because `--due` had chosen 121 cases and not the 26 that were due. The 21 cases that ran
  passed, and `erase_after_a_delete` did not run: photos that an earlier case had removed were still in the camera's list.
- The second part ran 23 cases, and 22 passed.

`erase_after_a_delete` failed. A repeat by hand with screenshots showed what happened: the camera asked before it erased, the
photo went, and its count fell from 51 to 50. The erased photo stayed in the list that the computer reads, also over a new
connection, and was gone after a restart over USB. The case now restarts the camera before it compares the files.
It passed at 03:30 UTC: the photo that was erased and the photo that the computer had deleted were gone, and every other file was as before.
