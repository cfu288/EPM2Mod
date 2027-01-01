# Mysets by Lens

I link a lens to a Myset. When I attach that lens, its Myset switches on.

"A lens" is one that is linked to a saved Myset, and the row Mysets by Lens is On, if a line does not say otherwise.
"Loads" means that the Myset switches on with the shooting mode and the settings saved in it. The camera remembers the last
lens over power-off.

```mermaid
flowchart TD
    none["The lens's Myset is off<br/>P, A, S or M"]
    on["The lens's Myset is on"]
    wait["The lens waits<br/>iAUTO, ART, SCN, movie,<br/>a menu or playback"]
    none -->|"Attach the lens,<br/>or start with<br/>another lens"| on
    on -->|"Attach another<br/>linked lens"| on
    on -->|"Fn, mode screen"| none
    none -->|"Start or wake with<br/>the same lens"| none
    wait -->|"Live view in<br/>P, A, S or M"| on
```

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `lens_mysets/attach-linked` | Live view in P, A, S or M | Attach a lens | Its Myset loads | [Issue] |
| `lens_mysets/attach-over-lens-myset` | A Myset on, from another lens | Attach a lens | Its Myset loads | [Issue] |
| `lens_mysets/attach-over-chosen-myset` | A Myset on, from Fn, the movie button or the mode screen | Attach a lens | Its Myset loads | [Issue] |
| `lens_mysets/attach-already-on` | Its Myset on, with changed settings | Attach the lens | The Myset stays on, and my changes stay | [Notes], Q1 |
| `lens_mysets/attach-in-other-mode` | iAUTO, ART or SCN | Attach a lens, then go to P, A, S or M | Nothing at first, then its Myset loads | [Notes], Q2 |
| `lens_mysets/attach-in-movie-mode` | Movie mode | Attach a lens, then go to P, A, S or M | Nothing at first, then its Myset loads | [Notes], Q2 and Q3 |
| `lens_mysets/attach-while-recording` | A movie records | Attach a lens | Nothing until the movie ends, then its Myset loads (from the code; no test) | [Notes], Q4 |
| `lens_mysets/attach-outside-live-view` | Playback, a menu or an exposure | Attach a lens | Its Myset loads when live view returns. With a menu open, the camera itself goes back to live view | [Notes], Q4 |
| `lens_mysets/attach-in-interval` | Interval shooting | Attach a lens between two shots | Its Myset loads after the last shot | [Notes], Q4 |
| `lens_mysets/swaps-while-waiting` | A lens waits | Attach other lenses | The lens that is on when the wait ends decides, also when it is the one from before | [Notes], finding 3 |
| `lens_mysets/unlinked-while-waiting` | A lens waits | Attach a lens with no link | Nothing | [Notes], finding 3 |
| `lens_mysets/off-while-waiting` | A lens waits | Switch the camera off and on | The wait goes on, with the lens that is on then | [Notes], finding 3 |
| `lens_mysets/reattach-same-lens` | The lens's Myset left by hand | Take the lens off and put it back in live view, also after the lens stopped answering | Its Myset loads | [Notes], Q5 |
| `lens_mysets/reattach-outside-live-view` | The lens's Myset left by hand | Take the lens off and put it back in playback or a menu | Its Myset loads when live view returns | [Notes], Q5 |
| `lens_mysets/attach-row-off` | Mysets by Lens Off | Attach a lens | Nothing | [Issue] |
| `lens_mysets/attach-unlinked` | A Myset on or off | Attach a lens with no link or no contacts | Nothing | [Issue] |
| `lens_mysets/start-same-lens` | The camera off | Switch it on with the lens from before | Everything stays as I left it | [Issue] |
| `lens_mysets/start-other-linked` | The camera off | Change to another lens and switch it on | That lens's Myset loads | [Issue] |
| `lens_mysets/start-other-unlinked` | The camera off | Change to a lens with no link and switch it on | Nothing | [Issue] |
| `lens_mysets/start-no-lens-then-same` | The camera started with no lens | Attach the lens from before | Nothing | [Notes], Q6 |
| `lens_mysets/start-no-lens-then-other` | The camera started with no lens | Attach another lens | Its Myset loads | [Issue] |
| `lens_mysets/reattach-while-off` | The lens taken off, then the camera switched off | Put the same lens back and switch it on | Nothing | [Notes], 2.2 |
| `lens_mysets/off-in-playback` | A lens attached in playback | Switch the camera off and on | Its Myset loads at the start | [Notes], finding C |
| `lens_mysets/start-after-row-on` | A menu open, Mysets by Lens just set to On | Switch the camera off and on | The attached lens's Myset loads at the start | [Notes], finding 1 |
| `lens_mysets/wake-same-lens` | The camera asleep | Wake it with the lens from before, also when the lens was off meanwhile | Nothing | [Notes], Q7 |
| `lens_mysets/wake-other-lens` | The camera asleep | Attach another lens and wake it | That lens's Myset loads | [Notes], Q7 |
| `lens_mysets/leave-on-mode-screen` | The lens's Myset on | MENU, OK | My shooting mode and settings come back | [Mysets](mysets.md) |
| `lens_mysets/leave-by-button` | The lens's Myset on | Press the button that has it | My shooting mode and settings come back | [Mysets](mysets.md) |
| `lens_mysets/other-myset-button` | The lens's Myset on | Press the button that has another Myset | Nothing | [Notes], Q8 |
| `lens_mysets/choose-other-myset` | The lens's Myset on | Choose another Myset on the mode screen | It loads, and stays until I attach a lens | [Issue] |
| `lens_mysets/left-by-hand` | The lens's Myset left by hand | Use the camera with the lens on | The Myset stays off | [Issue] |
| `lens_mysets/myset-cycle` | The lens's Myset on | Press Myset Cycle | The next saved Myset loads. After the last one, my shooting mode comes back | [Cycle] |
| `lens_mysets/link` | A saved Myset, its lens attached | Reset/Myset, Myset n, Link Lens | The link is stored, and Mysets by Lens is On | [Issue] |
| `lens_mysets/link-attached-lens` | P, A, S or M | Link Lens | The Myset loads when live view returns | [Notes], Q9 |
| `lens_mysets/row-on-attached-lens` | Mysets by Lens Off, a lens attached | Set it to On | Its Myset loads when live view returns, also when I left it by hand | [Notes], Q9 |
| `lens_mysets/swap-on-page` | The page of a Myset open | Change the lens, then OK on Link Lens or Unlink Lens | No link changes | [Notes], finding 4 |
| `lens_mysets/store-not-signed` | A camera that never had the feature | Attach a lens | No lens is linked, and nothing happens | [Notes], finding 5 |
| `lens_mysets/no-links-yet` | Mysets by Lens On, no link made yet | Attach a lens, open a menu, switch off and on | Nothing is written to the settings memory | [Notes], finding 8 |
| `lens_mysets/link-moves` | The lens linked to a Myset | Link it to another Myset | The link moves | [Issue] |
| `lens_mysets/link-replaces` | A Myset linked to a lens | Link another lens to it | The new link replaces the old one | [Issue] |
| `lens_mysets/unlink-while-on` | The lens's Myset on | Unlink Lens | The Myset stays on until I leave it | [Notes], Q10 |
| `lens_mysets/row-off-while-on` | The lens's Myset on | Set Mysets by Lens to Off | The Myset stays on until I leave it | [Notes], Q10 |
| `lens_mysets/row-off-neutral` | Mysets by Lens Off | Change lenses, open a menu, switch off and on | The feature writes nothing to the settings memory or the log | [Notes], finding 8 |
| `lens_mysets/row-off-keeps-links` | Lenses linked | Set Mysets by Lens to Off | The links stay | [Issue] |
| `lens_mysets/set-keeps-link` | A linked Myset | Set | The link stays, and the lens brings the new settings | [Issue] |
| `lens_mysets/reset-removes-link` | A linked Myset | Reset | The link is removed | [Issue] |
| `lens_mysets/reset-while-on` | The lens's Myset on | Reset on that Myset | It stays on until I leave it | [Notes], Q10 |
| `lens_mysets/reset-full` | Lenses linked | Reset, Full | No link is left, and Mysets by Lens is Off | [Notes], Q11 |
| `lens_mysets/reset-basic` | Lenses linked | Reset, Basic | The links stay, and Mysets by Lens stays On | [Notes], Q11 |
| `lens_mysets/restart-keeps-links` | A link just made or removed | The camera restarts without a power-off, as at a restart over USB or a battery taken out | The link is still there, or still gone | [Notes], 9 |

[issue]: ../../../../experiments/2026-12-26-lens-myset/NOTES.md#2-state-machine

[notes]: ../../../../experiments/2026-12-26-lens-myset/NOTES.md#3-questions

[cycle]: ../test_myset_cycle.py
