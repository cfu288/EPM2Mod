# The photo pause on webcam-6 with card writes on (2026-12-14, 05:2x UTC)

This probe tells the muxer gates apart from the rest of the build without a flash, because the gates act only while
card writes are off. Build webcam-6 Disable IBIS (label 2027.02.09), checkout ee38493b. `wcsteps-writes-on.py`
runs `camera webcam` with `live 1` in place of `live 0x101`, so the stream records to the card, and it times each
photo step. Seconds. The writes-off columns come from `../webcam-6-photo-pause/` and T3 from DESIGN.md section 9.

| Step | Writes on, photo 1 | Writes on, photo 2 | Writes off (3 photos) | T3 |
|---|---|---|---|---|
| Shutter key levels | 0.88 | 0.86 | 0.85-0.90 | 0.75 |
| Card idle read, leave the shot screen | 0.60 | 0.61 | 0.61-0.62 | 0.73 |
| Wait for live view (the camera's save) | 2.71 | 2.98 | 2.27-2.47 | 1.65 |
| Start key (0.5 s hold) | 0.57 | 0.59 | 0.55-0.58 | (in 0.95) |
| Start key release to the first frame | 0.38 | not reached | 0.67-0.82 | 0.37 |
| Pause | 5.50 | not reached | 5.07-5.32 | 4.08 |

Photo 2's stream did not come back before the 35 s session ended.

- With card writes on, the first frame after the start key is back at T3's 0.37 s. The gates cost about
  0.3-0.45 s there (V camera, 1 photo).
- The wait for live view grows with card writes on, because the camera also writes the movie, so this probe does
  not settle that step. Its growth from T3's 1.65 s is in the build or the camera: U. The smallest probe is the
  writes-off run on webcam-5 (a reflash).
- With card writes on, `camera webcam --tether` cannot take photos. objsync answers 0x2019 while the card writes
  (the usb-tools-7 guard), and the tether stops after 10 tries (`out/webcam-6-writes-on/webcam-tether-refused.log`).
  This probe asks for the photos through the stream's own request instead.

The card holds what it held before. The new movies and both photos (PC130012 to PC130017) were deleted. The six
empty MOV files of earlier sessions were deleted by the session start, as designed. Wear: 2 sessions (30 s and
35 s, about 60 s of card writes), 2 shutter presses, 4 restarts for the card checks in Storage. Raw logs:
`out/webcam-6-writes-on/` (not in git).
