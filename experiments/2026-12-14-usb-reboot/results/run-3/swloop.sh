#!/bin/zsh
# 10 alternations MTP->Storage->...->MTP; reads 82, 447, 31, 19 after each; stops at the first failure.
export PATH=$HOME/.local/bin:/opt/homebrew/bin:$PATH
pid() { ioreg -p IOUSB -w0 -n E-PM2 -r -l | grep -m1 '"idProduct"' | grep -o '[0-9]*$'; }
cd ~/usb-probe/buildtest
for k in 1 2 3 4 5 6 7 8 9 10; do
  t0=$(python3 -c 'import time;print(time.time())')
  if (( k % 2 )); then
    echo "== $k mtp->storage $(date +%T)"
    uv run --no-sync epm2mod camera usb-switch storage 2>&1; rc=$?
    t1=$(python3 -c 'import time;print(time.time())'); echo "RC $rc product $(pid) wall $(python3 -c "print(round($t1-$t0,1))") s"
    [ $rc = 0 ] && [ "$(pid)" = 302 ] || { echo "STOP"; break; }
  else
    echo "== $k storage->mtp $(date +%T) (reads in Storage first)"
    n=sw$k; rm -f ~/usb-live/out/$n.log; echo usbreboot > ~/usb-live/in/$n.dir; cp /tmp/st2mtp.txt ~/usb-live/in/$n.tmp; mv ~/usb-live/in/$n.tmp ~/usb-live/in/$n.txt
    for i in $(seq 120); do grep -q "^exit" ~/usb-live/out/$n.log 2>/dev/null && break; sleep 0.5; done
    grep -E "^> app Get|^value|expect|status|exit" ~/usb-live/out/$n.log | paste - - | head -20
    ok=0; for i in $(seq 120); do [ "$(pid)" = 303 ] && { ok=1; break; }; sleep 0.5; done
    [ $ok = 1 ] || { echo "STOP: not back as MTP"; break; }
    for try in 1 2 3; do r=$(uv run --no-sync python /tmp/mtpread.py 2>&1 | tail -1); [[ $r == READ* ]] && break; sleep 2; done
    t1=$(python3 -c 'import time;print(time.time())'); echo "$r"; echo "product $(pid) wall to first MTP read $(python3 -c "print(round($t1-$t0,1))") s"
    [[ $r == READ* ]] || { echo "STOP: no read"; break; }
  fi
done
echo "LOOP END $(date +%T)"
