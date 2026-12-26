# Putting the camera back

After a test session, your camera has your settings, your shooting mode and your card again. `epm2mod camera restore` does
the same for the settings of a camera that a session left changed.

```mermaid
flowchart TD
    mine["The camera as I left it"]
    session["A test session<br/>my settings are in a file"]
    case["A case runs<br/>its settings, its files"]
    lost["The link is lost"]
    left["Not put back<br/>the session names<br/>what is left"]
    mine -->|"Start"| session
    session -->|"Next case"| case
    case -->|"The case ends"| session
    session -->|"End, or Ctrl-C"| mine
    case -->|"Ctrl-C"| mine
    case -->|"Cable out"| lost
    lost -->|"The same camera<br/>is back"| session
    lost -->|"No camera, or<br/>another one"| left
    left -->|"camera restore"| mine
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `put_back/session-end` | A session changed settings and the shooting mode | The session ends | Settings, shooting mode and the menu's place are mine again | [Tests] |
| `put_back/file-of-a-test` | A test left a file on the card | The session ends | The file is gone, and each photo was first copied to the computer. My own files stay | [Tests], [session tests] |
| `put_back/ctrl-c` | A case runs | Ctrl-C, also twice | The same as at the session's end | [Session tests] |
| `put_back/link-lost` | A case changed settings | The link is lost, and the same camera comes back | The settings from before the session are back before the next case | [Session tests] |
| `put_back/other-camera` | The link is lost | Another camera comes back | Nothing is written on it, and the session stops | [Session tests] |
| `put_back/session-killed` | An earlier session was killed | A new session starts | It does not start. It names what is left and the command that puts it back | [Session tests] |
| `put_back/fails` | A case ran | Something cannot be put back | The case failed, no other case runs, and the session names what is left | [Session tests] |
| `put_back/restore-command` | The camera has other settings than the snapshot | `epm2mod camera restore FILE` | The settings, the shooting mode and the Mysets of the snapshot are back, also after a power-off | [Restore tests] |

[tests]: ../test_put_back.py

[session tests]: ../../component/test_put_back_faults.py

[restore tests]: ../../integration/test_camera_restore.py
