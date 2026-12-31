# Myset Cycle

Fn Function has the entry Myset Cycle. Each press of Fn loads the next saved [Myset](mysets.md), and the press after the last
one brings my settings back. "My settings" are the ones from before the first Myset.

```mermaid
flowchart TD
    off["No Myset on<br/>P, A, S or M"]
    on["A saved Myset on"]
    last["The last saved Myset on"]
    off -->|"Fn"| on
    on -->|"Fn"| last
    last -->|"Fn"| off
```

What a Myset does by itself, such as after off and on or while a menu is open, is in the chart of [Mysets](mysets.md).

| ID | From | Event | To | Source |
|---|---|---|---|---|
| `myset_cycle/choose` | Any | Button Function, Fn Function | Myset Cycle is offered after Myset4, also while Picture Mode is an ART entry | [Tests] |
| `myset_cycle/first` | No Myset on, Fn on Myset Cycle | Press Fn | The first saved Myset loads | [Tests] |
| `myset_cycle/next` | Myset on, Fn on Myset Cycle | Press Fn | The next saved Myset loads. Mysets that were never saved are skipped | [Tests] |
| `myset_cycle/back` | The last saved Myset on, Fn on Myset Cycle | Press Fn | My settings and my shooting mode come back | [Tests] |
| `myset_cycle/from-screen` | Myset on from the mode screen, Fn on Myset Cycle | Press Fn | The next saved Myset loads | [Tests] |
| `myset_cycle/other-button` | Myset on by the movie button, Fn on Myset Cycle | Press Fn | The next saved Myset loads. The movie button then does nothing until its own Myset is on | [Tests] |

[tests]: ../test_myset_cycle.py
