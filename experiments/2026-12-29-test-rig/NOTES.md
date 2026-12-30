# Can a servo press the camera's ON/OFF button for a test?

Date: 2026-12-29. Camera: E-PM2 with webcam-19 (Disable IBIS), in MTP, USB cable in.

## Answer

Yes. An SG90 servo in a 3D-printed harness pressed ON/OFF 20 times in a row. The camera saw all 20 presses and all 20
releases, each held for 0.77 to 0.86 s. Three presses just before gave the same result.

## Parts and wiring

`PARTS.md` lists the parts. A Raspberry Pi Zero W drives the servo:

| Servo wire | Pi pin |
|---|---|
| Signal (orange) | 12 (GPIO18) |
| 5 V (red) | 2 |
| Ground (brown) | 6 |

`harness/harness.scad` is the source of every printed part. `harness/README.md` has the assembly steps. The plungers in
use are the long ones (`plunger_long`), because the cap sits about 3 mm above the camera.

## Calibration

A smaller pulse moves the arm down. About 11 us is one degree.

| Position | Pulse (us) |
|---|---|
| Rest | 1450 |
| Contact with the plunger, by eye | about 1346 |
| The camera reports the press | 1327 |
| Full press | 1300 |

These values are correct only while the arm stays on the same tooth of the servo's shaft. After you refit the arm,
calibrate again.

`build/rig/` on the owner's computer also has what git does not take: the STL files, the pictures and the list of released parts
(`harness/release/manifest.json`), which `harness/release/check_release.py` needs.

## What went wrong

- **Software timing.** With `lgpio.tx_servo` the servo audibly twitched while it should have held still. With the Pi's
  hardware signal it was still. That signal measured 1500 us, with 90 % of the pulses within 8 us. The software signal was not
  measured.
- **Rest position too close.** The first rest position was 1363 us. The button clicked at 1327 us and stayed down for 36 s,
  until the arm went up to 1467 us. The hold did no harm: with the cable in, ON/OFF only lights the screen.

## Run it again

1. Copy `servo/pwm_setup.sh`, `servo/servo_move.py` and `servo/press.py` to `~/rig/` on the Pi.
2. On the Pi, run `sh ~/rig/pwm_setup.sh`. The arm moves to its rest position. Repeat this step after each restart of the Pi.
3. On the computer with the camera, run `servo/press_sensor.py` from the folder `cli` and write its output to a file. It reads
   bit 0 of the byte at 0x604F3C24, which is 0 while ON/OFF is down, about every 21 ms.
4. Set `RIG_PI` to `USER@HOST` of the Pi and `PRESS_LIVE` to that file.
5. To calibrate, fit the arm with its nose about 3 mm above the plunger, and run `servo/calibrate.py 1467 1280 6`.
6. To test, run `servo/run_press.py 20 1300`.

`servo/pwm_setup.sh` ran on the Pi with the signal already set up. Its first two steps have not run after a restart. In
`calibrate.py`, `run_press.py` and `press_sensor.py`, only host names, paths and labels differ from what ran.

## Every press that the camera saw (UTC)

| Down | Up | Held (s) | Run |
|---|---|---|---|
| 07:57:08.315 | 07:57:44.598 | 36.28 | calibration, rest too close |
| 07:58:02.446 | 07:58:03.284 | 0.84 | three presses |
| 07:58:05.715 | 07:58:06.556 | 0.84 | three presses |
| 07:58:09.014 | 07:58:09.869 | 0.85 | three presses |
| 07:58:18.715 | 07:58:19.518 | 0.80 | twenty presses |
| 07:58:21.955 | 07:58:22.798 | 0.84 | twenty presses |
| 07:58:25.234 | 07:58:26.090 | 0.86 | twenty presses |
| 07:58:28.512 | 07:58:29.355 | 0.84 | twenty presses |
| 07:58:31.801 | 07:58:32.639 | 0.84 | twenty presses |
| 07:58:35.111 | 07:58:35.922 | 0.81 | twenty presses |
| 07:58:38.347 | 07:58:39.202 | 0.85 | twenty presses |
| 07:58:41.640 | 07:58:42.464 | 0.82 | twenty presses |
| 07:58:44.913 | 07:58:45.756 | 0.84 | twenty presses |
| 07:58:48.278 | 07:58:49.084 | 0.81 | twenty presses |
| 07:58:51.546 | 07:58:52.396 | 0.85 | twenty presses |
| 07:58:54.890 | 07:58:55.657 | 0.77 | twenty presses |
| 07:58:58.145 | 07:58:58.940 | 0.80 | twenty presses |
| 07:59:01.433 | 07:59:02.200 | 0.77 | twenty presses |
| 07:59:04.705 | 07:59:05.524 | 0.82 | twenty presses |
| 07:59:07.985 | 07:59:08.757 | 0.77 | twenty presses |
| 07:59:11.266 | 07:59:12.055 | 0.79 | twenty presses |
| 07:59:14.499 | 07:59:15.321 | 0.82 | twenty presses |
| 07:59:17.798 | 07:59:18.567 | 0.77 | twenty presses |
| 07:59:21.090 | 07:59:21.900 | 0.81 | twenty presses |

