#!/bin/sh
# Check that the firmware checks (firmware.yml) passed on a commit when it was pushed to main, for the release workflow.
#   checked.sh COMMIT
# Exit 0: they passed. Exit 1: they failed, still run, or never ran on this commit.
set -eu
COMMIT=${1:?usage: checked.sh COMMIT}
# The newest run counts: a run that is started again keeps its number and takes the new result.
result=$(gh run list --workflow firmware.yml --branch main --event push --commit "$COMMIT" --limit 1 \
  --json status,conclusion --jq '.[] | "\(.status) \(.conclusion)"')
if [ "$result" != "completed success" ]; then
  echo "::error::Not ready: the firmware checks of $COMMIT on main: ${result:-no run}. Release a commit on which they passed."
  exit 1
fi
echo "The firmware checks passed on $COMMIT."
