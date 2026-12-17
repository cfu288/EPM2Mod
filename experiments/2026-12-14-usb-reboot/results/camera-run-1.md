# Camera run 1 of reboot.cam (2026-12-14)

Run by the coordinator on the Mac, USB mode Storage, through the cable helper; build webcam-5 (Disable IBIS);
script reboot.cam at commit 39b237e5 (before `prm psave 8` was added).

| Step | Result |
|---|---|
| `app Set_CameraUserInfo 82 4`, `app Set_CameraInfo 82 4` | both read back 4 |
| `file reboot` | the USB transfer ended with Errno 5 |
| USB tree | the camera left USB at 6 s and came back at 8 s as 302 (0x012E, Storage) |
| After the restart | the shell answered normally, no hang; `Get_CameraInfo 82` = 0, `Get_CameraUserInfo 82` = 0; 447 = 1 |

Verdict: `file reboot` is a real restart with the cable in (V camera). The stored USB Mode was not kept: the restart
skips the power-off save (V camera). 447 = 1 was already stored before this run.
