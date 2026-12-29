// Fit check: the intersection of two bodies in their assembled positions (source frame). Empty means no overlap.
// Run by check_release.py:  openscad -D 'a="camera_plate"' -D 'b="ref_camera"' -o out.stl release/check.scad
include <../harness.scad>
a = "";
b = "";
module body(n) {
    if (n == "camera_plate") camera_plate();
    else if (n == "ref_lens") lens(57, 22);
    else if (n == "cap") cap();
    else if (n == "fit_onoff") fit_onoff();
    else if (n == "onoff_insert") onoff_insert(0);   // cap v5: the centred insert in its pocket
    // 6b probes: thin bars from ON/OFF's centre outward, in the cap's platform and in fit_onoff's plate
    else if (n == "probe_cap_xm") box([onoff_x - 15, onoff_x], [onoff_y - 0.1, onoff_y + 0.1], [cap_z0 + 0.9, cap_z0 + 1.1]);
    else if (n == "probe_cap_xp") box([onoff_x, onoff_x + 15], [onoff_y - 0.1, onoff_y + 0.1], [cap_z0 + 0.9, cap_z0 + 1.1]);
    else if (n == "probe_cap_ym") box([onoff_x - 0.1, onoff_x + 0.1], [onoff_y - 15, onoff_y], [cap_z0 + 0.9, cap_z0 + 1.1]);
    else if (n == "probe_cap_yp") box([onoff_x - 0.1, onoff_x + 0.1], [onoff_y, onoff_y + 15], [cap_z0 + 0.9, cap_z0 + 1.1]);
    // fit_onoff is a measuring plate centred on fo_c (2026-12-18): probe its window from fo_c, near its top face (the underside is relieved toward the hot shoe)
    else if (n == "probe_fit_xm") box([fo_c[0] - 10, fo_c[0]], [fo_c[1] + 1.5, fo_c[1] + 1.7], [fo_z1 - 0.5, fo_z1 - 0.3]);
    else if (n == "probe_fit_xp") box([fo_c[0], fo_c[0] + 10], [fo_c[1] + 1.5, fo_c[1] + 1.7], [fo_z1 - 0.5, fo_z1 - 0.3]);
    else if (n == "probe_fit_ym") box([fo_c[0] + 1.5, fo_c[0] + 1.7], [fo_c[1] - 10, fo_c[1]], [fo_z1 - 0.5, fo_z1 - 0.3]);
    else if (n == "probe_fit_yp") box([fo_c[0] + 1.5, fo_c[0] + 1.7], [fo_c[1], fo_c[1] + 10], [fo_z1 - 0.5, fo_z1 - 0.3]);
    else if (n == "top_frame") top_frame();
    else if (n == "bolts_cage") { bolts_cage(); bolts_cage_cap(); }
    else if (n == "lever_onoff") lever_onoff_placed();
    else if (n == "plunger") plunger();
    else if (n == "ref_camera") camera_body();
    else if (n == "ref_features") camera_features();
    else if (n == "ref_door") door_open();
    else if (n == "pi_bin") pi_bin();
    else if (n == "cam_mast") cam_mast();
    else if (n == "cam_arm") cam_arm();
    else if (n == "cam_head") cam_head_placed();
    else if (n == "cam_bar") cam_bar_at();
    else if (n == "ref_pi") pi_board();
    else if (n == "ref_cam_module") cam_module();
    else if (n == "bolts_cam") bolts_cam();
    else if (n == "elec_bin") elec_bin();
    else if (n == "rb_clip") rb_clip();
    else if (n == "ref_ribbon") ribbon();
    else if (n == "ref_usb_plug") usb_keepout();
    else if (n == "ref_breadboard") breadboard();
    else if (n == "ref_relay") relay_board();
    else if (n == "ref_servo_onoff") servo_onoff();
    else if (n == "ref_lens_keepout") lens_keepout();
    else if (n == "ref_tripod_access") tripod_access();
    else if (n == "bolts_levers") bolts_levers();
    else assert(false, str("unknown body ", n));
}
if (a == "onoff_echo") echo(onoff = [onoff_x, onoff_y, onoff_ux, onoff_uy, onoff_uf, onoff_d, pl_tip_r, pl_bore, pl_d, bush_r, on_rtip, fo_c[0], fo_c[1]]);
else intersection() { body(a); body(b); }
