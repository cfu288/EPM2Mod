# Run Custom Script

Run Custom Script plays a script of key presses from the card, so a long test runs without a person at the camera.

```mermaid
flowchart TD
    off["Row Off"]
    wait["Row On<br/>starts in live view"]
    run["The script runs"]
    fw["Firmware screen<br/>row Off again"]
    off -->|"Run Custom Script On"| wait
    wait -->|"Live view, good script"| run
    wait -->|"No script, or a script<br/>that does not match"| fw
    run -->|"The last step"| fw
    fw -->|"MENU"| off
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `run_custom_script/run` | Row On, P, A, S or M, a script on the card | MENU to live view | The camera does each step of the script | [Scripts] |
| `run_custom_script/end` | The script runs | The last step is done | The camera shows its Firmware screen and keeps my shooting mode | [Scripts], [tests] |
| `run_custom_script/ends-in-movie-mode` | The script runs | The script ends in movie mode | The camera shows its Firmware screen and stays in movie mode | [Tests] |
| `run_custom_script/ends-in-playback` | The script runs | The script ends in playback | The camera shows its Firmware screen and keeps my shooting mode | [Tests] |
| `run_custom_script/unchecked` | Row On, a script for another build | MENU to live view | No step runs (status 9) | [Scripts] |
| `run_custom_script/denied-line` | Row On, a script with a forbidden shell line | MENU to live view | No step runs (status 2) | [Scripts] |
| `run_custom_script/no-script` | Row On, no script on the card | MENU to live view | No step runs, and the camera works on | [Scripts] |
| `run_custom_script/no-script-screen` | Row On, no script on the card, any shooting mode but movie | MENU to live view | The camera shows its Firmware screen and keeps my shooting mode | [Tests] |
| `run_custom_script/no-card` | Row On, no card | MENU to live view | No step runs, and the camera works on | [Probe] |
| `run_custom_script/no-live-view` | Row On | Stay in a menu for 120 s | No step runs (status 5; from the code, not run) | [Scripts] |
| `run_custom_script/key` | The script runs | Press a key | The camera takes the key between the script's own, so a later step can land on another row | [Scripts] |
| `run_custom_script/off-in-run` | The script runs | Switch the camera off | The run ends, and the camera starts normally after it | [Probe] |
| `run_custom_script/freeze` | The script runs | The camera stops responding | Take the battery out. EPM2LOG.BIN shows the last step | [Scripts] |
| `run_custom_script/other-mode` | Row On, iAUTO, ART or SCN | MENU to live view | The steps run. Then the camera shows its Firmware screen and keeps the shooting mode | [Tests] |
| `run_custom_script/in-myset` | Row On, a Myset is on | MENU to live view | The steps run, the camera shows its Firmware screen, and the Myset stays on | [Tests] |
| `run_custom_script/movie-mode` | Row On, movie mode | MENU to live view | Nothing runs until I leave movie mode. Then the script runs | [Probe] |
| `run_custom_script/row-at-start` | Row On | Switch the camera on | No script starts at the start of the camera (from the code, not run) | [Scripts] |
| `run_custom_script/debug-log` | Row On, Debug Log Off | MENU to live view | The camera switches Debug Log On and leaves it On | [Scripts] |

## Probes

Emulator, build webcam-17, 2026-12-26, with the script of the tests. Its last step sets exposure compensation, which the
probe read.

[probe]: #probes

[scripts]: ../../../../docs/dev/camera-scripts.md

[tests]: ../test_run_custom_script.py
