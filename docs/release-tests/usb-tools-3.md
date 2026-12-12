# Camera test plan for USB live view, stage 1 (usb-tools-3)

Build: `usb-tools-3` (Disable IBIS variant), sha256 `f3f1a900ffa7adb35356566e9c521337aad29400782f9bef0f6e6865a2b6def0`.
The standard image has sha256 `05ed9f99df52ebe5e900410bc37ebee0c75a9ec6edebd8f287306e6a33e3900d`.

This plan was written before the camera run and covers every criterion in
[usb-live-view-criteria.md](../dev/usb-live-view-criteria.md). A script determines each verdict:
[stage1check.py](../../experiments/2026-12-11-usb-live-view/scripts/stage1check.py) runs the production command
`epm2mod camera live`, reads its report, the camera's settings snapshots, and the card, and prints PASS or FAIL for
each criterion. The host computer runs Linux with the camera connected over USB (Storage mode requires no root on
Linux).

The only manual steps for the owner are flashing the card, plugging and unplugging the cable, turning the camera on,
swapping the battery for the dummy battery, removing the card for one start test, and for D3 pulling the battery once and
recording 10 s with the movie button twice. Before run 1, position the camera
so it films this computer's screen.

| Criterion | Run | Success | Deterministic |
|---|---|---|---|
| Q1 | 1 | Frames are 1920 x 1080 at 29.5 fps or higher, with fewer than 1 % of encoder-numbered frames missing (`Report.summary`: `dropped_share`) | yes |
| L1 | 1 | Across at least 20 screen changes on `/latency`, the median delay from screen change to served frame, plus one frame time, is 0.3 s or less | yes |
| D1 | 1, 2 | No existing files are lost from the card, the only new files are 0-byte MOV files and photos, and free space drops by no more than the photo sizes plus one cluster per new file. Running `camera diff` on the before and after snapshots shows only battery and counter changes | yes |
| D2 | 1 | Triggering a photo from the computer adds exactly one JPEG | yes |
| C1 | 1 | White balance 1 and exposure compensation 170 (+0.7 EV) are sent through the page's endpoints and read back unchanged; focus and photo endpoints respond; the original values are restored | yes |
| F1 | 1, 2 | After Ctrl-C, the log records the stop press with its time of day and "recording stopped". After unplugging the cable, the command reports the loss, resumes streaming once reconnected, and leaves the card matching D1 | yes |
| F2 | 3 | With no card inserted, `camera live` exits with status 6 and a single-line error (no card). With USB Mode set to Auto and nothing chosen on the camera's USB screen, it prints a single-line error (wrong USB mode). Low battery, firmware lacking the operations, and macOS without root are covered by unit tests (`StartTests`, `OpenTests`) rather than on the camera | yes |
| D3 | 2b, 2c | After a session ends without CloseSession (cable pulled), a movie recorded by hand with no computer attached has data: its MOV is larger than 1 MB. The same after a battery pull | yes (the card listing) |
| R1 | 4 | Running on the dummy battery for 62 minutes produces at least 3600 s of frames, no gap longer than 2 s, and at least 2 recording restarts (the limit was 47850 frames, about 26.6 minutes, on usb-tools-2) | yes |
| MTP | 6 | On macOS with the camera in USB mode MTP and the agent installed, as the normal user: 0x9487 live answers 0x2001; Q1 and R1 as above over 2 minutes; C1's shell lines answer; the photo adds one JPEG and the new MOVs have 0 bytes in the card's PTP object list; the stop press is logged | yes |
| S2 | 5 | OBS on Linux displays `http://127.0.0.1:8484/` as a Browser source and `http://127.0.0.1:8484/stream.mjpg` as a Media Source | the owner checks OBS's preview |

## Emulator check

`epm2mod build make usb-tools-3` passes the free-space check, `boot-test`, and `update-path-test`, both with and
without `--disable-ibis`. `emulator/hookcheck.py` also passes. The boot-lab script `writeslab.mjs` passes all 19 checks
([WRITES-OFF.md](../../experiments/2026-12-11-usb-live-view/WRITES-OFF.md)):

- the switch reads 0 after a start, also when it was set before the start's overlay copy
- live sets and clears the switch
- the movie writer skips the card only when the switch is on and a session is open
- CloseSession and TPC_OFF clear the switch

The lab has no encoder, so it cannot record. Every criterion above needs the camera.

## Commands

Flash (owner, Mac): `epm2flash usb-tools-3-no-stabilizer f3f1a900ffa7adb35356566e9c521337aad29400782f9bef0f6e6865a2b6def0`.
To revert: `epm2flash myset-panel-14-no-stabilizer ee02e44f04effa4b0d2a8d86e04f5ca87881cf9988a960ecc92be02d8a66d28e` (the pinned build).

Run the following on this computer from the repository root after `uv sync --extra usb`. Each run expects the camera
to be powered on, set to USB mode Storage, and have a card inserted.

```sh
S=experiments/2026-12-11-usb-live-view/scripts/stage1check.py
uv run python $S session OUT/run1 12     # 1: Q1, L1, D1, D2, C1, F1 (Ctrl-C)
uv run python $S unplug OUT/run2 4       # 2: F1 (pull the cable when it says so, plug it back 10 s later)
uv run python $S handmovie OUT/run2b     # 2b: D3, right after run 2 with the cable out: record 10 s by hand, then plug in
uv run python $S handmovie OUT/run2c battery   # 2c: D3 after a battery pull: session, pull the battery, power on, record 10 s by hand, plug in
uv run python $S start OUT/run3          # 3: F2, card out; again with USB Mode Auto
uv run python $S hour OUT/run4 62        # 4: R1, on the dummy battery
uv run epm2mod camera live               # 5: S2, add both URLs in OBS
uv run python $S mtp OUT/run6 2          # 6: macOS, USB mode MTP, no root: live op, Q1, R1, C1, D1, D2, F1
```

`OUT` is a directory outside the repository. Each run prints its verdicts and writes its log, report, and snapshots
there.

To switch USB Mode to Auto for run 3 and back to Storage afterward, use the recipe in
[recipes.md](../dev/recipes.md) (setting 82: 255 Auto, 0 Storage).

## Result

Not run yet.
