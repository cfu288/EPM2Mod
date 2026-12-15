# Does the card's fill change the photo save time? (2026-12-15, Linux, no webcam session)

This run tests whether the fuller card of T3 explains its shorter save. It timed 3 still photos at each card state
over the Linux MTP link: release to the card-writing flag reading 0 (`idle`), and release to the GUI back in live view
(`gui_back`). The camera ran webcam-7-pin-hole-wb (label 2027.02.15: webcam-7 with card-looks-11), in RAW+JPEG, on
mains. The script is `savetime.py` (task 011); it sends `live 0x101` first and uses `camrecipes.take_photo`.

| Card | Files in DCIM | idle (s), 3 photos | idle median | gui_back median |
|---|---|---|---|---|
| A, as found | 46 (432 MB used) | 1.86, 1.74, 1.73 | 1.74 | 0.21 |
| B, filled to T3's count | 158 (1.3 GB used; 53 copies of one ORF+JPEG pair) | 1.87, 1.68, 1.91 | 1.87 | 0.21 |

For comparison, the camera's save step inside a webcam session ("wait for live view"): T3 1.65 s, webcam-5 and
webcam-6 2.27-2.47 s (../webcam-5-photo-pause/, ../webcam-6-photo-pause/). These are a different measure (inside a
webcam session, timed by the Mac), so only A against B is a like-for-like comparison.

Verdict: no card effect. B is 0.13 s slower than A, not faster, and within the 0.2 s bound, so the A' rerun was not
needed. The number of files on the card does not explain T3's shorter save. By the task's plan, the next probe is run A
on another card (its write speed after a format).

Notes:

- Card A held 46 files, not 3-15 as planned, because the e2e runs of 2026-12-14 added photos.
- On card B the camera numbered its next photos PC140054-56, after the highest number in the folder (the copies'
  PA010053), not after PC140018.
- Clean-up: the 106 copies and the 6 photos were deleted, and the card's file list equals card A's again (46 files,
  EPM2LOOK.BIN unchanged).

Raw logs and card lists: `.local/save-time/` on the machine that ran them (A.log, B.log, card-A.txt, card-B.txt,
deleted.txt), not committed.
