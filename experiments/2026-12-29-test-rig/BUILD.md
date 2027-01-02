# Build the test rig

Follow these steps in order to build, wire, and set up the test rig described in [RIG.md](RIG.md). "The Olympus" is the E-PM2 on the rig, and "the Pi camera" is the small camera that watches its screen. See [PARTS.md](PARTS.md) for the required parts.

## Print the frame

The repository does not include STL files, so you export every frame part from [harness/harness.scad](harness/harness.scad). The dimensions in that OpenSCAD file come from one Olympus body.

To export a part, run this command from the `harness` directory:

```bash
openscad -D 'part="cap"' -o cap.stl harness.scad
```

Export these ten parts: `camera_plate`, `top_frame`, `cap`, `onoff_inserts`, `plunger_set`, `plunger_long`, `lever_onoff`, `fit_bore`, `pi_bin`, and `elec_bin`. Read [harness/README.md](harness/README.md) for part descriptions and print settings.

The frame stands on a 3 x 4 cell Gridfinity baseplate (42 mm grid) that `harness.scad` does not generate. Create that baseplate with a Gridfinity generator such as [gridfinity-rebuilt-openscad](https://github.com/kennetek/gridfinity-rebuilt-openscad).

## Put it together

Assemble the printed frame by following [harness/README.md](harness/README.md#assembly). Next, fit the cap insert as described in [harness/print-onoff-fix/README.md](harness/print-onoff-fix/README.md). Because the cap sits about 3 mm above the Olympus on this rig, use a plunger from `plunger_long`.

## Wire the servo and the lamp

Before you wire anything, unplug the Pi. Build the circuit on a mini breadboard where each row in the table occupies its own breadboard column. The 4700 uF capacitor keeps the voltage up when the servo starts.

| Component | Pi header pin |
| --- | --- |
| Servo signal (orange) | Pin 12 (GPIO18) |
| Servo 5 V (red) and 4700 uF capacitor plus leg | Pin 2 (5 V) |
| Servo ground (brown) and 4700 uF capacitor striped minus leg | Pin 6 |
| Lamp long leg through 220 ohm resistor | Pin 11 (GPIO17) |
| Lamp short leg | Pin 9 (ground) |

## Mount the Pi camera

The Pi camera is an OV5647 module on a 39 x 39 mm board with a hand-focused M12 lens. Mount it in a printed holder aimed so the entire screen of the Olympus fits in the picture. Because the board lies on its side, captured images are rotated by a quarter turn.

Export the holder from [pi-camera/cam_stand_ov5647.scad](pi-camera/cam_stand_ov5647.scad). Run these commands from the `pi-camera` directory. The first one makes a small ring that shows whether your board fits, so print it before the other two:

```bash
openscad -D 'n="fit"' -o fit_board.stl cam_stand_ov5647.scad
openscad -D 'n="stand"' -o cam_stand.stl cam_stand_ov5647.scad
openscad -D 'n="clamp"' -o clamps.stl cam_stand_ov5647.scad
```

Print the parts in PETG with 0.2 mm layers and 100 % infill. Only the stand needs supports, under its base and its two small fingers.

1. Lay the board in the stand from behind, with the lens through the window and the film cable toward the Pi.
2. Put one clamp above the board and one below it, and drive one M3 x 8 screw through each.
3. Set the foot of the stand behind the Pi, and drive two M3 x 10 screws through it into the holes of the Pi bin.

Do not use `cam_mast`, `cam_arm`, `cam_head`, or `cam_bar` from `harness.scad`, because those parts are for the Camera Module 3.

Before you connect the film cable, unplug the Pi. Insert the cable with the contacts facing the board at both ends, then remove the lens cap. To focus the lens, follow [RIG.md](RIG.md#focus-the-pi-camera).

## Connect the power and the Olympus

Power the Olympus with a dummy battery connected to its own 5 V USB supply. Route the cable through the battery door, leaving the door slightly open; the Olympus operates with the door open.

Connect the Olympus USB cable directly to the Pi's USB OTG adapter without a hub or a spliced cable, because both caused link errors on this rig. Plug the OTG adapter into the Pi's inner micro-USB port (data), and plug the Pi's power supply into the outer micro-USB port (`PWR IN`).

## Set up the Pi

The Pi on this rig runs 32-bit Raspberry Pi OS based on Debian 13.

1. To enable USB host mode on the micro-USB port, add `dtoverlay=dwc2,dr_mode=host` under `[all]` in `/boot/firmware/config.txt`, then restart the Pi if you changed the file.
2. Verify that your user belongs to the `gpio`, `video`, and `plugdev` groups and has `sudo` access.
3. Install the required system packages:

   ```bash
   sudo apt install git rpicam-apps python3-usb python3-numpy python3-pil python3-pytest python3-venv libusb-1.0-0
   ```

4. Because the Pi does not have `uv`, clone the repository and create a Python environment that uses Debian's packages:

   ```bash
   git clone --depth 1 https://github.com/cfu288/EPM2Mod.git ~/epm2-tools
   python3 -m venv --system-site-packages ~/epm2-venv
   ~/epm2-venv/bin/pip install --no-deps libusb-package importlib_resources
   ```

5. Configure the udev rules by following step 4 of [camera-automation.md](../../docs/dev/camera-automation.md#set-up).
6. Copy the rig scripts into `~/rig`:

   ```bash
   mkdir -p ~/rig
   cd ~/epm2-tools/experiments/2026-12-29-test-rig
   cp servo/pwm_setup.sh servo/press.py servo/servo_move.py lamp/lamp.sh ../../tools/rig/screen.sh pi-camera/focus.py ~/rig/
   ```

7. So that the Olympus comes back without a question after a restart, connect it, select **MTP** on its USB screen, and run `epm2mod camera usb-mode mtp`. See [RIG.md](RIG.md#start-the-rig) for the exact command on the Pi.

## Calibrate the servo

Calibrate the servo whenever you fit or refit the lever, because the pulse values depend on which shaft tooth the lever sits on. Use the Pi's hardware PWM configured by `pwm_setup.sh`, because software timing makes the servo twitch.

A smaller pulse moves the lever down, and about 11 us equals one degree. Keep the rest value well above the click point; a rest value of 1363 us caused the button to click at 1327 us and stay down.

This rig uses these pulse values:

| Position | Pulse (us) |
| --- | --- |
| Rest | 1450 |
| Touches the plunger (by eye) | ~1346 |
| Olympus reports press | 1327 |
| Full press | 1300 |

To find the values for your rig, stay at it and use `servo_move.py`, which moves the lever slowly to a pulse value:

1. Run `python3 ~/rig/servo_move.py 1450`, and fit the lever with its nose about 3 mm above the plunger.
2. Lower the lever 5 us at a time, with `python3 ~/rig/servo_move.py 1400`, then 1395, and so on. Stop when ON/OFF clicks, and note the value.
3. Run `python3 ~/rig/servo_move.py 1450` at once, so the button does not stay down.
4. If your click is not at 1327 us, move the other values by the same difference. On this rig, the rest value is 123 us above the click, and the full press is 27 us below it.
5. Set `REST` and the default of `DOWN` in `press.py`, and the rest value `1450000` (in nanoseconds) in `pwm_setup.sh`. `press.py` refuses a full press below 1280 us.

## Check the rig

1. Run `pwm_setup.sh` and confirm the lever moves to the rest position.
2. Turn the lamp on and off.
3. Run `press.py 1` and confirm the Olympus screen lights up.
4. Run `epm2mod camera state` and confirm it returns a response.
5. Run `screen.sh` and confirm it captures a sharp picture of the screen.

To use the rig, continue with [RIG.md](RIG.md).
