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

## Run 3 (2026-12-14, 05:47 UTC, checkout c2d430a4)

Same setup. Before the run, the camera was switched to Storage with `camera usb-switch storage` and the card was
listed (49 files). Then the run went as follows:

- Key 135 gave GUI 0x3000 (playback). The half press left playback: "the half press gave live view", then GUI
  0x5100. The half press is the playback exit that works.
- 21 settings were set for the run.
- Exit 6 at "Load Looks: MENU again: the camera shows GUI state 0x5701 after 10 s". The first MENU press opened the
  menu (0x5701), and the second one did not close it.
- Clean-up worked. All 21 settings were written back, and the log says "card put back". EPM2LOOK.BIN matches the
  backup (`fa7d950a…`), and the card listing is the same as before the run (DCIM/101OLYMP kept). The camera was
  switched back to MTP. Settings 82, 447, 31 and 19 read 4/1/-7/0.
- `--log` was written, with 5 `Tested:` lines, each FAIL with the stop reason.

Not reached: "card write 13", RAW Data Edit, ART BKT. No group numbers. Wear: 1 restart, no shutter press. Raw
output: `out/camera-mtp-run-3.log` and `out/camera-mtp-run-3-tested.log` (not in git).

## Dry walk 1 (2026-12-14, 06:05 UTC, checkout 361fda2f)

`epm2mod lut camera-check --walk`, from USB mode Storage (49 files on the card). Each step's GUI state, menu tab,
row and RAW cursor:

| Step | GUI | Tab, row, cursor |
|---|---|---|
| Session start (live view) | 0x5100 | 0, 255, 1 |
| MENU | 0x5701 | 0, 255, 1 |
| Half press (leave the menu) | 0x5100 | 0, 255, 1 |
| Playback key | 0x3000 | 0, 255, 1 |
| INFO 1, 2, 3 | 0x3000 | 0, 255, 1 |
| Half press (leave playback) | 0x6005 | not read |
| Playback key held 0.3 s | 0x6005 after 10 s | not read |

Exit 6 at "leave playback without Yes": after the three INFO presses, the half press took the camera to 0x6005.
That is the screen the camera shows on USB without our session after each restart. Before the INFO presses, in
run 3, the half press had given live view. The menu row read 255 and the cursor 1 on every screen.

The camera was put back. The card listing is the same as before, there is no MISC/ folder, and EPM2LOOK.BIN matches
the backup. The camera is back in MTP, and settings 82, 447, 31 and 19 read 4/1/-7/0. The real run was not started.
Wear: 1 restart, no shutter press. Raw output: `out/camera-walk-1.log` (not in git).

## Dry walk 2 (2026-12-14, 06:13-06:14 UTC, checkout 90ba9f11)

The steps up to INFO 3 gave the same screens as walk 1: live view 0x5100, MENU 0x5701, a half press back to
0x5100, the playback key 0x3000, and INFO 1 to 3 in 0x3000. Tab 0, row 255 and RAW cursor 1 on every screen.

- The first 0x6005 came at "OK: the RAW menu". The OK press in playback, which should open the RAW Data Edit
  menu, took the camera to the USB screen 0x6005 instead. The log has no times for its lines; the whole walk ran
  from 06:13:23 to 06:14:02 UTC.
- A half press stayed in 0x6005. `live 0x101` gave live view 0x5100 again.
- Exit 6 at "OK: the RAW menu: the camera shows GUI state 0x6005 after 10 s".
- The RAW cursor read 1 on every screen, and the RAW Data Edit list never opened.

Inferred: in playback with the cable in, OK leaves to the USB screen. This may be what the owner saw as the camera
"trying to print". The camera and card were put back: the card listing is the same, there is no MISC/ folder, and
EPM2LOOK.BIN matches the backup. The camera is back in MTP, and 82/447/31/19 read 4/1/-7/0. The real run was not
started. Wear: 1 restart, no shutter press. Raw output: `out/camera-walk-2.log` (not in git).
