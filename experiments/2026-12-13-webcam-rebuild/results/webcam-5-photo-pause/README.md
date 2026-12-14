# The photo pause on webcam-5, step by step (2026-12-14, 07:1x UTC)

This is the A/B partner of `../webcam-6-photo-pause/`. It uses the same camera, card, checkout (ee38493b) and
driver (`../webcam-6-photo-pause/wcsteps.py`, run with `--seconds 90 --tether DIR --shoot 3`). The build is
webcam-5 Disable IBIS (label 2027.02.07), flashed back over USB the same night. Times are in seconds.

| Step | Photo 1 | Photo 2 | Photo 3 | webcam-6 (3 photos) | T3 |
|---|---|---|---|---|---|
| Shutter key levels | 0.85 | 0.88 | 0.87 | 0.85-0.90 | 0.75 |
| Card idle read, leave the shot screen | 0.62 | 0.62 | 0.61 | 0.61-0.62 | 0.73 |
| Wait for live view (the camera's save) | 2.41 | 2.38 | 2.39 | 2.27-2.47 | 1.65 |
| Start key (0.5 s hold) | 0.58 | 0.57 | 0.59 | 0.55-0.58 | (in 0.95) |
| Start key release to the first frame | 0.65 | 0.68 | 0.70 | 0.67-0.82 | 0.37 |
| Pause | 5.14 | 5.13 | 5.20 | 5.07-5.32 | 4.08 |

webcam-5 and webcam-6 give the same steps, so the change from webcam-5 to webcam-6 does not cause the longer
pause (V camera, 3 photos each). Both builds now take longer than T3 (2026-12-13, at 47493d75) in the same two
steps: the camera's save and the first frame. With card writes on, the first frame was back at 0.38 s
(`../webcam-6-writes-on/`), so the muxer gates cost that step on both builds. What made the save step longer since
T3 is not known. Candidates are the card (it holds more files now), the camera's state and the build T3 ran.

Every setting was written back. W13 FAIL (limit 5.0 s). The 6 photo files stay on the card (PC130014, PC130016,
PC130018). Wear: 1 session of about 90 s, 3 shutter presses. Raw logs: `out/webcam-5-photo-pause/` (not in git).
