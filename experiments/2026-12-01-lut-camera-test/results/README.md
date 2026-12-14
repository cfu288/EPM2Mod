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
