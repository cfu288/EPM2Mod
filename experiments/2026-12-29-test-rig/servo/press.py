"""Press ON/OFF with the rig's servo: press.py TIMES [DOWN_US]. Rest 1450 (at 1363 the button stayed down), contact about 1346, click 1327 (calibrated 2026-12-29)."""
import sys, time
D = "/sys/class/pwm/pwmchip0/pwm0/duty_cycle"
REST, DOWN = 1450, int(sys.argv[2]) if len(sys.argv) > 2 else 1300
assert 1280 <= DOWN < REST
def to(want):
    now = int(open(D).read()) // 1000
    while now != want:
        now += max(-5, min(5, want - now))
        with open(D, "w") as f: f.write(str(now * 1000))
        time.sleep(0.02)
try:
    for _ in range(int(sys.argv[1])):
        to(DOWN); time.sleep(0.4); to(REST); time.sleep(1.6)
finally:
    to(REST)
