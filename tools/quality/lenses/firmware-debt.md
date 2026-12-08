# Firmware debt

## Question

Where does the firmware work carry debt that will cost a flash, code space or a wrong build later?

## Paths

- `gen/`, `data/specs/`, `data/builds/`, `data/pinned-build.json`, `data/logdict/`
- `tools/space-ledger/`, `tools/freespace.py`, `docs/reference/code-space-map.md`, `TODO.md`

## Evidence a finding needs

Read the build description that `data/pinned-build.json` names and the specs it lists. A spec is a JSON file of
operations, each with an offset and new bytes. A short script that reads the JSON is a light command. Do not
build firmware and do not start the emulator.

Look for these, each with the spec names, offsets and byte counts.

- Stacked patches. Two or more specs of one build write the same bytes.
- Code space. The bytes each feature adds, by load range. `TODO.md` ("Foundations") says new code goes in
  segment 2 or 3 and the kernel range gets nothing new. A mistake in the kernel range or segment 1 costs most.
- Hooks. A jump placed on a stock path that runs often, and investigation code left in a feature.
- Generators. A spec of the pinned build that no script under `gen/` writes, or that `gen/run.sh --check` does
  not compare.
- Log events. An event with no limit on how often it fires, or a feature with no events.
- Tables that several generators each write in full to add one row.

## Do not report

- Superseded specs. The conventions keep them.
- A rework of camera-tested code for tidiness alone. Working firmware stays as it is.
- Anything that needs a camera to verify, as fact. Label it unknown and give the smallest probe.

## Examples of a true finding

- Three specs of the pinned build write the same 8 bytes of the log's build id, and each commits a full copy of
  the event dictionary.
- Five generators have each written the whole Custom Menu table again to add one row.
