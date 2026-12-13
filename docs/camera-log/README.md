# Camera log

Every flash on real E-PM2 hardware gets a log file here named `YYYY-MM-DD-BUILD.md`. All timestamps are in UTC.

Camera body: Olympus PEN E-PM2 (initially on body firmware 1.6 and lens 1.1).

Create the file before flashing with result **Candidate, not flashed.** and record the outcome after flashing. `tools/freespace.py` and `epm2mod release` read every file in this folder.

| Date (UTC) | Build | sha256 | Result |
|---|---|---|---|

## Records that CI checks

CI refuses a pull request that adds or edits a camera script or a release test plan without a record of its camera
run. These files need a record:

- `tools/release-test/**/*.src` (camera scripts)
- `tools/release-test/host/*.txt` (cable scripts)
- `docs/release-tests/*.md` (release test plans)

After the camera run, add one line per file to an entry here. A person or a tool can write it:

```text
Tested: tools/release-test/release-1.src SHA256 PASS commit 1a2b3c4
```

The line holds three fields:

1. The path of the file from the repository root.
2. The `sha256sum` of the file as the pull request leaves it.
3. PASS or FAIL.

Any text after PASS or FAIL is free. Add the commit or the run there.

The same check refuses a build with `camera_tested` if no row here names its sha256 with a pass. A pass is a result
of OK, Pass or Works. It also refuses a new camera proof in a document if that proof names no record here or in
`docs/release-tests/`. To run the check before a pull request, use `uv run python tools/camera_evidence.py`.
