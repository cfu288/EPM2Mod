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

## 012c: the marks fixed, and a stop-first run (2026-12-15, Linux)

Same camera, build (label 2027.02.15), card and settings as 012. Two changes in `savetime.py`: movie mode has no
`idle` mark, and `frame` keys on the recorder's frame count (FRAMES 0xA05B1D7C) instead of `MovieRecorder._entries`.
A new `stopfirst` mode stops the recording with the movie key, then takes the photo in live view, then starts the
next recording. Its times are seconds from the stop press's release. The fake-camera check passed (5 of 5).

### (a) still

| Shot | idle | gui_back |
|---|---|---|
| 1 | 1.30 | 0.22 |
| 2 | 1.17 | 0.19 |
| 3 | 1.24 | 0.20 |
| median | 1.24 | 0.20 |

### (b) movie

| Shot | leave | mov_ready | live | release | mov6 | frame | wait = live - leave - 0.5 | first = frame - release |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.057 | 0.952 | 2.825 | 3.406 | 3.631 | 3.631 | 2.27 | 0.23 |
| 2 | 0.051 | 0.908 | 2.807 | 3.384 | 3.581 | 3.581 | 2.26 | 0.20 |
| 3 | 0.050 | 0.926 | 2.807 | 3.383 | 3.551 | 3.551 | 2.26 | 0.17 |
| median | | | | | | | 2.26 | 0.20 |

### (c) stopfirst

| Shot | mov_ready (end) | live | shot | idle | gui_back | release | mov6 | frame | save = idle - shot | end + save | first_s = frame - release |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.353 | 0.757 | 1.665 | 3.210 | 1.931 | 3.796 | 3.953 | 3.953 | 1.55 | 1.90 | 0.16 |
| 2 | 0.565 | 0.904 | 1.850 | 3.310 | 2.179 | 3.903 | 4.065 | 4.065 | 1.46 | 2.03 | 0.16 |
| 3 | 0.592 | 0.988 | 1.924 | 3.564 | 2.168 | 4.169 | 4.269 | 4.269 | 1.64 | 2.23 | 0.10 |
| median | 0.57 | | | | | | | | 1.55 | 2.03 | 0.16 |

### Verdict

- **The photo waits for the movie's end.** `wait` (median 2.26 s) exceeds `end + save` by 0.15 s (from the medians,
  0.57 + 1.55 = 2.11 s) or 0.23 s (from the median of the per-shot sums, 2.03 s). Both are within the task's 0.3 s.
- **First frame: at most 0.45 s.** `first` is 0.17-0.23 s (median 0.20 s) after a photo, and `first_s` is 0.10-0.16 s
  (median 0.16 s) after the movie key. On this build the camera starts the next recording at least as fast as T3's
  0.37 s.

Other notes:

- `frame` equals `mov6` in all 6 restarts: the frame count changed by the first poll that saw MOV_TASK recording. So
  `first` is bounded by the 0.02 s poll after `mov6`, not by the frame count (verified from the logs).
- When the photo ends the recording (movie mode), MOV_TASK is ready 0.91-0.95 s after the shutter release. When the
  movie key ends it (stopfirst), MOV_TASK is ready 0.35-0.59 s after the key's release.
- In stopfirst the card-writing flag reads 1 for the photo, as in still mode. The save took 1.46-1.64 s there, against
  1.17-1.30 s in still mode a few minutes earlier (cause unknown).
- Clean-up: 26 files deleted (9 ORF+JPEG pairs, 8 empty MOV files). The card's list equals `card-012c.txt` (54 files)
  and Rec View (setting 19) reads 0 as before.

Raw logs: `.local/save-time/` (A12c.log, B12c.log, C12c.log, card-012c.txt, deleted-012c.txt), not committed.
