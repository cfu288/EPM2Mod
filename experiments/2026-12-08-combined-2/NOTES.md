# combined-2: the card runner with navigation keys, a host-side script check and a flush at the end (2026-12-08)

A test build, **not for a release**. combined-1 with a changed card runner only (`gen/card-runner/`); label
**2026.12.28** (no build description on any local branch or worktree uses it). Labels: **V** verified (firmware bytes,
a lab run named here), **I** inferred, **U** unknown.

## 1. Owner decisions recorded here

| Date | Decision |
|---|---|
| 2026-12-08 | Allow the navigation keys in the card runner, "but would need to test with a log"; each script is checked before it goes to the camera |
| 2026-12-08 | Code only in `sdk api` handlers of p, m, n, T (unchanged rule of combined-1); the runner never goes into a release |
| 2026-12-08 | (coordinator) #50 passed by hand on combined-1 (`build/fw-test/combined-1/run3/`): the #50 script is kept only as far as it works, as the key-navigation test |

## 2. What changed against combined-1

Every byte that differs is the runner's or the label's (`scripts/bindiff.py` of combined-1: 3,536 card-runner, 1
build-label). No menu data changed, so the menus are combined-1's.

| Change | Why | Evidence |
|---|---|---|
| Navigation keys OK, ▲ ▼ ◀ ▶, MENU, INFO allowed as `app evstat` press and release words only (`allow.py` NAV_KEYS) | In a run in the lab `app key m` sends the press alone: the mode screen opened, closed and opened again (the key repeats). `ui key skey` of MENU or an arrow did not act as a hand press either. `app evstat 20000xx` then `20100xx` gave one press and one release, and walked MENU, SETUP, OK, Shooting Menu 2, Bracketing, ART BKT, its picker and back as a hand does | V lab (the runs of section 4) |
| The shutter halves and Fn as before; the movie key, `app key` but Fn, `ui key okey` and `ui key skey` of the navigation keys stay out | one route per key | unit test `test_navigation_keys_by_evstat` |
| `cmd_line` logs the GUI state before each line (the field `value`; for a wait line still the ms) | each key line is tied to the state it produced: the next line's value | V lab: `script.py compare` of a lab log, 40 lines, no divergence |
| After a run the runner runs the log flush at once (EPM2LOG.BIN), after EPM2CMD.LOG and `cmd_end` | camera run 2 of combined-1 lost its log: USB was plugged in while the run still held the flush | V lab: EPM2LOG.BIN with `cmd_end` written 4 s after the run, with no menu visit |
| 200 lines per script (was 64) | two lines per key press | counters are u8 |
| Setting 22 (RAW) not added | run 2 showed RAW was not the cause; not needed | |

The texts S_NOFILE, S_TOOBIG and S_NOLV moved to sections .rx and .rc for space. Sections: .rp 3,548 of 3,608 B,
.rc 1,038 of 1,131, .rn 815 of 868, .rx 344 of 392, the rest as combined-1. Dictionary
`data/logdict/events-bb1ec768f6f087d4.json`.

## 3. The script check (`gen/card-runner/script.py`)

`check` runs the script by the runner itself on `build/combined-2.BIN` in the lab (`replay.mjs`: the owner's arm by
the row, MENU until live view, a screenshot and the GUI state at every `cmd_line`), twice: from the lab state, and after
a walk that leaves Shooting Menu 2 and Bracketing at other rows. It refuses the script when a line is one the camera
refuses, the run does not end with status 0, the lab stops, a screen is in `destructive.json`, a card file other than
EPM2CMD.LOG and EPM2LOG.BIN changes or goes, a Myset bank changes, a setting differs at the end from its value before,
the two runs' screens differ, or the screens differ from `SCRIPT.expect.json` (written by `--record` after the
screenshots were looked at). `stage` refuses to copy a script that fails. `compare` prints the camera's GUI state before
each line beside the expectation and the first divergence.

`destructive.json` (`script.py blocklist`, screenshots looked at): Card Setup's list, the Format Yes/No screen, the
Reset/Myset page on Reset, Reset's Full/Basic, Myset1's and Myset2's Set/Reset. Not in it (U): Pixel Mapping, the
Firmware screen, RAW Data Edit's prompts; for these only the effect checks (card files, banks, settings) stand.

Limits: the screen hash is the lab's frame; the camera log has only GUI states, and the menu screens share 0x5701, so a
wrong row inside a menu shows on the camera only in the screens, not in the log (I). The lab menu kept no row memory
across leaving the menu (both runs equal); the camera's is U.

## 4. Lab results (V)

| Run | Result |
|---|---|
| `scripts/keynav.src` (EPM2CMD-keynav.TXT): MENU, SETUP, OK, Shooting Menu 2, Bracketing, ART BKT row, its picker, MENU ×3 to live view, MENU (mode screen) | check PASS in both runs: 57 lines, status 0, 15 screens, the same in both; 406 and 111 unchanged; ends on the mode screen (0x5701) |
| The #50 script with ART BKT and its entries set through the menu | the walk to ART BKT On worked with 0.6 s waits (406 0 -> 1 by OK); a 2-item picker opens on its value and an arrow toggles it; without waits between keys the GUI took no key. With waits the whole #50 script is 4.5 KB, over the 4,096 B the runner reads: not built further (coordinator, #50 passed by hand) |
| The arm in the lab | a MENU pressed after live view shows reaches the run (the run starts at live view): the sheet says hands off after the last MENU |

## 5. The #40 script: not built

Saving and restoring the owner's Myset1 and Myset2 cannot be done safely by a script: (1) no allowed shell line reads a
whole Myset bank (`app show modeinfo` is HANG class; the log's `myset_vals` hold 14 values of a bank); (2) the runner
writes only the literal values of the allow-list, never a value read in the run, so it cannot write back unknown
values; (3) restore by recall then Set needs a free bank, and Myset3 and Myset4 may hold the owner's settings; a menu
recall also keeps the current mode. Ways open: run #40 by hand as in combined-1's sheet with the owner's consent to
overwrite Myset1 and Myset2, or use Myset3 and Myset4 after `sdk api B22 2` and `B22 3` (lab evidence needed for those
arguments) show them unused, and clear them at the end: a change of the test that needs the owner's decision.

## 6. Checks (2026-12-08)

| Check | Standard | Disable IBIS |
|---|---|---|
| `uv run epm2mod make combined-2` | `55b4eb2828a4327a40d49a688f707a6df82050d1de98d807beb047d974cebcb0`, boot-test PASS, update-path-test PASS | `e4800a040a951ee2653781798bd37927a7ece329e12f84a369862c7d05653813`, PASS, PASS |
| `tools/freespace.py check` | PASS | PASS |
| `emulator/hookcheck.py` | 62 transfers, 0 new | |
| unit tests (438) | OK | |
| `epm2mod generate --check` | 0 | |
| menu crawl | not run: no menu byte differs from combined-1 (section 2) | |
| runner lab cards of combined-1 (`round2.sh`) | not run again (U for the changed lines); the keynav runs cover the check, the run and the log | |
