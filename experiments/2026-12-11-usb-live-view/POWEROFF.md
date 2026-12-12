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

## The SDK shutdown, `sdk api A02` (later the same day)

Camera 2026-12-12 (usb-tools-6, MTP, a live session): the two `app evstat` events did nothing (the camera answered
20.5 s later), and the owner found the ON/OFF button does nothing with the cable in either. So the connected route is
the SDK's shutdown.

| Case | Result | Label |
|---|---|---|
| The handler | `sdk api A02` = `shutDown`, 0x7E9A1752 (sdk table 0x7EBF8180, entry 1): with fewer than two arguments it prints `usage: sdk api A02 mode reason` (mode 1 NORMAL, 2 EMERGENCY; reason 1 BUTTON, 2 DAMAGE, 3 USB, 4 DEEP_SLEEP, 5 NOBATTERY, 6 FORCE, 7 INTERVAL_SHOOTING) and does nothing; else it calls CameraCommon's method +4 (the object from 0x7E99D2DD) | V code, V lab, V camera (the usage) |
| No cable: `1 1`, `1 3`, `1 6`, `2 3` | All four: the column copy 0x7E706B75 twice (0.04 and 0.22 s after the line), the shell gives no answer again, setting 22's column 3 changed at the next start; `1 6` also reached the flash write stand-in 0x7E451B69 0.32 s after the line | V lab (`results/pwrlab-sh_sdk_api_A02_*.json`) |
| On the USB screen (GUI 0x6003): `1 1`, `1 3`, `2 3` | `CameraCommon::shutDown, -268435455` (0xF0000001) `API_ERROR_FAIL`: nothing happens, the shell answers | V lab (`results/pwrlab-cable-sh_sdk_api_A02_*.json`) |
| On the USB screen: `1 6` (normal, FORCE) | The column copy twice and a flash write, no answer, column 3 changed at the next start | V lab |
| In a live session (GUI 0x5300): `1 3` | `CameraCommon::shutDown, -268435455` `API_ERROR_FAIL`, the camera stayed on (usb-tools-6, MTP, after live 0x101, sent once by the owner) | V camera 2026-12-12 |
| In a live session: `1 6` | `pwroff.py off` (pwr2): no answer; the camera left USB after 15.1 s, came back on USB at once (product 0x012F) and then answered nothing, while the owner saw it still powered | V camera 2026-12-12 |
| Why | The shutdown 0x7E539EA4 ends in 0x7E45D390 on both its paths: it writes the power controller's off command (0x98E00044 = 0x19721030, 0x98E000A4 = 0x20041001) and then spins for ever. The code does not skip the write; with the USB plug in (a wake source, bit 31 of 0x98E00064 per the plug-detect notes) the controller keeps the power on, so the camera is left spinning, half shut down | V code (the write and the spin); I (the controller keeps power while the plug is in) |
| The card close, USB detach | Not modelled by the lab | U |
| Olympus PC software | Not researched here | U |

## The recipe

`camrecipes.power_off(cam)` (feat/camera-api) now refuses: a camera connected over USB cannot be switched off by
command. Unplug the USB cable (or switch the rig's detect-line relay off): the camera then switches off by itself.
`sdk api A02` is on the never-send list again, every mode and reason.

## The camera probe

`scripts/pwroff.py off OUT`, then switch the camera on by hand, then `scripts/pwroff.py check OUT` (macOS, MTP, the
camera agent). `off` keeps Exposure compensation (setting 2) when its stored value is in neither flash-bank column
(the camera now: 170 stored, 0 in the banks), else changes it; reads its row; sends `power_off()`; and checks that the
camera leaves USB within 20 s. `check` reads the row again: one of the two flash-bank columns must hold the value;
then it writes the old value back.
