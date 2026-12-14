#!/bin/sh
# Print each change of the camera's USB product id (07b4:012e Storage, 07b4:012f MTP, none) for SECONDS (default 30).
end=$(( $(date +%s) + ${1:-30} )); last=start
while [ "$(date +%s)" -lt "$end" ]; do
  now=$(lsusb -d 07b4: | sed -n 's/.*ID 07b4:\(....\).*/\1/p' | head -1); now=${now:-none}
  [ "$now" != "$last" ] && echo "$(date +%T.%N | cut -c1-12) $now" && last=$now
  sleep 0.2
done
echo "$(date +%T) end: $last"
