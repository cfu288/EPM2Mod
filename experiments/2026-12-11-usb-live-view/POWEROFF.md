# Powering off the camera over USB like the ON/OFF button (2026-12-12)

Goal (owner): perform a clean power-off from the computer so settings are saved to flash and card writes finish. Cutting power (dummy battery) remains the emergency fallback. Nothing here has been tested on a camera. Labels: **V** verified from code or a named lab run, **I** inferred, **U** unknown.

## Findings

| Question | Finding | Label |
|---|---|---|
| The ON/OFF button | Pressing the lab's button (`e101keys` POWER, port 0) posts two application events for key code 12: 0x0201000C, followed 120 ms later by 0x0200000C. The stock power-off sequence then runs: column copy 0x7E706B75 executes twice (0.19 s and 0.37 s after the press), and the GUI state becomes 0x2001. On the next startup, setting 22's flash-bank column 3 has changed from `1,1,0` to `1,1,1`. | V lab (`results/pwrlab-button.json`) |
| `app evstat 200000c`, `app evstat 201000c` | Works in either order with the same result: two column copies, GUI state 0x2001, and column 3 updated on the next startup. This is the path used by `power_off()`. | V lab (`results/pwrlab-evstat_*.json`) |
| `ui key skey 12 0/1` | No effect: no column copy runs, and the GUI stays at 0x5100. | V lab (`results/pwrlab-skey.json`) |
| `pwr off` | The shell never responds, no column copy runs, and column 3 is unchanged on the next startup: it halts the camera without saving settings. | V lab (`results/pwrlab-pwroff.json`) |
| `sdk api A02` | Powers off the camera (per SDK notes, the shell never responded), though its internal code path has not been inspected. | I (2026-12-07-sdk-api NOTES §4) |
| Flash write, card close, and USB detach during power-off | Not modeled by the lab: its flash stand-in keeps the RAM banks and restores them on the next startup (`e101.mjs` S-BANKRESTORE: "the power-off sequence does not finish here"). | U |
| Cable connected, on the USB screen (GUI 0x6003) | Both events are ignored; no column copy runs. | V lab (`results/pwrlab-cable-evstat.json`) |
| Cable connected, in a live session (GUI 0x5300) | Cannot be reached in the lab because there is no USB link. | U: to be settled by the camera probe |
| Waking the camera back up | Not possible via a USB command, since a powered-off camera does not respond. Starting via the cable works: plugging the cable into a powered-off camera turned it on (armed-start, camera 2026-12-08). Wake options are unplugging and re-plugging the cable, pressing the ON/OFF button, or cycling the battery. | V camera (start from the cable); I (nothing over USB) |

## The recipe

`camrecipes.power_off(cam)` (feat/camera-api) refuses to run while a movie is recording (MOV_TASK state 6) or while the card is being written (`sdk api F20 2`, up to 30 s). Otherwise, it sends `app evstat 200000c`, waits 0.12 s, and sends `app evstat 201000c`. The allowlist now includes key 12 (ON/OFF) in `keys`, so both commands pass the guard.

## The camera probe

Run `scripts/pwroff.py off OUT`, turn the camera back on manually, and then run `scripts/pwroff.py check OUT` (macOS, MTP, using the camera agent). `off` switches Exposure compensation (setting 2) between its two allowed values, reads its table row, powers off the camera with `power_off()`, and verifies that the camera disconnects from USB within 20 s. `check` reads the row again, confirms that one of the two flash-bank columns holds the new value, and restores the previous value.
