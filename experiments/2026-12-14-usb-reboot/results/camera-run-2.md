# Camera run 2 of reboot.cam (2026-12-14)

Run by the coordinator on the Mac, USB mode Storage, through the cable helper; build webcam-5 (Disable IBIS), the
camera on mains power; script reboot.cam at commit 55dab302 (`prm psave 8` before `file reboot`).

| Step | Result |
|---|---|
| `app Set_CameraUserInfo 82 4`, `app Set_CameraInfo 82 4` | both read back 4 |
| `prm psave 8` | `status=0000` |
| `file reboot` | the USB transfer ended with Errno 5 (expected) |
| USB tree | the camera left USB at 3 s and came back at 6 s as 303 (0x012F, MTP), the cable left in, no hands |

Verdict: PASS. A write of USB Mode, `prm psave 8` and `file reboot` switch the camera from Storage to MTP with no
replug (V camera, one run; the 20-run criterion and MTP to Storage are not run yet).
