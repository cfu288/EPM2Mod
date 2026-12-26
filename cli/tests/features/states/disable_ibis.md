# Disable IBIS

This version of the firmware leaves the image stabilizer off, so a camera with a broken one starts fast and without the
blinking icon.

```mermaid
flowchart TD
    standard["Standard version<br/>stabilizer in use"]
    disabled["Disable IBIS version<br/>stabilizer never starts"]
    standard -->|"Install with Disable IBIS"| disabled
    disabled -->|"Install without it"| standard
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `disable_ibis/menu` | Disable IBIS version | Open Shooting Menu 2 | Image Stabilizer is gray | [Guide] |
| `disable_ibis/live-control` | Disable IBIS version | Press OK in live view | The stabilizer item is gray | [Guide] |
| `disable_ibis/start-broken` | Disable IBIS version, broken stabilizer | Switch the camera on | A short noise, no blinking icon, and the camera works (seen on the camera) | [Guide], [notes] |
| `disable_ibis/photo-movie` | Disable IBIS version | Take a photo or record a movie | It works without stabilization (seen on the camera) | [Guide], [notes] |
| `disable_ibis/stored-on` | Image Stabilizer was on before the install | Switch the camera on | The stabilizer stays off | [Guide], [notes] |
| `disable_ibis/lens-is` | Disable IBIS version, a lens with its own stabilizer | Shoot | Unknown | None |
| `disable_ibis/myset` | Disable IBIS version, a Myset with the stabilizer on | Load the Myset | Unknown | None |
| `disable_ibis/reset` | Disable IBIS version | Reset Basic or Full | The stabilizer stays off, as the firmware has it off and not a setting (from the code, not run) | [Notes] |
| `disable_ibis/back-to-standard` | Disable IBIS version, working stabilizer | Install without Disable IBIS | The stabilizer works again | [Guide] |

[guide]: ../../../../docs/guide/disable-ibis.md

[notes]: ../../../../experiments/2026-11-27-no-ibis/NOTES.md
