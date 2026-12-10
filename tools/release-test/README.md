# Release test

The camera test of a release build. The release plan in `docs/release-tests/NAME.md` names its criteria; these files
run them.

| File | Use |
|---|---|
| `release-1.src` to `release-3.src` | The three camera scripts. Stage each with `uv run epm2mod script stage FILE CARD --build NAME --disable-ibis`; release-2 also needs `--looks EPM2LOOK.BIN` |
| `host/arm-1.txt` to `arm-3.txt`, `host/after.txt` | The cable scripts before and after each run: they read the settings, the shutter count and the label, and arm the run |
| `host/help-on.txt` | The cable script before run 1 that turns menu help On, so the help box of stop 6 can open |
| `expected.json` | What each run may change: pictures, settings and files |
| `release_check.py` | The host checks (HLP, STK, LOOK, SHUT, SETS, CARD, LOG, RAW) on the run folders and the emulator's replay |

After the runs: `uv run epm2mod script read EPM2LOG.BIN SOURCE --build NAME --disable-ibis` for each run, then
`uv run epm2mod release record NAME --read FILE ... --firmware E1019999.BIN`. The background is in
`experiments/2026-12-09-release-test/NOTES.md`.
