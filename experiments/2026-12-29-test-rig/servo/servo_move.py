"""Move the ON/OFF servo (hardware PWM on GPIO18) slowly to a pulse width: servo_move.py US [US_PER_STEP]. 2 us each 40 ms."""
import sys, time
D = "/sys/class/pwm/pwmchip0/pwm0/duty_cycle"
want, step = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 2
assert 1200 <= want <= 1800, "outside 1200 to 1800 us"
now = int(open(D).read()) // 1000
while now != want:
    now += max(-step, min(step, want - now))
    with open(D, "w") as f: f.write(str(now * 1000))
    time.sleep(0.04)
print("at", now, "us")
