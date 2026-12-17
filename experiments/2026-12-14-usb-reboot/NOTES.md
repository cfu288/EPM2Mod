# Restarting with the cable connected to switch USB class without replugging: probe (2026-12-14)

Goal: switch the camera between USB mode Storage and MTP without unplugging the cable, so scripts can run hands-free.
Approach: write USB Mode (setting 82), then restart the camera with the stock command `file reboot`. When the camera starts with the cable connected, it connects in the USB class stored in setting 82 (V camera 2026-12-13: 82 = 4 produced MTP 0x012F on the next plug-in). No flash required. Labels: V verified, I inferred, U unknown.

## What is known

| Question | Answer | Label |
|---|---|---|
| What `file reboot` does | 0x7E5C206E prints `reboot ... `, sets the watchdog to 1 s, and spins; the watchdog task kicks every 3 s, so the kick arrives too late | V code, V lab 2026-12-08 (build/hands-free/PLAN.md section A) |
| Does the watchdog reset the chip? | Its NMI handler 0x7E463CD9 prints `WATCHDOG_TIMEROVER` and spins. A second stage that resets the chip has not been traced | U |
| Does setting 82 survive the restart? | The stored value is saved to flash on power-off, a mode change, or a Myset save. A watchdog restart skips that save | U (I: it may be lost) |
| Can the lab show it? | No: the lab has no watchdog and no USB host | V |

## The probe (this host, Linux: Storage needs no root here)

Prerequisites: the owner's agreement, because a failed reset causes a hang (AGENTS.md rule 5). Use any build with the shell over USB (webcam-5). The camera must be in USB mode Storage, with the card idle, no recording in progress, and the card's disk unmounted. The Disable IBIS variant does not affect this path.

1. `cd /path/to/epm2-tools/.worktrees/usb-reboot && uv sync --extra usb`
2. In one shell: `experiments/2026-12-14-usb-reboot/watch.sh 40 | tee experiments/2026-12-14-usb-reboot/results/watch-1.txt`
3. In a second shell: `uv run epm2mod camera run experiments/2026-12-14-usb-reboot/reboot.cam --out experiments/2026-12-14-usb-reboot/results/reboot-1.log`
   This run turns Debug Log On, sets USB Mode to MTP (and reads it back), then sends `file reboot`. It ends with "did not answer", which is expected.

| What watch.sh shows within 20 s of `file reboot` | Meaning | Next |
|---|---|---|
| `none`, then `012f` | The restart works and setting 82 survived: the USB class switched without replugging | Run it 20 times in both directions (below) |
| `none`, then `012e` | The restart works, but setting 82 was not saved | Find a save path that runs before the restart (a mode change or Myset save path); otherwise use the vendor op fallback |
| `none` and nothing else for 40 s | The restart powered the camera off, or it hung off USB | Owner: unplug and plug back in. If the screen stays dark, remove and reinsert the battery |
| `012e` the whole time, no response | No reset occurred: the camera is spinning | Owner: unplug; if it does not turn off, remove and reinsert the battery |

The Debug Log on the card records a new session for each real restart (read it with `epm2mod log decode EPM2LOG.BIN` after the run).

## If it passes: switching both ways 20 times

Pass criteria: each switch changes `idProduct` from 302 (0x012E) to 303 (0x012F) or back within 10 s with the cable left connected, 20 times in a row; after each switch, the camera responds to a shell command in the new class; a snapshot (`epm2mod camera snapshot`) taken before and after the 20 switches differs only in settings 82 and 447 (Debug Log); and the Debug Log has one new session per switch.

- Storage to MTP: this host, or the Mac using the root helper (the Storage shell requires root on macOS).
- MTP to Storage: the Mac without root (using the MTP shell, `macptp`). This half requires `epm2mod camera usb-switch`, which will not be written until the probe passes.

## Pairs with

SELF-FLASH.md (branch feat/usb-live-view): the stock USB update ops run in Storage without holding OK. With a restart that comes back in Storage, flashing and starting the next test require no hands, apart from unplugging after the result screen (which waits for the power switch).

## Fallback

If no real restart occurs, the next step is the vendor op from HANDS-FREE.md probe A (End_Communication followed by Start_Communication for the other class, on a free op code; 0x948A is `nolimit`). That requires a build and a flash.

## Results (2026-12-14)

- Camera run 1 (results/camera-run-1.md): `file reboot` restarted the camera with the cable in. It left USB at 6 s
  and came back at 8 s as Storage, with no hang (V camera). Setting 82 read 0 afterward, because the restart skips
  the power-off save (V camera).
- The save: setting 82 is prm tag 0x8951 in the MODE bank (`prm getdevice 8951` = 7). `prm psave 8` (bit 3, the
  MODE bank) erases and writes that bank to flash 0x400C0000 (V lab). In a second lab boot from flash alone, 82
  read 255 without the save and 4 with it (`out/lab-psave-2026-12-14.txt`, not in git; savelab.mjs) (V lab). `prm psave 8`
  is now on the allow-list, and every other `psave` form is still never sent.
- reboot.cam now sends `prm psave 8` before `file reboot`. Next probe: the same three steps. It passes if watch.sh
  shows `none`, then `012f`, within 20 s.
