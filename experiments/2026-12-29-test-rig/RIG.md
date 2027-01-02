# Test rig

The test rig is a 3D-printed frame that holds an Olympus E-PM2 (called "the Olympus" on these pages) so camera tests run without anyone at the camera. A Raspberry Pi Zero W runs the rig, and you log in to it with `ssh`.

To build the rig, see [BUILD.md](BUILD.md). For the parts list, see [PARTS.md](PARTS.md). The tool [rig.py](../../tools/rig.py) runs the tests and the updates from your computer, and copies what it needs to the Pi.

The Pi has a login of its own for this work, `epm2rig`. It reaches only the folder `/srv/epm2`, the Olympus and the Pi camera, and it has no
network and no `sudo`. On the Pi, its command `rig` presses ON/OFF and switches the lamp. Each connection has its own list of processes,
so `ps` never shows a run that another connection started. Use `rig.py status` for that.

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
| Pi camera during a firmware update: finds **OK** on the screen | In use | [Update the firmware](#update-the-firmware) |
| Dummy battery: powers the Olympus, so the battery reading always shows 100 % | In use | [PARTS.md](PARTS.md) |
| Relay that unplugs the USB cable | Dropped: rarely needed, and its soldered cable lost data | [NOTES.md](NOTES.md) |
| Relay that cuts the dummy battery | Dropped: rarely needed, and it adds risk | [What needs a person](#what-needs-a-person) |
| Second servo, for the OK button | Dropped: USB commands press OK and update the firmware | [harness/PLAN.md](harness/PLAN.md) |

## Start the rig

After a restart or a power cut, wait about 3 minutes for `ssh` to answer. Leave the Olympus USB cable plugged in. Nothing else is needed:
`rig press` sets up the servo by itself, and each test run turns on the lamp.

To run another `epm2mod` command on the Pi, after you copied a commit there with `rig.py sync`, start it like this:

```sh
ssh epm2rig 'cd epm2mod && PYTHONPATH=cli/src ~/epm2-venv/bin/python -m epm2mod camera state'
```

## Run camera tests

The Pi runs the camera cases of the [test suite](../../docs/dev/testing.md#on-the-camera). You start them from a checkout on your
computer. The run goes on when your connection ends. Run emulator tests and long webcam stream tests on a larger computer,
because a small computer can lose frames of the stream.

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

The page can also photograph the Olympus screen. The button is off during a run. The photo stays in the memory of `serve`, because
it can show the room.

## Press ON/OFF

To press ON/OFF once, run:

```sh
ssh epm2rig rig press
```

Each press moves the servo pulse from 1450 us (rest) to 1300 us (full press) and back to 1450 us. When the USB cable is plugged in, ON/OFF
lights the Olympus screen and does not switch the Olympus off.

Because the servo measures no force, never leave it between rest and press; at 1363 us, the button stayed down. If you refit the lever,
[calibrate the servo](BUILD.md#calibrate-the-servo).

## Switch the lamp

```sh
ssh epm2rig rig lamp-on
ssh epm2rig rig lamp-off
```

## See the screen

There are two ways to see the Olympus screen. Read it over USB for normal tests, and use the Pi camera when USB does not answer.

| Method | Output | When to use |
| --- | --- | --- |
| USB read (`epm2mod camera screenshot /path/to/screen.png`) | Exact 720 x 480 pixels from memory | To read or compare menus while the USB link works |
| Pi camera (`screen.sh`) | Photo of what is actually lit | To see whether the screen is lit and what it shows when the Olympus does not answer over USB, such as after a start-up fault. It also works during a firmware update |

Keep Pi camera photos out of git because they can show the room.

To photograph the screen with the Pi camera:

1. Light the Olympus screen, because a dark screen gives a dark photo. With the USB cable in, `ssh epm2rig rig press` lights it.
2. On your computer, take the photo. It stays in the memory of the Pi:

   ```sh
   ssh epm2rig 'sh epm2mod/tools/rig/screen.sh /dev/shm/s.jpg >&2 && cat /dev/shm/s.jpg' > screen.jpg
   ```

3. Rotate the photo 90 degrees clockwise, because it lies on its side.

The script crops the photo to the screen with readable menu text and uses a fixed 66 ms shutter at gain 1, because auto-exposure blows out white areas in a dark room. To set another shutter time in microseconds, write `SHUTTER=33000` before `sh`. Only one program at a
time can use the Pi camera, so the script waits up to 20 seconds for its turn.

## Focus the Pi camera

Because the lens has no focus motor, turn it by hand once after building or whenever someone bumps it. An out-of-focus lens shows the screen as a blurred disc.

`focus.py` needs the network, so run it with your own login on the Pi and not with `epm2rig`. `screen.sh` and `focus.py` cannot use the Pi
camera at the same time. Anyone on the network can open the focus page and see the room while `focus.py` runs.

To focus the Pi camera:

1. Take the lens cap off.
2. Light the Olympus screen, preferably with a menu open, and press a key if it goes dark.
3. Copy [focus.py](pi-camera/focus.py) to the Pi, and start it there:

   ```sh
   python3 focus.py
   ```

4. On a phone or laptop on the same network, open `http://HOST:8090`, where `HOST` is the Pi's address.
5. Turn the lens slowly until the menu text is sharp and the current sharpness number reaches its highest value (the page also shows the best value so far).
6. Stop the server with `Ctrl-C`, or wait for it to stop automatically after 40 minutes.

## Update the firmware

Nobody needs to be at the rig for an update. `rig.py flash` has not installed a build on the rig yet.

1. Make the build, and run its [start-up checks](../../docs/dev/testing.md#firmware). The command refuses an image that has not passed them.
2. Add the line for the image to the [camera log](../../docs/camera-log/README.md), with its sha256 and **Candidate, not flashed.** Commit it.
3. Copy the commit to the Pi, and start the update. `NAME` is the build. Add `--disable-ibis` for an Olympus whose image stabilizer is broken:

   ```sh
   uv run python tools/rig.py sync
   uv run python tools/rig.py flash NAME
   uv run python tools/rig.py status --wait
   ```

The Pi saves the settings, writes the firmware, and presses ON/OFF twice. It presses only when three photos in a row show **OK**, or 10 minutes
after the write. Then it reads the version from the Olympus and puts the settings back.

Never press ON/OFF while the Olympus writes, because an interrupted write could leave it unable to start. For the same reason, `stop` refuses to
stop an update.

If the photos miss an **OK** that you can see, end the wait with `ssh epm2rig touch runs/ok-seen`.

## Leave the rig idle

In live view, the Olympus keeps focusing. Each test run ends on the USB screen, which stops that. To get there at another time, run:

```sh
ssh epm2rig 'cd epm2mod && PYTHONPATH=cli/src ~/epm2-venv/bin/python tools/rig/quiet.py'
```

## What needs a person

A person unplugs the USB cable, cuts the power of the dummy battery, and changes the lens. Tests that need one of these are done by hand.

## When something fails

| What you see | Cause | What to do |
| --- | --- | --- |
| Black picture | Lens cap is on, or the Olympus screen is dark | Take the cap off or light the Olympus screen |
| Blurred disc | Lens is out of focus | Focus the Pi camera |
| `sync` or `run` says that another job is running | One job runs at a time | Look at `rig.py status`, and wait for its end |
| USB errors or resets | A hub or a spliced cable is between the Pi and the Olympus | Plug the Olympus's own cable straight into the Pi's OTG adapter |
| The Olympus is gone after switching the Pi's USB port off with `uhubctl` | On the Pi Zero, only a Pi restart brings the port back | Restart the Pi, and do not use `uhubctl` |

## Background

- [NOTES.md](NOTES.md): measurements and what went wrong.
- [harness/](harness/README.md): the 3D-printed frame.
- [DESIGN-RIG.md](DESIGN-RIG.md) and [DESIGN-BUILD.md](DESIGN-BUILD.md): the first plans from 2026-12-08. The rig that was built differs from them.
