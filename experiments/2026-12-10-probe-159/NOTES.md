# Probe: which step of the release test sets settings 159 and 681 to 0

The release runs of 2026-12-09 and run 1 of iso-low-7 changed setting 159 from 1,1,1 to 0,0,0 and setting 681 from 1
to 0 in its first value. Neither is a setting the scripts write.

## Method

`probe-159` walked release-1 to its stop 6. `probe-159b` was release-1 without its screen dumps, with `get 159` and
`get 681` at the end of every step (criteria PRE and END; the result is in the get records that `script read` prints).
Both ran by the card runner on the camera with myset-panel-10. The two sources are in git at commit c0b0f007.

## Result (camera, 2026-12-10)

PRE and END pass. Setting 159 is 0 while an ART Myset (Myset1, Myset3) is loaded and back to 1 after. Settings 159
and 681 both go to 0 at the step "Load Looks, then ART BKT On" and stay 0. The camera sets them with the ART settings,
not the Myset code. Which of the two actions sets them is not separated. The release test now declares both
(`tools/release-test/expected.json`).
