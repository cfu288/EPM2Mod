# Camera MTP run 1 of `epm2mod lut camera-check` over the cable (2026-12-14, 05:06 UTC)

Build webcam-6 Disable IBIS (label 2027.02.09), mains power, cable in, USB mode Storage at the start. Mac
checkout `lutcheck` at 50c6b9a2, cable helper running. Command:
`uv run --no-sync epm2mod lut camera-check --log ~/usb-live/lutcheck-camera.log`.

Result: exit 6 at the first cable-helper request, `lut-check-to-mtp`. Its program
`tools/lut_camera_shell.py` stopped at line 20: `from epm2mod.paths import repo_paths` raised ImportError, because
`epm2mod.paths` in 50c6b9a2 has `RepoPaths` and no `repo_paths`. The camera did not restart, and no setting
changed. No key was sent, and nothing was measured. No `--log` file was written.

The tool's clean-up did not put the card back, because that step also needs the helper request. The card held
LUTC9999.ORF and the test EPM2LOOK.BIN (sha256 `756708d4…e8f0`). By hand, from the tool's backup, the card's
own EPM2LOOK.BIN was put back (sha256 `fa7d950a…a199`, checked on the card) and LUTC9999.ORF was deleted. No new
JPEG was on the card. Then the camera was switched to MTP through the helper. Settings 82, 447, 31 and 19 read
0/1/-7/0 in Storage and 4/1/-7/0 in MTP, as before the run.

Not tested yet: key 135 in the cable session, playback = GUI 0x3000, the pauses inside RAW Data Edit, and the write
count during ART BKT. Wear: no restart, no shutter press, no replug.

Raw output: `out/camera-mtp-run-1.log` and `out/camera-mtp-run-1-to-mtp.log` (not in git).

## Run 2 (2026-12-14, 05:40 UTC, checkout 9fad9aa1)

Same camera and setup as run 1, after the e2e suite run (camera in MTP, switched to Storage with `camera usb-switch
storage`). The first start ran before macOS had mounted the card and stopped at once: "the camera's card is not on
this computer". Nothing had changed. After the mount, the run went as follows:

- The look pack was kept in the backup. Live view showed GUI 0x5100. The first key 135 (PLAYBACK) gave GUI 0x0002,
  then "probe: playback key gave GUI state 0x3000". This is the first camera proof that key 135 works in the cable
  session and that 0x3000 is playback.
- Exit 6 at "probe: playback key again: the camera shows GUI state 0x3000 after 10 s". A second key 135 does not
  leave playback.
- Clean-up worked. The camera went back to Storage, and the log says "card put back: 0 new JPEGs and the copied
  files deleted, EPM2LOOK.BIN restored". On the card, EPM2LOOK.BIN matches the backup (`fa7d950a…`) and there is
  no LUTC file.
- `--log ~/usb-live/lutcheck-camera.log` was not written, as in run 1.

Not reached: RAW Data Edit, ART BKT, "card write 13". No group numbers. Wear: 1 restart, no shutter press. Raw
output: `out/camera-mtp-run-2.log` (not in git).
