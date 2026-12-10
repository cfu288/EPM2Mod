# USB probe: does the camera write to the card after a USB session

On 2026-12-09/10 the card's exFAT volume was damaged twice. Each time the computer had changed the card over USB, the
cable was then pulled with no camera command in between, and Debug Log was On. The camera's log showed the flush to
EPM2LOG.BIN at power-off after the USB session, with the camera's view of the card from before the computer's
changes. The spec `log-pc-off` (build myset-panel-10) stops every Debug Log write after a USB state in a session.

This probe settles it on the camera. It needs no camera script and no extra flash.

## Steps (camera on myset-panel-10; the reference run on myset-panel-9 is optional, and damages the card)

1. Card freshly formatted in the computer (exFAT), with the firmware files reloaded as usual.
2. Plug the camera in with the camera off (Storage). The helper `serve.sh` runs on the Mac.
3. The Mac runs this cable script through `~/usb-live/in/`: Debug Log On, read back (`exit 0`).

   ```
   send app Set_CameraUserInfo 447 1
   send app Set_CameraInfo 447 1
   send app Get_CameraUserInfo 447
   expect value:1\b
   ```

4. The Mac, on the mounted card: delete `EPM2LOG.BIN` if it is there, copy a 43 MB file (the firmware file under
   another name, `PROBE.BIN`), `sync`, unmount without force, `diskutil verifyVolume` (exit 0), write down the sha256.
5. The owner pulls the cable. No camera command runs between the unmount and the pull.
6. The owner moves the card to the Mac's card reader. The Mac runs `diskutil verifyVolume` and `shasum -a 256 PROBE.BIN`,
   and lists the root.

## Result

| What the Mac sees | Means |
|---|---|
| verify exit 0, PROBE.BIN unchanged, no EPM2LOG.BIN | Pass: the camera did not write after the USB session |
| a new EPM2LOG.BIN, or verify fails, or PROBE.BIN changed | Fail: the camera still writes after USB; on myset-panel-9 this is the expected fault (the reference) |

Control (optional): the same steps with one camera command (`file ls -l`) before the pull. On myset-panel-9 the
command refreshes the camera's view, so the power-off flush lands cleanly; on myset-panel-10 there is no flush either way.

## Result on myset-panel-10 (2026-12-10)

Debug Log On by cable (exit 0), the 43 MB PROBE.BIN copied, unmount without force, verify exit 0, cable pulled with
no camera command. In the Mac's reader: verify exit 0, PROBE.BIN's sha256 unchanged, no EPM2LOG.BIN. **Pass.** The
card was not freshly formatted; it passed verify before the copy.
