# Camera run 3: 10 switches between USB mode Storage and MTP with the cable in (2026-12-14, 04:52-04:53 UTC)

Camera: build webcam-5 Disable IBIS, mains power, cable in, start in MTP. Mac checkout `buildtest` at 4e1dfc02.
MTP to Storage: `epm2mod camera usb-switch storage` without root. Storage to MTP: the cable helper runs
the `camera run` script `out/st2mtp.txt` (not in git; it reads the settings, then does the usb-switch steps: 82 = 4 in both stores, `prm psave 8`,
`file reboot`). In MTP, `run-3/mtpread.py` reads the settings. Driver: `run-3/swloop.sh`; full output in
`out/camera-run-3.log` (not in git).

| # | Switch | Time | Settings read after the switch (current/stored) |
|---|---|---|---|
| 1 | MTP to Storage | back after 2.2 s; command 4.4 s | 82 0/0, 447 1/1, 31 -7/-7, 19 0/0 |
| 2 | Storage to MTP | 5.0 s to the first MTP read | 82 4/4, 447 1/1, 31 -7/-7, 19 0/0 |
| 3 | MTP to Storage | 2.2 s; 3.8 s | 82 0/0, others unchanged |
| 4 | Storage to MTP | 5.6 s | 82 4/4, others unchanged |
| 5 | MTP to Storage | 2.2 s; 3.8 s | 82 0/0, others unchanged |
| 6 | Storage to MTP | 6.6 s | 82 4/4, others unchanged |
| 7 | MTP to Storage | 2.3 s; 3.8 s | 82 0/0, others unchanged |
| 8 | Storage to MTP | 5.0 s | 82 4/4, others unchanged |
| 9 | MTP to Storage | 2.2 s; 3.8 s | 82 0/0, others unchanged |
| 10 | Storage to MTP | 5.1 s | 82 4/4, others unchanged |

PASS. All 10 switches came back in the asked class with no hands. Only setting 82 changed. The camera ended in
MTP. Wear: 10 restarts, 10 settings saves, no replug, no shutter press.
