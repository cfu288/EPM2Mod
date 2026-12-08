# Runner 2: the card runner after the script format review (2026-12-08)

A developer test tool, **not for a release**. The specification is the review
`experiments/2026-12-08-script-format-review/REVIEW.md` (on the review's branch). The base is `exp/combined-2` at
commit 50ed9bb. Labels: **V** verified (code or files read here, a lab run named here), **I** inferred, **U** unknown.
"Lab" is the om-emu boot lab.

## 1. Step 1: expectations and a verdict per criterion (computer only)

| Change | Where |
|---|---|
| A source form with steps, `expect` lines and criterion ids. The compile fails when a criterion has no `expect` | `gen/card-runner/source.py`, tests in `cli/tests/test_card_runner_source.py` |
| `script.py read LOG SOURCE`: a transcript and one verdict per criterion (PASS, FAIL, NO RECORD) from a Debug Log | `gen/card-runner/script.py` |
| `script.py --build NAME` in place of the constant build name; the event ids come from the build's dictionary | `gen/card-runner/script.py` |
| Two more destructive screens: Pixel Mapping's Start and the Firmware screen | `gen/card-runner/destructive.json` |

**The proof on today's camera log (V).** `scripts/myset40-combined-2.src` is the Myset script that ran on combined-2,
in the source form. `script.py text` gives the lines of `EPM2CMD-myset40.TXT` without its comments. The reader's
output for `build/fw-test/combined-2/run1b/EPM2LOG.BIN` is `results/step1-read-run1b.txt`:

| Criterion | Verdict | Why |
|---|---|---|
| C1 a Myset loads from the place of iAUTO | NO RECORD | the save of Myset1 is not in the log: the ring wrapped before a flush (no record before operation 40) |
| C2 a second Myset is reachable | PASS | `myset_save` 54, `myset_screen` step to 605, `myset_mode` dial 54 |
| C4 the Myset's shooting mode | PASS | `myset_vals` of the active store after each load |
| C5 Picture Mode | NO RECORD | the events pass, but the answer of `app Get_CameraInfo 111` is only in EPM2CMD.LOG |
| C8 leaving restores | NO RECORD | as C5 |
| C11 the entry's text | PASS | `myset_screen` texts 604 and 605 |
| B50 ART BKT names | PASS | 3 of 11 `bkt_name` records are named |

The log has no `cmd_end`: the run's last records were not flushed. The test never set WB, exposure compensation, AF
target or the tone curve, so it could not prove criteria 6 and 7 whatever it logged. Both faults are the review's F1
and F3.

**The blocklist (V lab).** `script.py blocklist` on combined-2 gave the six earlier hashes again and the two new
ones; both screenshots were looked at (Pixel Mapping with its Start button; the Firmware screen with the label).

| Screen | Keys from live view | Hash |
|---|---|---|
| Pixel Mapping, Start | MENU ▶ OK ▼▼▼ ▶ ▼×9 ▶ ▶ | `1095f84e04510a82` |
| Firmware | MENU ▶ OK ▼×5 ▶ ▼×5 ▶ | `efd489c78890fa30` |

**The review against the code.** The review says that the `cmd_start` and `cmd_end` texts of
`data/logdict/events-bb1ec768f6f087d4.json` still name 4,096 B and 64 lines. At 50ed9bb they name 8,192 B and 250
lines (V), so nothing was changed there. `script.py`'s text about Pixel Mapping and Firmware is now true.

## 2. Step 2: the emulator probes of the review's unknowns

All on `build/combined-2.BIN` (the text runner of 50ed9bb) with the lab state English, P, Debug Log On.
`scripts/probes.sh` runs `scripts/probes.mjs`; the results are `results/probe-*.json`.

| Unknown | Result | Label, evidence |
|---|---|---|
| The direct calls | `app Set_CameraInfo I V` calls 0x7E67F882(d0 = I, d1 = V), `app Set_CameraUserInfo` 0x7E67FC78(I, V), `app Get_CameraInfo` 0x7E67F822(I), `app Get_CameraUserInfo` 0x7E67FC52(I), `app evstat W` 0x7E880EFF(d0 = W, d1 = 0), which reaches the app event entry 0x7E880F0C. Stock callers give the frames: `call 0x7e67f882,[d2,d3],12`, `call 0x7e67fc78,[],4`, `call 0x7e67f822,[],4`, `call 0x7e880eff,[d2],8` | V lab (`probe-direct.json`), V code (`build/map/linear.txt`) |
| The shutter halves | Not probed as a direct call: `ui key skey` sets a key level in UI_IN, which is another path than the event post, and the lab has no capture. Runner 2 keeps `ui key skey` as a shell line for them, the route that took pictures on the camera on 2026-12-08 | I |
| A flush inside a run, the race | While the run held task USRTEST_B, the busy byte was cleared and a menu opened: log-menu's T_GUI called OlyTaSt(0x91), which returned 0. The run went on and ended once. The start was queued: R_TASK was entered once more when the task ended, found nothing armed and ran one flush. So a start in the gap after a flush inside a run costs one more flush after the run and nothing else. The flush inside a run itself is shown by runner 2 (section 3) | V lab (`probe-olytast.json`: OlyTaSt at 39,233 ms with RUN = 1, R_TASK entries at 4,012, 33,268 and 55,391 ms, one `cmd_end`) |
| A bad stored value at start-up | **It breaks the start.** ISO BKT (216) = 0 written to both stores: the lab faulted at 0x7E68B944 at once, and after power off and on the start faulted at 0x7E68B754 (the division of combined-1 NOTES section 10) 234 ms after the start, before live view. A crash at start-up has no known way back, so the set operation stays held to values the computer has validated: a value of `data/cam/allow.json`, written by the GUI in the lab or set and read back there, and each test's values go through a power cycle in the check (section 3) | V lab (`probe-badvalue.json`). Whether a real camera recovers by a firmware update is U and must not be probed |
| A RAM word for the menu page and row | The byte at 0x602BE48C is the menu's tab (0 Shooting Menu 1, 1 Shooting Menu 2, 3 Custom Menu) and the byte at 0x602BE490 the row in the tab's page (in the Custom Menu: the group). Both keep their value after the menu closes. A row inside a deeper page is not in these bytes (U: not found) | V lab (`probe-ramword.json`, key `mem`) |
| Do the menus reach the API methods? | Yes, all four. Reset, Yes calls SettingController::resetSetting 0x7E9CA886 (from 0x7EE015A5); Myset1, Set, Yes calls saveCustom 0x7E9CA8FE; Card Setup, Format, Yes calls MediaCtrl::formatMedia 0x7E99EBE4 with media 2 and the card's files are gone; Pixel Mapping, Start calls PixelMapping::execute 0x7E9C531A. A test of the runner's RUN byte at these entries would stop keys and lines alike. It needs four new hooks, so it is not in runner 2 | V lab (`probe-api.json`) |
| The cap of EPM2LOG.BIN | 4 MiB: the flush reads the file's size first and ends with result 3 (`file_full`) when it is 0x400000 or more | V code (`gen/log-menu/mkspec_log.py`, `FCAP` and `cmp FCAP,d0` in FLUSH) |

Values the GUI itself writes, for the Myset test (V lab, the user values after the keys): exposure compensation
▲ ▶ ▶ gives 2 = 170 (+0.7); the AF target ◀ ◀ ▲ OK gives 85 = 31 (17 before); ▲ INFO ▶ ▶ gives 384 = 2 (highlight
+2); ▲ INFO INFO ▶ gives 385 = 1 (shadow +1). A negative curve value is a 32-bit two's complement number, which the
set operation's 16-bit value cannot write: the tests use positive ones.
