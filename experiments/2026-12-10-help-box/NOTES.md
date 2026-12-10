# The help box of Mysets for iAUTO on the camera (2026-12-10)

Two camera runs dumped Custom Menu B with the cursor resting on Mysets for iAUTO and showed no help box: the
myset-panel-6 run at 3.5 s, release run 1 at 10 s (both dump pages, `build/fw-test/release-test/run1/EPM2S6A.BIN`,
local). The emulator shows the box after 1 to 5 s.

## Cause: the camera's menu help is switched off (V)

- **Setting 433 is the menu help.** In the emulator from the release lab state (P mode, English), the B list with the
  cursor on our row shows the box; INFO closes it, and after that no row shows a box, ours or the stock row Lock
  (`play.mjs` screenshots). The full settings table read before and after INFO (`app tool getmodeinfo`) differs in
  one setting only: 433, `1,1,...` to `0,0,...`.
- **The owner's camera has 433 = 0.** Every camera table of the release runs (arm and after logs of runs 1 to 4c)
  reads `@D433,0,0,1,1,0`. The stock default is 1 (the emulator's state). So someone pressed INFO with a help box
  open at some time; that is stock behaviour and stores the choice.
- **Nothing differs in the runner's records.** During the 10 s wait the camera and the emulator log no record at all,
  so no key or event reset a timer on the camera (V).
- So the firmware is not at fault, and the help sentence (text 1512) has not been shown false: the box was never
  allowed to open on this camera.

## Proof for the camera: `scripts/help-box.src` (no flash)

On the current build (iso-low-6): expect 433 == 0 at the start (camera only), set 433 to 1, rest 6 s on our row
(stop 1, HLP), rest 6 s on the stock row Lock as a control (stop 2), leave the menu, set 433 back to 0. 237 B. The
emulator check passes from the three starts; the lab dumps show both boxes ("Show saved Mysets on the mode screen in
place of iAUTO." and Lock's stock text). `data/cam/allow.json` allows 433 values 0 and 1 with this evidence.

Reading: stop 1 with the box and the sentence = HLP proven; stop 1 without a box but stop 2 with one = a fault of
our row; neither box = something else still holds the help off.
