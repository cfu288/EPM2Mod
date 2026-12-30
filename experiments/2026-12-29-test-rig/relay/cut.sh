#!/bin/bash
# cut.sh SECONDS...: cut the wire for each time in turn; every line has the kernel's clock
up() { read -r u _ < /proc/uptime; echo "$u"; }
trap 'pinctrl set 27 op dl' EXIT
start=$(up)
for s in "$@"; do
  echo "$(up) cut for $s s"; pinctrl set 27 op dh; echo "$(up) relay on"; sleep "$s"
  echo "$(up) still cut: $(cat /sys/bus/usb/devices/1-1/devnum 2>/dev/null || echo gone)"
  pinctrl set 27 op dl; echo "$(up) relay off"; sleep 20
  echo "$(up) after: $(cat /sys/bus/usb/devices/1-1/devnum 2>/dev/null || echo gone)"
done
sudo -n dmesg | awk -v s="$start" '{t=$0; sub(/^\[ */,"",t); if (t+0>=s-1) print}' | grep -E "usb 1-1: (USB|new)|brcm"
