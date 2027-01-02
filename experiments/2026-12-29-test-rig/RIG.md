# Test rig

The test rig is a 3D-printed frame that holds an Olympus E-PM2 (called "the Olympus" on these pages) so camera tests run without anyone at the camera. A Raspberry Pi Zero W runs the rig, and you log in to it with `ssh`.

To build the rig, see [BUILD.md](BUILD.md). For the parts list, see [PARTS.md](PARTS.md). The scripts live in [servo](servo/), [lamp](lamp/), and [pi-camera](pi-camera/), and you copy them to `~/rig/` on the Pi.

## What the rig does and its state

| Part or job | State | Details |
| --- | --- | --- |
| Raspberry Pi Zero W: controls the Olympus over USB | In use | [Camera automation](../../docs/dev/camera-automation.md) |
| Camera tests started on the Pi | In use | [Run camera tests](#run-camera-tests) |
| Servo: presses ON/OFF, the one button that USB commands cannot reach | In use | [Press ON/OFF](#press-onoff) |
| Printed frame, version 4.2: holds the Olympus and guides the servo's press | In use | [harness/README.md](harness/README.md) |
| Lamp, an LED panel: lights the scene | In use | [Switch the lamp](#switch-the-lamp) |
| Autofocus in a dark room with only the lamp | Open: not tested | [NOTES.md](NOTES.md) |
| Firmware updates with nobody at the camera | In use | [Update the firmware](#update-the-firmware) |
| Pi camera: photographs the Olympus screen | In use | [See the screen](#see-the-screen) |
| Pi camera during a firmware update | Open: not tested | [See the screen](#see-the-screen) |
| Dummy battery: powers the Olympus, so the battery reading always shows 100 % | In use | [PARTS.md](PARTS.md) |
| Relay that unplugs the USB cable | Dropped: rarely needed, and its soldered cable lost data | [NOTES.md](NOTES.md) |
| Relay that cuts the dummy battery | Dropped: rarely needed, and it adds risk | [What needs a person](#what-needs-a-person) |
| Second servo, for the OK button | Dropped: USB commands press OK and update the firmware | [harness/PLAN.md](harness/PLAN.md) |

## Start the rig

Run this setup after every Pi restart or power cut, because neither the servo nor the lamp starts automatically.

1. Leave the Olympus USB cable plugged in, and wait about 3 minutes for `ssh` to answer.
2. On the Pi, move the servo to its rest position (the script uses `sudo`) and turn on the lamp:

```sh
sh ~/rig/pwm_setup.sh
sh ~/rig/lamp.sh on
```

Because the Pi has no `uv`, replace every `uv run epm2mod ...` command in the documentation with `~/epm2-venv/bin/python -m epm2mod ...` after setting `PYTHONPATH`. To check that the Olympus answers, run:

```sh
cd ~/epm2-tools/cli
export PYTHONPATH=$PWD/src
~/epm2-venv/bin/python -m epm2mod camera state
```

## Run camera tests

The Pi runs the camera cases of the [test suite](../../docs/dev/testing.md#on-the-camera). You start them from a checkout on your
computer. The run goes on when your connection ends. Run emulator tests and long webcam stream tests on a larger computer,
because a small computer can lose frames of the stream.

These commands passed their tests with a stand-in for the Pi. They have not run on the rig yet, and neither has the page's photo button.

1. Once, add the Pi's login to your SSH settings in `~/.ssh/config`:

   ```text
   Host epm2rig
     HostName HOST
     User USER
     IdentityFile /path/to/key
   ```

2. Commit your changes, and copy the commit to the Pi. The command compares every file there with its checksum:

   ```sh
   uv run python tools/rig.py sync
   ```

3. Start the tests. `NAME` is the build on the Olympus, and `HEX` is the sha256 of the image that you flashed. What follows them goes to
   pytest:

   ```sh
   uv run python tools/rig.py run NAME HEX --when release --due
   ```

   The Pi first turns on the lamp, and checks the build and that USB Mode is MTP. When one of them fails, no test starts, and the
   command says why.
4. Copy the results into your checkout, and commit them:

   ```sh
   uv run python tools/rig.py fetch
   ```

   You also get the log and the failure pictures of the last run, in `build/`. Git ignores them, because a picture can show the room.

To stop a run, use `uv run python tools/rig.py stop`. The tests put the Olympus back as it was first.

## Follow a test run

To see which test runs now and which ones passed or failed, ask in the terminal or open a page. Neither uses the Olympus, so both are
safe during a run.

```sh
uv run python tools/rig.py status
uv run python tools/rig.py serve
```

`status --wait` returns when the run ends, when another test fails, or when the run seems stuck. `serve` shows the page at
`http://127.0.0.1:8377`.

Only the computer that runs `serve` can open the page. To open it from another computer, forward the port with
`ssh -L 8377:127.0.0.1:8377 USER@HOST`, where `HOST` is the computer that runs `serve`.

The page can also photograph the Olympus screen. The button is off during a run. Do not use it during a firmware update, which needs the Pi camera too. The photo stays in the memory of `serve`, because
it can show the room.

## Press ON/OFF

To press ON/OFF, pass the number of presses to `press.py`:

```sh
python3 ~/rig/press.py 1
```

Each press moves the servo pulse from 1450 us (rest) to 1300 us (full press) and back to 1450 us. When the USB cable is plugged in, ON/OFF lights the Olympus screen and does not switch the Olympus off.

Because the servo measures no force, never leave it between rest and press; at 1363 us, the button stayed down. If you refit the lever, [calibrate the servo](BUILD.md#calibrate-the-servo).

## Switch the lamp

To turn the lamp on or off, run:

```sh
sh ~/rig/lamp.sh on
sh ~/rig/lamp.sh off
```

## See the screen

There are two ways to see the Olympus screen. Read it over USB for normal tests, and use the Pi camera when USB does not answer.

| Method | Output | When to use |
| --- | --- | --- |
| USB read (`epm2mod camera screenshot /path/to/screen.png`) | Exact 720 x 480 pixels from memory | To read or compare menus while the USB link works |
| Pi camera (`sh ~/rig/screen.sh ~/screen.jpg`) | Photo of what is actually lit | To see whether the screen is lit and what it shows when the Olympus does not answer over USB, such as after a start-up fault. It should also work during a firmware update, which is not tested |

Keep Pi camera photos out of git because they can show the room.

To photograph the screen with the Pi camera:

1. Light the Olympus screen, because a dark screen gives a dark photo; with the USB cable in, `python3 ~/rig/press.py 1` lights it.
2. On the Pi, capture the screen:

   ```sh
   sh ~/rig/screen.sh ~/screen.jpg
   ```

3. On your computer, copy the photo:

   ```sh
   scp USER@HOST:screen.jpg .
   ```

4. Rotate the photo 90 degrees clockwise, because it lies on its side.

The script crops the photo to the screen with readable menu text and uses a fixed 66 ms shutter at gain 1, because auto-exposure blows out white areas in a dark room. To set another shutter time in microseconds, set `SHUTTER`:

```sh
SHUTTER=33000 sh ~/rig/screen.sh ~/screen.jpg
```

## Focus the Pi camera

Because the lens has no focus motor, turn it by hand once after building or whenever someone bumps it. An out-of-focus lens shows the screen as a blurred disc.

`screen.sh` and `focus.py` cannot use the Pi camera at the same time. Anyone on the network can open the focus page and see the room while `focus.py` runs.

To focus the Pi camera:

1. Take the lens cap off.
2. Light the Olympus screen, preferably with a menu open, and press a key if it goes dark.
3. On the Pi, start the focus server:

   ```sh
   python3 ~/rig/focus.py
   ```

4. On a phone or laptop on the same network, open `http://HOST:8090`, where `HOST` is the Pi's address.
5. Turn the lens slowly until the menu text is sharp and the current sharpness number reaches its highest value (the page also shows the best value so far).
6. Stop the server with `Ctrl-C`, or wait for it to stop automatically after 40 minutes.

## Update the firmware

Nobody needs to be at the rig for an update. Update the Olympus over USB using [camera flash](../../docs/dev/commands-camera.md#camera-flash).

Never press ON/OFF while the Olympus writes, because an interrupted write could leave it unable to start. Wait 10 minutes after the write starts, unless you can see **OK** on the Olympus screen earlier. Then press ON/OFF twice, to switch the Olympus off and on again:

```sh
python3 ~/rig/press.py 2
```

## Leave the rig idle

In live view, the Olympus keeps focusing. To stop that after a run, return it to its USB screen. USB Mode must be MTP, and `PYTHONPATH` must be set as in [Start the rig](#start-the-rig):

```sh
~/epm2-venv/bin/python -m epm2mod camera restart
```

## What needs a person

A person unplugs the USB cable, cuts the power of the dummy battery, and changes the lens. Tests that need one of these are done by hand.

## When something fails

| What you see | Cause | What to do |
| --- | --- | --- |
| Black picture | Lens cap is on, or the Olympus screen is dark | Take the cap off or light the Olympus screen |
| Blurred disc | Lens is out of focus | Focus the Pi camera |
| `press.py` says `No such file or directory` for `/sys/class/pwm/...` | The Pi restarted | Run `sh ~/rig/pwm_setup.sh` |
| USB errors or resets | A hub or a spliced cable is between the Pi and the Olympus | Plug the Olympus's own cable straight into the Pi's OTG adapter |
| The Olympus is gone after switching the Pi's USB port off with `uhubctl` | On the Pi Zero, only a Pi restart brings the port back | Restart the Pi, and do not use `uhubctl` |

## Background

- [NOTES.md](NOTES.md): measurements and what went wrong.
- [harness/](harness/README.md): the 3D-printed frame.
- [DESIGN-RIG.md](DESIGN-RIG.md) and [DESIGN-BUILD.md](DESIGN-BUILD.md): the first plans from 2026-12-08. The rig that was built differs from them.
