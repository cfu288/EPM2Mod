// Stiffness check bodies (preprint/stiffness.py): one body per run, source frame (not mirrored), the horn fit closed so
// each horn is bonded to its servo and its lever. Echoes the load points as one JSON line.
include <../harness.scad>
part = "none";
mirror_out = false;
horn_fit = 0;
n = "";
ONF = [[0, 0, 1, on_face], [-cos(on_phi), -sin(on_phi), 0, on_sy], [-sin(on_phi), cos(on_phi), 0, on_sz]];
// v4.2 load points: the nose tip on the plunger's head (lever at first touch), the head's top and the tip at the stop
echo(str("FEA{\"on_tip\":", on_tipw, ",\"on_shaft\":", [on_face, on_sy, on_sz],
  ",\"head_top\":", [pl_c[0], pl_c[1], bush_top + pl_head_t], ",\"pl_tip\":", [pl_c[0], pl_c[1], btn_top - stop_on],
  ",\"stop_on\":", stop_on, ",\"on_rtip\":", on_rtip, ",\"cam_top\":", cam_top, ",\"cam_rear\":", cam_rear, ",\"cam_right\":", cam_right, ",\"foot_z\":", 5, "}"));
function on_lever_frame_m() = ONF;
// the plunger at the stop (its head on the bushing), its body 3.5 mm across so it stays apart from the 6.3 mm bore in the
// 1 mm cells (a thinner body is softer: conservative); bonded to the cap only where its head lies on the bushing
module plunger_fea() translate([pl_c[0], pl_c[1], btn_top - stop_on]) {
    cylinder(d = 3.5, h = pl_len + eps, $fn = 24);
    translate([0, 0, pl_len]) cylinder(d = pl_head_d, h = pl_head_t, $fn = 48);
}
// the SG90 for the stiffness check: tabs, boss and body ends as drawn (the ends sit on the mount, no gap), the body 1.5 mm
// narrower at its sides (its 0.2 mm fit in the window would otherwise bond them in the voxel model), and the horn
module servo_fea(bot, sy, sz, dir, F, hang) {
    translate([bot, sy, sz]) multmatrix([[0, 0, -dir, 0], [0, dir, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]]) {
        translate([-sg_shaft, -sg_w / 2 + 1.5, 0]) cube([sg_l, sg_w - 3, 22.7]);   // full length: its ends bear on the mount (zero gap), its sides do not (0.2 mm fit)
        translate([-sg_shaft - (32.2 - sg_l) / 2, -sg_w / 2, sg_tab_z]) cube([32.2, sg_w, 2.5]);
        cylinder(d = 7, h = sg_lever_h - horn_t / 2 - (horn_h - horn_t));
    }
    // the horn, solid (no holes): its hub on the boss and its arm in the lever's tunnel, overlapping both by 0.05 mm so
    // the body is one closed solid (a cell test needs a closed mesh)
    multmatrix(concat(F, [[0, 0, 0, 1]])) rotate(hang) translate([0, 0, lv_mid - horn_t / 2]) {
        translate([0, 0, horn_t - horn_h - 0.05]) cylinder(d = horn_hub_d, h = horn_h + 0.05);
        hull() { translate([0, -horn_w / 2]) cube([eps, horn_w, horn_t]); translate([horn_len - horn_w_tip / 2, 0]) cylinder(d = horn_w_tip, h = horn_t, $fn = 24); }
    }
}
module clip() intersection() { children(); translate([-500, -500, 5]) cube(1000); }   // the Gridfinity feet sit in the baseplate: fixed at Z 5
if (n == "camera_plate") clip() camera_plate();
else if (n == "lever_onoff") lever_onoff_placed();
else if (n == "servo_onoff") servo_fea(on3_bot, on3_ys, on3_zs, -1, on_lever_frame_m(), on_hang);
else if (n == "cap") { cap(); onoff_insert(0); }   // v5: the insert, locked, is part of the stop path
else if (n == "plunger") plunger_fea();
else if (n == "top_frame") top_frame();
else if (n == "none") { }
else assert(false, str("unknown body ", n));
