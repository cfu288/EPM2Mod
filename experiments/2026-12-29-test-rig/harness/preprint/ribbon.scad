// Echo the Pi camera ribbon's numbers as one JSON line: its length at the planned arm setting and over the whole
// adjustment range, the service loop, and the direction it leaves each connector. Run by preprint.py.
include <../harness.scad>
L = [for (az = [arm_z_min() : 5 : arm_z_max()], r = [40 : 3 : arm_len - 21], t = [-5 : 5 : 65]) [rb_len(az, r, t), az, r, t]];
function mx(v, i = 0, b = [0]) = i == len(v) ? b : mx(v, i + 1, v[i][0] > b[0] ? v[i] : b);
function mn(v, i = 0, b = [1e9]) = i == len(v) ? b : mn(v, i + 1, v[i][0] < b[0] ? v[i] : b);
ex = rb_slack(arm_z, arm_reach, tilt);
pi = rb_pi(arm_z - rb_drop, ex);
m = rb_mod(arm_z, arm_reach, tilt);
echo(str("RIBBON{\"buy\":", rb_buy, ",\"nominal\":", rb_len(arm_z, arm_reach, tilt), ",\"max\":", mx(L), ",\"min\":", mn(L), ",\"poses\":", len(L),
  ",\"loop\":", ex, ",\"pi_out\":", pi[1] - pi[0], ",\"mod_in\":", m[len(m) - 1] - m[len(m) - 2],
  ",\"mod_axis\":", rot_x(tilt, [0, 0, 1]), ",\"pi_conn_y\":", pi_y + pi_l / 2, ",\"mast_front_y\":", mast_y - 15,
  ",\"clip_top\":", arm_z - rb_drop + 11, ",\"arm_bottom\":", arm_z - 6, "}"));
