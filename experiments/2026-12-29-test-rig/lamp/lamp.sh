#!/bin/sh
# Switch the lamp on GPIO17 (pin 11; ground on pin 9): lamp.sh on|off
case "$1" in on) pinctrl set 17 op dh ;; off) pinctrl set 17 op dl ;; *) echo "use: lamp.sh on|off" >&2; exit 2 ;; esac
pinctrl get 17
