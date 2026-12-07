# The card-file runner (2026-12-07)

A developer test tool, **not for a release**: it must never go into a release build description, release notes or a
user document. Build `data/builds/card-runner.json` = the pinned build `snap-focus` with one Custom Menu row more and
the runner. Plan: `experiments/2026-12-07-sdk-api/CARD-RUNNER.md`. Labels: **V** verified (firmware bytes, a lab
run named here, a camera run), **I** inferred, **U** unknown. "Lab" is the om-emu boot lab.

## 1. Acceptance criteria (written before the build)

Each criterion is what the owner sees or finds on the card. Section 8 gives the result of each.

| # | Criterion |
|---|---|
| A1 | Custom Menu J has the row **Run EPM2CMD.TXT** right after Debug Log, with Off and On. Choosing On and OK sets it back to Off. Nothing runs while a menu is open. When the monitor next shows live view (within 2 minutes), the camera runs `EPM2CMD.TXT` from the card's root |
| A2 | Nothing runs at a start, whatever the row's stored value, and nothing runs after Setup → Reset |
| A3 | Each step runs in order: `send LINE` or a bare shell line runs through the shell parser with its console text captured; `wait SECONDS` waits (0 to 60 s); `#` lines are copied to the log; empty lines are skipped |
| A4 | `EPM2CMD.LOG` in the card's root is replaced at each run. It holds a header, each line as `> LINE` with its answer below it (the transcript form of `epm2mod cam run`), each refusal as `REFUSED 'LINE': reason`, and a last line `# exit N: ...` with the counts |
| A5 | A line runs only if it matches `data/cam/allow.json` (the table in the firmware is generated from that file) and no never-send rule (`NEVER` of `cli/src/epm2mod/camshell.py`, checked first, plus the runner's own: `lens data`, `file memdump`, `app show modeinfo`). Setting writes take only the values the allow-list names. A refused line is logged with its reason; nothing after it runs |
| A6 | Limits: a line of more than 127 characters or with a character that is not printable ASCII is refused; more than 64 lines: the 65th is refused; a file of more than 4,096 bytes runs nothing; the log keeps at most 20 KiB of text (later lines still run; the log says that it was cut) |
| A7 | No file, an empty file, a file of only comments: nothing runs, the log says why, the camera works on |
| A8 | With Debug Log On, `epm2mod log` shows each run: the row chosen, the start (file size, line count), each line (number, allowed or the refusal reason, the parser's return value, the output bytes), the end (lines run, refused, log bytes, status) and each card error |
| A9 | The runner works the same with Debug Log On and Off (Off: no records, the log file is written) |
| A10 | A second run replaces the log. Choosing the row while a run is going on starts nothing |
| A11 | A power-off during a run: the next start is normal and runs nothing |
| A12 | Shutter: a script with `ui key skey 256 0`, `ui key skey 257 0`, `ui key skey 257 1`, `ui key skey 256 1` takes one picture, and the shutter count (`sdk api l06`, RELEASE) goes up by one. Allowed only if the code or the lab shows it (section 4); the camera run settles it |
| A13 | Everything else is `snap-focus`: the menu crawl differs only in the new row and the Firmware label; no byte between the shutter press and the end of the card write differs |

## 2. Decisions
