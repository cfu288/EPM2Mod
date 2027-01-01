#!/bin/sh
# launch.sh for menubar-check: record the arguments, then run the fake server as launch.sh runs start.sh, with its pid
# in server.pid. EPM2MOD_SUPPORT is the folder, EPM2MOD_RECORD where the records go.
echo "$*" >> "$EPM2MOD_RECORD/launches"
echo $$ > "$EPM2MOD_SUPPORT/server.pid"
# not exec: as launch.sh, this script stays the pid in server.pid, with its arguments
/usr/bin/python3 "$(dirname "$0")/fake-server.py" "$@"
