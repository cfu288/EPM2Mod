# The photo pause on webcam-6, step by step (2026-12-14, 05:1x UTC)

Build webcam-6 Disable IBIS (label 2027.02.07 → 2027.02.09 flashed the same day), checkout ee38493b. Run:
`wcsteps.py --seconds 90 --tether DIR --shoot 3 --report FILE` (`camera webcam` with each photo step timed; STEP
lines in `webcam-3-photos.log`). Seconds; T3 is the first photo of 2026-12-13 (DESIGN.md section 9, webcam-5's
predecessor at 47493d75).

| Step | Photo 1 | Photo 2 | Photo 3 | T3 |
|---|---|---|---|---|
| Shutter key levels (request to last release) | 0.85 | 0.90 | 0.89 | 0.75 |
| Card idle read, movie key to leave the shot screen (0.5 s hold) | 0.62 | 0.61 | 0.61 | 0.73 |
| Wait for live view (the camera's save) | 2.27 | 2.47 | 2.38 | 1.65 |
| Start key (0.5 s hold) and the first new frame | 1.30 | 1.25 | 1.40 | 0.95 |
| of which: start key release to the first frame | 0.70 | 0.67 | 0.82 | 0.37 |
| Pause (request to first frame) | 5.07 | 5.25 | 5.32 | 4.08 |

The steps that grew are camera time: the wait for live view after the shot screen (+0.6 to +0.8 s) and the first
frame after the start key (+0.3 to +0.45 s). The host steps did not grow. The live-view wait after `live 1`
(ee38493b) runs only at the session start (0.24 s here), not in a photo. Whether webcam-6 or the card causes the
growth: U. The smallest probe: the same run on webcam-5 (a reflash) or on another card.
Wear: 1 session of 91 s, 3 shutter presses. Every setting was written back; W13 FAIL (limit 5.0 s).
