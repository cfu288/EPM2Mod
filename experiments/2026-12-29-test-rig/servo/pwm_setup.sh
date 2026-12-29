#!/bin/sh
# Start the Pi's hardware servo signal on GPIO18 at the rest position. Run it on the Pi after each restart.
set -e
P=/sys/class/pwm/pwmchip0
[ -d $P ] || { sudo dtoverlay pwm pin=18 func=2; sleep 1; }
[ -d $P/pwm0 ] || { echo 0 | sudo tee $P/export >/dev/null; sleep 1; }
[ "$(cat $P/pwm0/period)" = 20000000 ] || echo 20000000 | sudo tee $P/pwm0/period >/dev/null
echo 1450000 | sudo tee $P/pwm0/duty_cycle >/dev/null
echo 1 | sudo tee $P/pwm0/enable >/dev/null
