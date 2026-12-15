# Rec View is user info 19

Lab run of 2026-12-13 on webcam-2 (Disable IBIS), in the emulator's boot lab. The lab shows the menus in Japanese: 撮影確認 is Rec View.

The tool was `experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs` through `emulator/emu-run`, with one screenshot per changed screen. The path to the setting was MENU, RIGHT four times (the top menu's Menu item), OK, LEFT, DOWN three times (the Setup tab), RIGHT, DOWN three times (Rec View), then RIGHT to open its picker.

## Results

1. The script read user values 0 to 799 with `app Get_CameraUserInfo` before and after a menu change. The change was: open the picker on 0.5 s, press UP twice to 2 s, then press OK. Only value 19 changed, from 5 to 20. Its current value read 20 as well. Before the change, the row showed 0.5 s with 19 = 5. So the values are tenths of a second.
2. From 2 s, three DOWN presses in the picker gave Auto. Value 19 then read 255 in both stores.
3. By cable, `app Set_CameraUserInfo 19 0` and `app Set_CameraInfo 19 0` both read back 0. The Setup Menu row then showed Off. In the picker, one UP from Off gave 19 = 3 (0.3 s).
4. Setting 19 to 5 in both stores made the row show 0.5 s again.