## Not tested

- ON/OFF with the cable out, which switches the camera off.
- Unplugging the cable with a relay.
- Force. The servo reports none, so the camera's byte is the only stop signal.

## Addendum 2026-12-29: late and lost USB answers in runs from the rig

The Raspberry Pi drove these camera test runs over USB mode MTP. One answer was lost and one came late.

- **Lost answer:** In test `spot metering.the_row_stores_on`, a memory read got no answer. Each read asked for 2 MiB, whatever its length. Reading 2 bytes that way took 25.6 ms, while asking for the true length took 6.7 ms (V, measured). Fix `09cd7c41a` asked for the true length. That the 2 MiB request lost the answer is likely, though it was not reproduced (I).
- **Late answer:** In test `webcam.movie_button_on_magnify`, one answer did not come within 5 s while the test removed its movie. It arrived at the next read (V). Why the answer was late is unknown (U). Fix `a9c9a5af2` read once more after a timeout. It gave each call its own number, even when the call failed. It discarded any answer with the number of an earlier call.
- **After both fixes:** A run of 27 tests on the same day had no USB failure (V). That was too few to show that the cause was gone.
- **If it happens again:** Note which operation ran just before, the card's state, and the time until the answer came.

## Addendum 2026-12-30: a lamp that the Pi switches

A small LED panel lights the scene for focus tests. GPIO17 (pin 11) drives it through one 220 Ω resistor, with its ground on pin 9. The panel's long leg goes to the resistor and its short leg to ground. [`lamp/lamp.sh`](lamp/lamp.sh) switches it on or off.

The panel lay on the table in the picture and faced the lens. The camera focused twice of 2 tries with the lamp off and twice of 2 with it on, at ISO 3200 and f/2.8 (V). The shutter time was 1/32 s and 1/40 s with the lamp off, and 1/50 s with it on (V). Part of that can come from the bright panel in the picture (I). Whether the lamp lets the camera focus after dark is unknown (U).

## Addendum 2026-12-30: a relay that unplugs the USB cable

An Adafruit 4409 relay switches the red 5 V wire of a USB extension cable between the Pi and the camera. The other wires were cut too, and each was soldered back to itself (owner). The red wire goes through COM and NC, so the camera has the 5 V while the Pi is off. The relay's signal is on GPIO27 (pin 13), its power on pin 17 (3.3 V) and its ground on pin 20. [`relay/wiring.py`](relay/wiring.py) draws all the wiring.

**Cutting the 5 V works as an unplug, and giving it back works as a plug (V).** The earlier guess in `BUILD.md`, that the camera senses the plug itself, was wrong.

| Cut | Result |
|---|---|
| 10 s, 5 s, 40 s and 12 s, from the USB screen | The camera left USB and came back by itself about 2 to 4 s after the 5 V returned, 4 of 4 (V) |
| During the 12 s cut | No answer to a USB request each 1.5 s, and the camera's Debug Log then had a new session (V) |
| During the 40 s cut | The camera's screen was off (V, owner). The Pi still listed the camera until the 5 V returned (V) |

So a program must ask the camera for an answer, because the Pi's device list can be out of date.

**A card script runs with nobody at the camera (V).** [`relay/card_run.py`](relay/card_run.py) puts the script on the card and arms it (setting 448 = 2), cuts the 5 V, presses ON/OFF with the servo, waits, presses again, and gives the 5 V back. The camera then comes back in USB mode Storage, because the root of the card reads at about 1 KB/s over MTP. `Light Box.two_photos` passed this way twice. The second run followed the removal of the older screen copies from the card, because the camera keeps the old date on a file that it writes again.

**The Pi restarted three times during camera tests with this cable (V).** Nothing was logged before each restart. After the third one, the reset register read 0x20, which names the watchdog and not a loss of power (I). No undervoltage was recorded (V). The Pi alone ran at full load for 3 minutes without a restart (V). Photo reads through this cable failed with an I/O error twice: the first read of all, and after 220 good reads of one photo (V). 

**The repaired cable is a bad data link (V).** On the same day, the Pi read the camera's screen, a photo and one state in turn:

| Cable | Power for the camera's USB | Good reads | Errors |
|---|---|---|---|
| Relay cable, one photo only | 5 V 0.3 A of its own | 4,951 in 30 min | 0 |
| Relay cable, mixed reads | 5 V 0.3 A of its own | about 40 s, then a drop. The kernel wrote "disabled by hub (EMI?)" | 1 |
| The same after the rig was unplugged and plugged in again | not recorded | 4 in 8 min | 48 |
| The camera's cable straight into the Pi's adapter | the Pi | 525 in 10 min | 0 |

A change in how the program splits long reads made no difference: 24 errors with it and 24 without it. The Pi recorded no undervoltage. So the camera tests run with the direct cable, and only tests that need an unplug wait for a better one. In the next relay cable, cut the red wire only, and leave the twisted green and white pair and the shield whole. Whether the bad link also caused the Pi's restarts is likely but not proven (I): none happened with the direct cable in 2 hours, which included 24 camera cases and a firmware update.

Not tested: an unplug in live view, while tethering and in a webcam session.
