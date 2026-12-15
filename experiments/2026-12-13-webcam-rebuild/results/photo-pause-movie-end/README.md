# Does ending a writes-off recording carry the photo pause's extra second? (2026-12-15, Linux, no webcam session)

This run times a webcam session's photo path without the stream (task 012). The camera ran webcam-7-pin-hole-wb (label
2027.02.15), in RAW+JPEG, on mains, over the Linux MTP link. The script is `savetime.py`: in `still` mode it takes a
photo in live view, and in `movie` mode a writes-off recording runs 5 s, the photo ends it, the movie key leaves the
shot screen, and the movie key starts the next recording. Times are seconds from the last shutter release.

## (a) still

| Shot | idle | gui_back |
|---|---|---|
| 1 | 1.50 | 0.19 |
| 2 | 1.26 | 0.20 |
| 3 | 1.11 | 0.18 |
| median | 1.26 | 0.19 |

## (b) movie

| Shot | idle | leave | live | mov_ready | release | mov6 | frame | wait = live - leave - 0.5 | first = frame - release |
|---|---|---|---|---|---|---|---|---|---|
| 1 | none | 0.044 | 2.602 | 0.836 | 3.232 | 3.476 | 5.366 | 2.06 | 2.13 |
| 2 | none | 0.047 | 2.653 | 0.865 | 3.257 | 3.499 | 5.431 | 2.11 | 2.17 |
| 3 | none | 0.048 | 2.740 | 0.874 | 3.311 | 3.465 | 5.485 | 2.19 | 2.17 |
| median | | | | | | | | 2.11 | 2.17 |

For comparison, inside a webcam session on the Mac: "wait for live view" T3 1.65 s, webcam-5/6 2.27-2.47 s; "start key
release to the first frame" T3 0.37 s, webcam-5/6 0.65-0.82 s (../webcam-5-photo-pause/, ../webcam-6-photo-pause/).

## Verdict

By the task's rule, reproduced: `wait` is 2.11 s (at least 2.1) and `first` is 2.17 s (at least 0.55). The step that
carries it cannot be named from this run:

- `idle` has no value in movie mode. The card-writing flag never read 1 after the photo (every state reads `/0/`),
  but each photo was saved (3 ORF+JPEG pairs on the card). So `save_gap` and `restart` cannot be computed. MOV_TASK
  was ready (`mov_ready`) 0.84-0.87 s after the release, before live view came back at 2.60-2.74 s.
- `first` (2.13-2.17 s) is about 3 times the webcam session's 0.65-0.82 s, so this mark may not measure the same
  step as the session's first frame (unknown). To check offline: what `frame` marks in `savetime.py`'s movie mode.
- The still save took 1.11-1.50 s (median 1.26 s), shorter than task 011's 1.74-1.87 s on the same build and card
  less than an hour earlier.

Other notes:

- Each writes-off recording left an empty (0-byte) MOV file on the card (4 files).
- The script's fake-camera check had 1 of its 3 tests failing on 2026-12-15 (`test_still_mode_still_prints_task_011s_line`):
  the fake's idle printed as 7.17e-05, which the test's `[\d.]+` does not match. This does not affect the camera.
- Clean-up: the 6 photos (12 files) and the 4 MOV files were deleted. The card's list equals the list before the run
  (54 files), and Rec View (setting 19) reads 0 as before.

Raw logs: `.local/save-time/` on the machine that ran them (A12.log, B12.log, card-012.txt, deleted-012.txt), not
committed.
