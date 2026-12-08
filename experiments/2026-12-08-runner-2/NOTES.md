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
