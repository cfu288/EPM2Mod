// E-PM2 test harness v4.2 (2026-12-14): one SG90 presses ON/OFF through a plunger in a bushing on the cap; the OK side is gone
// (firmware updates, USB mode and keys now run over the cable). Before v4.2: two SG90s pressed OK and ON/OFF directly with a rounded nose on a long, solid lever. Each
// shaft lies close to the plane through the nose tip at right angles to the button, so the nose moves almost straight
// onto the button. An M3 stop screw in each lever lands on the cap (which locates on the camera body) 0.3 mm past the
// button's click: the hard stop. Every other button stays free for a fingertip. M3 screws only. See PLAN.md, PREPRINT.md.
//
// Source frame (all numbers in mm). It is the MIRROR IMAGE of the real camera (found 2026-12-10, manual p. 8-9):
//   origin X,Y = centre of the camera's 1/4"-20 tripod socket.
//   +X toward the camera's right end (grip, ON/OFF, OK), +Y toward the screen side, Z up from the table.
//   Every body is exported through mirror([1, 0, 0]) (mirror_out), so the STLs are the real thing.
// Camera numbers below are "camera frame": Z measured up from the camera's bottom face.

part = "assembly";
mirror_out = true;  // export the real (mirrored) geometry; false shows the source frame
flex_pre = 0;       // flexure preload drawn on the cap: 0 in the assembly (bent to contact), cap_pre in the print file

/* ---------- camera body, measured (PLAN.md) ---------- */
cam_left    = 53.6;  // socket centre to left end
cam_right   = 56.4;  // socket centre to right end
cam_front   = 6.8;   // socket centre to front face, at the bottom (inferred)
cam_rear    = 21.4;  // socket centre to rear face, at the bottom (28.2 depth - 6.8)
cam_h       = 64.2;  // body height, manual
grip_depth  = 34.3;  // top: front of the grip to the rear face (photo ae37085e)
grip_x      = [30, 56.4]; // grip along X (inferred from manual p. 8)
// strap lugs, envelopes from the phone scan 2026-12-10 (+-1.5): [X from the end face out], [Y], [Z from the bottom]
lug_r       = [8.6, [-3.7, 7.2], [45.3, 57.5]];   // right end (ON/OFF side), a wrist strap may hang from it
lug_l       = [5.7, [-3.5, 14.0], [39.0, 56.2]];  // left end
door_x0     = 7.4;   // battery door hinge edge: socket radius 3.2 + 4.2 (owner)
door_len    = 42;    // battery door length (owner)
door_ledge  = 2.0;   // floor at the far end of the door well: the open door's free end rests on it
door_ledge_l = 6;

/* ---------- buttons and screen: OK measured (PLAN.md); the rest estimates from the head-on photo 7a7ee9fb (V3-LOOP-BRIEF.md) ---------- */
// e = from the right end, b = from the bottom, r = from the rear face. Uncertainty in the comment.
function at_end(e) = cam_right - e;
function at_rear(r) = cam_rear - r;
ok_x        = at_end(11.0);  // OK and arrow pad centre: measured on photos acb2199f and fe21c6ee (+-0.5), PLAN.md
ok_z        = 19.5;          // caliper in acb2199f: ring edge 27.2 from the bottom, minus the 7.6 ring radius; 7a7ee9fb 19.5 (+-0.4)
ok_proud    = 1.5;           // OK top above the rear face (inferred, +-1)
ok_d        = 5.4;           // photo c4b7cff3
ring_d      = 15.2;          // arrow pad, photo fe21c6ee
arrow_r     = 5.2;           // arrow press points from the OK centre (inferred: middle of the ring)
info_c      = [at_end(16), 34];  // INFO (+-2), d 5
menu_c      = [at_end(15), 7];   // MENU (+-2)
movie_c     = [at_end(25), 60];  // Movie (+-2)
play_c      = [at_end(99), 59];  // playback (+-2)
erase_c     = [at_end(90), 59];  // erase (+-2)
back_btn_d  = 5;
lcd_w       = 66;            // 16:9 active area (+-2)
lcd_h       = 37;
lcd_c       = [-4.5, 27];    // centre: X from the socket, Z from the bottom (+-2)
fn_c        = [at_end(9), at_rear(13)];        // LIVE GUIDE/Fn on the top (+-1.5), d 5.7
fn_d        = 5.7;
shutter_c   = [at_end(21), at_rear(18.4)];     // shutter: d 8 in a 10.7 ring; Y from the phone scan 2026-12-10 (+-1), photo ae37085e agrees (was 16, brief)
shutter_d   = 8;
shutter_ring = 10.7;
onoff_x     = shutter_c[0] - 15.15; // ON/OFF centre from the shutter, 2026-12-20: go/no-go plate 1 on the camera (86d2931c) read the bezel 0.75 mm toward the shutter of 15.9 (PLAN.md, "Go/no-go plate on the camera"); was at_end(35.6)
onoff_y     = shutter_c[1] + 2.45;  // 2.45 behind the shutter (2.4 + 0.05 from the same photo); was at_rear(15.3)
onoff_ux    = 1.4;           // the photo measurement's uncertainty along X ...
onoff_uy    = 1.2;           // ... and along Y
onoff_uf    = 0.5;           // what fit_onoff leaves: an offset over this shows as an uneven bezel ring in its hole
onoff_d     = 4.5;           // button (inferred), in a 6.3 bezel (photo b6bb6760)
onoff_bezel = 6.9;           // 2026-12-19: four photos at the 12 mm ring's scale (PLAN.md, "Go/no-go plate"); was 6.3
onoff_top   = cam_h + 0.5;   // top of ON/OFF, camera frame (inferred)
shoe_x      = [at_end(54) - 24, at_end(54)];  // hot shoe: right side 54 from the end, 24 wide (+-2)
shoe_y      = [-2, 16];      // (inferred: ISO 518 length 18, middle of the top plate)
shoe_h      = 4;
thumb_e     = [0, 18.8];     // rubber thumb rest: from the right end (photo 7a7ee9fb, measured from INFO and OK, +-1.5)
thumb_b     = [40.8, 53];    // ... from the bottom (+-1.5)
thumb_h     = 1.5;           // ... proud of the rear face (inferred, +-1)
finger_d    = 15;            // R13: fingertip cylinder along each free button's normal
finger_l    = 20;            //      as long as a fingertip's first joint

/* ---------- Gridfinity and camera plate ---------- */
gf_pitch    = 42;
seat_gap    = 0.4;
lip_h       = 4;
lip_t       = 4;
fence_x     = [-50, -31];
fence2_x    = [31, 50];
plate_slab  = 8;     // v3 loop: +2 mm, so the dummy-battery cable has 5.3 mm over the baseplate rim (was 3.3)
deck_x1     = door_x0 - 1;
cp_cx       = 0;
door_w      = 17.35;
well_margin = 0.5;
well_far    = 8;    // extra well length past the door's free end: the printed plate stopped the door opening (owner, 2026-12-12)
well_back   = cam_front + cam_rear + 1 - door_w - seat_gap - well_margin; // the well spans the whole camera depth: the door starts
                    // behind the front face (caliper photo 6927c76f), and the printed v3 plate held it shut (owner, 2026-12-11)
cable_w     = 14;   // passes the coupler's 5.5 x 2.1 mm barrel plug and jack, not only the cable (owner, 2026-12-12)
cable_roof  = -1;   // no roof: the slot is open from above, so the cable drops in with the plate in place and no plug size matters
cp_cy       = -cam_front - seat_gap - lip_t - 0.5 + (gf_pitch - 0.5) / 2;
tripod_d    = 6.6;
head_d      = 12;
skin        = 4.5;
sock_y      = [0, 3.8];  // tripod socket Y: 0 from the bottom photos (inferred), 3.8 from the phone scan 2026-12-10 (+-1.5); the screw hole is a slot over both, the stop and fences locate the camera
module sock_slot(d, h) hull() for (y = sock_y) translate([0, y, 0]) cylinder(d = d, h = h);

/* ---------- servo block (1 x 1, right column, behind the camera plate) ---------- */
blk_slab    = 2;
wall_t      = 4;
up_x        = [24, 52];     // upright
up_y        = 64;           // upright front face: behind the OK lever's sweep
rib_y1      = 71.3;
slot_x      = 43;           // both bracket slots: clear of the ON/OFF bracket plate, reachable with a hex key over the OK servo
ok_bolt_z   = [54, 62] + [1, 1] * (5 + plate_slab); // OK bracket screws, world Z: above the OK servo
on_bolt_z   = [78, 136] + [1, 1] * (5 + plate_slab);    // ON/OFF bracket screws, world Z: 58 apart, the v2.5 screw bar
adj         = 5;            // bracket slot travel each way
m3_tap      = 2.8;          // pilot for M3 screws that cut their own thread
tap_depth   = 8;

/* ---------- SG90 (Miuzei). Check every number against a delivered servo ---------- */
sg_l        = 23.1;  sg_w = 12.2; sg_pitch = 27.8; sg_hole_d = 1.8;
sg_tab_z    = 15.9;  // body bottom to underside of the tabs
sg_lever_h  = 30.0;  // body bottom to the middle of the horn arm
sg_shaft    = 6.0;   // shaft centre from the near body end
sg_fit      = 0.4;
sg_pilot_d  = 1.5;
// Stock single-arm horn (one in each SG90 bag). Vernier readings of the owner's photos 2026-12-11 (+-0.15): length 19.5
// tip to hub end, hub 6.95 across, total height 3.9 (the hub stands 2.6 past the arm), arm 1.30 (+-0.1). Read off the
// length photo at its own scale (19.0 px/mm, +-0.3): arm 4.5 wide at the hub, 3.7 at the tip; six 1.05 mm holes at
// 2.07 pitch, the first 4.6 from the shaft.
horn_hub_d  = 6.95;
horn_h      = 3.9;
horn_len    = 19.5 - horn_hub_d / 2;   // shaft centre to arm tip
horn_w      = 4.5;   horn_w_tip = 3.7;
horn_t      = 1.3;
horn_hole1  = 4.6;   horn_pitch = 2.07;  horn_hole_d = 1.05;  horn_holes = 6;
horn_fit    = 0.3;   // tunnel clearance in width and height: covers the +-0.15 readings

/* ---------- levers, cap ---------- */
on_click    = 0.5;   // button travel to the click (inferred; the stop screws adjust the stop by about +-1.5 mm)
ok_click    = 0.5;
stop_over   = 0.3;   // the stop ends the press this far past the click
lv_t        = 2 + horn_t + horn_fit + 4;   // lever thickness along the shaft: floor, horn tunnel, roof
lv_mid      = 2 + (horn_t + horn_fit) / 2; // middle of the horn tunnel from the servo-side face
lv_clamp_x  = 11;
lv_hw       = 5.0;   // lever half width round the horn tunnel: 2.6 mm walls
st_len      = 10;    // M3 x 10 stop screw through the lever's pad
st_out      = 2;     // its tip past the pad face at the nominal stop; turn it 1.5 mm either way to move the stop
cap_pre     = 1.5;   // flexure preload (bump past contact in the print file)

/* ---------- hardware ---------- */
m3_d        = 3.4;
bar_t       = 8;

/* ---------- Raspberry Pi Zero W bin, Pi camera arm (unchanged from v3) ---------- */
pi_l = 65; pi_w = 30; pi_hole_l = 58; pi_hole_w = 23; pi_y0 = 17; pi_stand_h = 5; pi_fix = "peg";
mast_y = 135; mast_x = -27; mast_t = 5; mast_h = 150; arm_t = 4; arm_len = 110;
arm_reach   = 44;
arm_z       = 102;
head_t      = 4;
tilt        = 55;
cam_bar_t = 7; cam_peg_d = 2.0; cam_fix = "peg";

/* ---------- cables and electronics ---------- */
usb_y = 7; usb_z = 32; usb_plug_l = 30; usb_bend = 20; usb_d = 4.5; clip_x = 64.2; clip_w = 8.6; // v4.1: clip beyond the camera's right end, on the camera plate's join to the right side frame (the OK lever's stop block is where it was)
bb_l = 82.5; bb_w = 55.5; relay_l = 34.7; relay_w = 22.0; elec_slab = 4; plate_t = 4;

$fn = 48;
eps = 0.01;

/* ---------- derived ---------- */
cam_z    = 5 + plate_slab;
cam_top  = cam_z + cam_h;
cp_w     = 3 * gf_pitch - 0.5;
cp_d     = gf_pitch - 0.5;
door_ledge_x0 = door_x0 + door_len + well_margin + well_far - door_ledge_l;
door_ledge_deg = asin(min(1, (cam_z - door_ledge) / door_len));
// where the open door comes to rest: on the ledge if its free end reaches it, else on the table (the camera plate of
// 2026-12-12 moved the ledge 8 mm out with the well's far end, past the free end)
door_open_deg = door_x0 + door_len * cos(door_ledge_deg) >= door_ledge_x0 ? door_ledge_deg : asin(min(1, cam_z / door_len));
row2_y   = cp_cy + gf_pitch;
okb_cx   = cp_cx;
onb_cx   = okb_cx + gf_pitch;
stop_x   = -cam_left - seat_gap;
fence_y  = -cam_front - seat_gap;
blk_top  = 5 + blk_slab;
grip_front = cam_rear - grip_depth;
ok_zc    = cam_z + ok_z;               // OK centre, world Z
ok_face  = cam_rear + ok_proud;

// cap: top platform over ON/OFF, rear bridge, right end plate with a back-pad column, two flexures
cap_z0   = cam_top + 1;                // underside of the platform and bridge (three 1 mm top pads)
cap_z1   = cam_top + 9.8;              // top face of the whole cap (its print bed face)
pf_x     = [3.7, 27.9];                // ON/OFF platform; +X edge at the shutter's fingertip zone (v5: 27.9, was 26.7, for the insert's flange)
pf_y     = [-6.6, 22.1];
end_x    = cam_right + 2;              // end plate inner face: 2 mm end pad
endp_y   = [grip_front - 3.1, 22];
bridge_y0 = 17;                        // rear bridge front edge: Fn's fingertip zone ends at 15.9
arm_y    = [22, 48.2];                 // (v3 OK arm; the column and the end plate still meet at arm_y[0])
arm_x1   = end_x + 4;                  // end plate outer face
col_x    = [end_x, end_x + 3];         // back-pad column behind the right end: clear of the right arrow's fingertip zone
col_y1   = arm_y[0] + 3;               // 3 mm deep
bpad_y1  = cam_rear + 4.6;             // back pads' back face

/* ---------- direct press ----------
   Each lever turns about its servo shaft, along X for both. The nose tip touches the button centre at lever angle 0.
   phi is the angle between the shaft-to-tip line and the button's face; the tip moves along the button's normal to
   within phi. The stop: the lever turns th past the first touch, the tip travels click + stop_over, and the lever's
   stop screw lands on the cap. Lever frames (local): x from the shaft to the tip, z along the shaft away from the servo
   (z = 0 is the servo-side face, the print bed face), u (local y, or -y for OK) away from the button. */
stop_on  = on_click + stop_over;
stop_ok  = ok_click + stop_over;
function th_stop(L, phi, d) = asin(d / L + sin(phi)) - phi;
// the stop screw's tip (u) whose leading edge (the shank's 1.2 mm radius, tilted by phi + th) lands on a plane d0 off
// the shaft along the press normal, at the stop
function st_tip(d0, xs, phi, th) = (d0 + xs * sin(phi + th)) / cos(phi + th) + 1.2 * tan(phi + th);

// v4.2 plunger (2026-12-14): a 6 mm plunger slides in an 8.8 mm bore through the cap's platform, straight over ON/OFF.
// Its tip rests on the button (its own weight, about 6 mN); the lever's nose pushes its head down; the head lands on the
// platform when the tip has pushed ON/OFF click + 0.3 mm in. So the stop is the cap, which lies on the camera's top: no
// lever, servo or frame play is in it. The button's own spring lifts the plunger back when the lever lifts.
pl_d      = 6;                         // plunger body (the owner rejected 4 mm x 18 mm pins in v3.3)
bore_fit  = 0.3;                       // bore = pl_d + bore_fit: fit_bore picks it (0.1 to 0.4); 0.3 works unmeasured
pl_bore   = pl_d + bore_fit;
bush_r    = pl_bore / 2 + 1.9;         // the head's radius: it covers a 1.9 mm ring round the bore
bush_top  = cap_z1;                    // the platform's top face round the bore is the bushing's seat (the cap's print bed face, so it is flat)
pl_c      = [onoff_x, onoff_y];        // plunger axis, on ON/OFF's centre
btn_top   = cam_z + onoff_top;         // ON/OFF's top at rest, world Z
pl_head_d = 2 * bush_r;
pl_head_t = 3;
pl_tip_r  = 1.0;                       // rounded tip, inside the button's 4.5 mm
pl_cone   = 2.5;                       // cone from the tip up to the body: 6.8 mm of the body in the bore at rest
pl_len    = bush_top + stop_on - btn_top;   // tip to the head's underside, nominal
pl_set    = [-0.4, -0.2, 0, 0.2, 0.4]; // the printed set: n + 1 dimples on the head for pl_set[n]
pl_long   = [2.0, 2.4, 2.8, 3.2, 3.6, 4.0, 4.4, 4.8];   // 2026-12-29, the long set: the side frame's screws hold the cap about 3 mm above the camera (owner's photo), so every plunger of pl_set is too short; n + 1 notches in the head's rim
pl_drop   = 0;                         // assembly: how far the plunger is pushed down from rest

// ON/OFF: shaft behind the camera's rear top edge, servo toward -X (the Movie button's fingertip zone is on +X); the
// lever reaches forward over the cap's platform, and its nose reaches across onto the plunger's head
on_dy0   = onoff_y - at_rear(12.5);    // 2026-12-18: ON/OFF moved 2.8 mm forward; the top frame follows it in its slots, so the v4.2 lever keeps its reach
on_dy    = -3;                         // the top frame's slide along Y (-3 to +4): all the way toward the lens (on_dy0 within 0.5 mm)
on_x0    = at_end(35.6);               // 2026-12-21: the printed v4.2 lever, hanger and top frame keep their X; the nose lands 0.55 mm beside the head's centre
on_tipw  = [on_x0, onoff_y + on_dy - on_dy0, bush_top + stop_on + pl_head_t];  // nose tip on the head's top at first touch (world)
on_sy    = 31.0 + on_dy;               // shaft Y
on_sz    = 82.3;                       // shaft Z: the servo's lower tab support stays above the Pi camera's view
on_za    = 10;                         // tip past the servo-side face along the shaft (+X)
on_face  = on_x0 - on_za;              // lever's servo-side face, world X (the servo is on -X)
on_L     = norm([on_sy - on_tipw[1], on_sz - on_tipw[2]]);
on_phi   = atan2(on_sz - on_tipw[2], on_sy - on_tipw[1]);
on_xs    = (on_sy - on_dy - 16) / cos(on_phi); // the body's block, as v4.1 (the lever's shape does not follow the top frame's slide)
on_un    = 5;                          // nose length: the lever's underside stays over the head's back edge
on_ut    = on_un - st_out;
on_rtip  = 1.5;                        // nose tip radius on the flat head
on_cz    = on_tipw[2] + on_rtip;       // the nose sphere's centre is straight over the tip: the head moves as it does
on_Lc    = norm([on_sy - on_tipw[1], on_sz - on_cz]);
on_phic  = atan2(on_sz - on_cz, on_sy - on_tipw[1]);
on_th    = th_stop(on_Lc, on_phic, stop_on);   // the lever angle at which the head lands on the bushing
on_hang  = 80;                         // horn in the lever, from the lever line toward u
on3_horn = on_face + lv_mid;           // horn plane X
on3_bot  = on3_horn - sg_lever_h;      // body bottom X (toward -X)
on3_tab  = on3_bot + sg_tab_z;         // tab underside X: the bracket's tab supports lie on -X of it
on3_ys   = on_sy;
on3_zs   = on_sz;
on3_zc   = on3_zs + sg_l / 2 - sg_shaft;

// v4.2 (2026-12-14): the OK lever, its servo and its stop are gone. The ON/OFF stop is the plunger's head on its
// bushing (plunger below), so the lever has no stop screw.
function rot2(a, p) = [p[0] * cos(a) - p[1] * sin(a), p[0] * sin(a) + p[1] * cos(a)];
assert(31.0 - 3 - sg_w / 2 > cam_rear + 0.4, "ON/OFF servo body on the camera's rear face at the cradle's front stop");

// lug: ON/OFF block to the camera plate, behind the camera, left of MENU's fingertip zone
lug_x    = [20.5, 33.7];
j1_bolts = [[24, (cam_rear + seat_gap + cp_cy + cp_d / 2) / 2], [30.2, (cam_rear + seat_gap + cp_cy + cp_d / 2) / 2]];

assert(stop_x - lip_t > cp_cx - cp_w / 2, "end stop off the plate");
assert(door_x0 - well_margin > head_d / 2 + 0.8, "door well breaks into the screw-head pocket");
echo(str("battery door opens ", door_open_deg, " deg; free-end gap ", door_len * sin(door_open_deg), " mm"));

/* ---------- helpers ---------- */
module rrect(sx, sy, r, h) {
    linear_extrude(h) offset(r) square([sx - 2 * r, sy - 2 * r], center = true);
}
module slot2d(len, d) { hull() { translate([-len / 2, 0]) circle(d = d); translate([len / 2, 0]) circle(d = d); } }
module box(x, y, z) translate([x[0], y[0], z[0]]) cube([x[1] - x[0], y[1] - y[0], z[1] - z[0]]);

// One Gridfinity foot, standard profile 0.8 / 1.8 / 2.15 mm, top 41.5 mm, r 3.75.
module gf_foot() {
    module s(z, w, r) translate([0, 0, z]) rrect(w, w, r, eps);
    hull() { s(0, 35.6, 0.8); s(0.8, 37.2, 1.6); }
    hull() { s(0.8, 37.2, 1.6); s(2.6, 37.2, 1.6); }
    hull() { s(2.6, 37.2, 1.6); s(4.75, 41.5, 3.75); }
    translate([0, 0, 4.75]) rrect(41.5, 41.5, 3.75, 0.25);
}
module gf_base(nx, ny, slab) {
    for (i = [0 : nx - 1], j = [0 : ny - 1])
        translate([(i - (nx - 1) / 2) * gf_pitch, (j - (ny - 1) / 2) * gf_pitch, 0]) gf_foot();
    translate([0, 0, 5 - eps]) rrect(nx * gf_pitch - 0.5, ny * gf_pitch - 0.5, 3.75, slab + eps);
}
module tap_holes(pts, ztop) { for (p = pts) translate([p[0], p[1], ztop - tap_depth]) cylinder(d = m3_tap, h = tap_depth + 1); }
module clear_holes(pts, z0, h) { for (p = pts) translate([p[0], p[1], z0 - 1]) cylinder(d = m3_d, h = h + 2); }

/* ---------- camera plate ---------- */
module plate_core() {
    difference() {
        union() {
            translate([cp_cx, cp_cy, 0]) gf_base(3, 1, plate_slab);
            translate([stop_x - lip_t, -cam_front, cam_z - eps]) cube([lip_t, cam_front + cam_rear, lip_h]);      // end stop
            for (fx = [fence_x, fence2_x])  // front fence, both sides of the lens
                translate([fx[0], fence_y - lip_t, cam_z - eps]) cube([fx[1] - fx[0], lip_t, lip_h]);
        }
        // dummy-battery provision: a well through the plate under the battery door, so the door can hang open, and a
        // channel under the camera's right end for the coupler cable
        translate([door_x0 - well_margin, fence_y, -1]) cube([door_len + 2 * well_margin + well_far, door_w + seat_gap + well_margin + well_back, cam_z + 2]);
        translate([door_x0 + door_len - cable_w, -cam_front + door_w / 2 - cable_w / 2, -1])
            cube([cp_cx + cp_w / 2 - (door_x0 + door_len - cable_w) + 1, cable_w, cam_z - cable_roof + 1]);
        // the cable drops into an open slot from the door well's far end to the plate edge, so the barrel plug never
        // has to pass through: cut through the floor and the Gridfinity foot (owner, 2026-12-12)
        translate([door_x0 + door_len + well_margin + well_far, -cam_front + door_w / 2 - cable_w / 2, -1])
            cube([cp_cx + cp_w / 2 - (door_x0 + door_len + well_margin + well_far) + 1, cable_w, cam_z - cable_roof + 1]);
        translate([0, 0, -1]) sock_slot(tripod_d, cam_z + 2);
        translate([0, 0, -1]) sock_slot(head_d, cam_z - skin + 1);
        translate([4, -4.5, -1]) cube([door_x0 - well_margin - 4 + eps, 9 + sock_y[1], cam_z - skin + 1]); // no 0.9 mm wall between pocket and well
        for (p = j1_bolts) translate([p[0], p[1], cam_z - 5]) cylinder(d = m3_tap, h = 6); // 5 deep (M3 x 8): the slab only, clear of the foot chamfers
    }
    // door rest: the baseplate is an open frame, so without this the door's free end would hang to the table, and lower
    // when the rig is lifted. It stops the door at door_open_deg and is the cable channel's floor under the free end.
    translate([door_x0 + door_len + well_margin + well_far - door_ledge_l, fence_y, 0])
        cube([door_ledge_l, door_w + seat_gap + well_margin + well_back, door_ledge]);
    usb_clip();
}
// strain relief: a C-clip on the plate behind the camera's right end; the USB cable snaps in along Y
clip_y = 22.3;   // v4.1: in front of the OK lever's stop block (Y 28 on), beside the camera's right end
module usb_clip() {
    difference() {
        translate([clip_x - clip_w / 2, clip_y - 3.5, cam_z - eps]) cube([clip_w, 7, usb_d + 4]);
        translate([clip_x, clip_y - 5, cam_z + 2 + usb_d / 2]) rotate([-90, 0, 0]) cylinder(d = usb_d + 0.3, h = 10);
        translate([clip_x - (usb_d - 0.8) / 2, clip_y - 5, cam_z + 2 + usb_d / 2]) cube([usb_d - 0.8, 10, usb_d]); // snap-in mouth
    }
}

/* ---------- electronics bin (2 x 2, middle and right columns, behind the servo blocks) ---------- */
el_cx = (okb_cx + onb_cx) / 2;
el_cy = row2_y + 1.5 * gf_pitch;
el_w  = 2 * gf_pitch - 0.5;
el_top = 5 + elec_slab;
bb_c  = [el_cx, el_cy + el_w / 2 - 1.5 - bb_w / 2];
relay_c = [el_cx - (el_w / 2 - 4 - relay_l / 2), el_cy - el_w / 2 + 3 + relay_w / 2]; // v3: the corner the v2.5 bin has it in
module elec_bin() {
    difference() {
        translate([el_cx, el_cy, 0]) gf_base(2, 2, elec_slab);
        // breadboard: a 2 mm step open at the ends and the rear (a closed pocket would leave 0.5 mm walls; the bin is 1 mm
        // longer than the board). The board lies against the step's front edge, held by its own adhesive
        translate([el_cx - el_w / 2 - 1, bb_c[1] - bb_w / 2, el_top - 2]) cube([el_w + 2, el_w, 3]);
        translate([relay_c[0] - relay_l / 2, relay_c[1] - relay_w / 2, el_top - 1.2]) cube([relay_l, relay_w, 3]);
    }
}



/* ---------- servo block: one Gridfinity cell, an upright with two bracket slots, a lug onto the camera plate ---------- */
module wall_slot(x, z0, z1) translate([x, up_y - 1, (z0 + z1) / 2]) rotate([-90, 0, 0])
    linear_extrude(wall_t + 2) rotate(90) slot2d(z1 - z0 + 2 * adj, m3_d);
module block_onoff() {
    top = on_bolt_z[1] + adj + 4;
    difference() {
        union() {
            translate([onb_cx, row2_y, 0]) gf_base(1, 1, blk_slab);
            box(up_x, [up_y, up_y + wall_t], [blk_top - eps, top]);
            for (x = [up_x[0], up_x[1] - 4]) box([x, x + 4], [up_y + wall_t - eps, rib_y1], [blk_top - eps, top]); // ribs
            // lug: a pedestal on the block, a tongue on the camera plate behind the camera (J1)
            box(lug_x, [row2_y - cp_d / 2 + 0.3, row2_y - cp_d / 2 + 6.5], [blk_top - eps, cam_z + 4]);
            box(lug_x, [cam_rear + seat_gap + 0.4, row2_y - cp_d / 2 + 6.5], [cam_z, cam_z + 4]);
        }
        wall_slot(slot_x, ok_bolt_z[0], ok_bolt_z[1]);
        wall_slot(slot_x, on_bolt_z[0], on_bolt_z[1]);
        clear_holes(j1_bolts, cam_z, 4);
    }
}
// screw bar: behind the upright, the two bracket screws cut their thread in it and it slides with them
module screw_bar(spacing) {
    difference() {
        translate([-4, 0, -spacing / 2 - 6]) cube([8, bar_t, spacing + 12]);
        for (z = [-spacing / 2, spacing / 2]) translate([0, -1, z]) rotate([-90, 0, 0]) cylinder(d = m3_tap, h = bar_t + 2);
    }
}
module bar_onoff_placed() translate([slot_x, up_y + wall_t, (on_bolt_z[0] + on_bolt_z[1]) / 2]) screw_bar(on_bolt_z[1] - on_bolt_z[0]);
// bracket foot: a plate on the upright's front face, two horizontal slots (+-adj in X) over the upright's slot
module bracket_foot(z0, z1, bz) difference() {
    box([slot_x - 12, slot_x + 12], [up_y - plate_t, up_y], [z0, z1]);
    for (z = bz) translate([slot_x, up_y + 1, z]) rotate([90, 0, 0]) linear_extrude(plate_t + 2) slot2d(2 * adj, m3_d);
}

/* ---------- servo side plate: the SG90 lies on its tabs, shaft along -X, body length up, window open toward the camera ---------- */
module side_plate(tab, sy, zc, y1) {
    pz = [zc - sg_pitch / 2 - 4.5, zc + sg_pitch / 2 + 4.5];
    difference() {
        box([tab, tab + plate_t], [sy - sg_w / 2 - sg_fit / 2, y1], pz);
        box([tab - 1, tab + plate_t + 1], [sy - sg_w / 2 - sg_fit / 2 - 1, sy + sg_w / 2 + sg_fit / 2], [zc - sg_l / 2, zc + sg_l / 2]);
        for (s = [-1, 1]) translate([tab - 1, sy, zc + s * sg_pitch / 2]) rotate([0, 90, 0]) cylinder(d = sg_pilot_d, h = plate_t + 2);
    }
}

/* ---------- ON/OFF cradle and bracket. The cradle holds the SG90 round its bottom end by its two tabs; an arm runs back
   over the Pi camera's view and laps under the bracket's arm, two M3 x 10 through Y slots (-3 to +4 mm, set by eye at
   assembly). The bracket runs across to the upright's upper slot (+-5 mm in X and Z). ---------- */
on_br_x0 = on3_bot - plate_t;          // back plate behind the body's bottom end
on_br_y  = [on3_ys - 3, on3_ys + 3];   // narrow: the Pi camera's view passes behind the lower support
on_lap_x = [on3_bot - 6, on3_bot + 2]; // lap joint, 8 mm wide for the slots
on_lap_z = 107;                        // cradle arm below, bracket arm above
on_br_top = 112;
on_lap_y = [44, 52];                   // the two joint screws (fixed in the bracket)
on_slide = [-3, 4];
assert(on_dy >= on_slide[0] && on_dy <= on_slide[1], "top frame set past the end of its slots");
assert(abs(on_dy - on_dy0) <= 0.5, "the nose more than 0.5 mm off the plunger head's centre");
module cradle_onoff() {
    zl = on3_zc - sg_pitch / 2;        // lower tab pilot
    zu = on3_zc + sg_pitch / 2;
    lo = [zl - 2.35, on3_zs - 6];         // lower support: on the body's end face, 1.6 mm round the tab pilot
    up = on3_zs + sg_l - sg_shaft;
    difference() {
        union() {
            box([on_br_x0, on3_tab], on_br_y, lo);                                       // lower tab support, under the body
            box([on_br_x0, on3_tab], on_br_y, [up, on_lap_z]);                           // upper tab support, over the body
            box([on_br_x0, on3_bot], on_br_y, [lo[0], on_lap_z]);                        // back plate
            box(on_lap_x, [on_br_y[0], on_lap_y[1] + 8 + on_dy], [on_lap_z - 5, on_lap_z]); // arm back over the view
        }
        for (z = [zl, zu]) translate([on3_tab - plate_t - 1, on3_ys, z]) rotate([0, 90, 0]) cylinder(d = sg_pilot_d, h = plate_t + 2);
        for (y = on_lap_y) hull() for (d = on_slide) translate([(on_lap_x[0] + on_lap_x[1]) / 2, y + on_dy - d, on_lap_z - 6]) cylinder(d = m3_d, h = 7);
    }
}
module bracket_onoff() {
    difference() {
        union() {
            box(on_lap_x, [on_lap_y[0] - 6, up_y], [on_lap_z, on_br_top]);              // arm over the cradle's
            box([on_lap_x[0], slot_x - 12 + eps], [52, up_y], [on_lap_z, on_br_top]);    // across
            box([slot_x - 16, slot_x - 12 + eps], [52, up_y], [on_bolt_z[0] - 4, on_br_top]);   // to the foot
        }
        for (y = on_lap_y) translate([(on_lap_x[0] + on_lap_x[1]) / 2, y, on_lap_z - 1]) cylinder(d = m3_tap, h = on_br_top - on_lap_z + 2);
    }
    bracket_foot(on_bolt_z[0] - 4, on_bolt_z[1] + 4, on_bolt_z);
}
module bolts_cradle() for (y = on_lap_y) translate([(on_lap_x[0] + on_lap_x[1]) / 2, y, on_lap_z - 5]) m3(10, true);

/* ---------- cap clamp (v3.4, 2026-12-13): fixes the printed v3.3 cap to the camera plate; no printed part changes ----------
   The cap still locates on the camera (top pads, back pads, end pad). The clamp hangs on the camera plate's front edge,
   in front of the camera's right end: a lip on the plate's top, a foot on its front face (two M3 x 10 along +Y) and a
   column beyond the plate's right edge up to a tab on the cap end plate's outer face (two M3 x 8 along -X), so the cap
   can no longer tip or lift. The four pilots are drilled 2.5 mm by hand at assembly, through the clamp's holes
   (cap_drilled, camera_plate_drilled show them; the print files stay as printed). */
cc_front  = cp_cy - cp_d / 2;          // camera plate's front face, Y (-11.7)
cc_plate_e = cp_cx + cp_w / 2;         // its right end face, X (62.75)
cc_col_x  = [cc_plate_e + 0.25, 73];   // column, beyond the plate's right end
cc_y      = [-17, -7.5];               // column: in front of the right strap lug (the scan reaches Y -6 up to Z 60.6)
cc_tab_x  = [arm_x1, arm_x1 + 4];      // tab on the end plate's outer face (X 62.4)
cc_tab_y  = [-17, -5.5];               // above Z 61 the lug stays behind Y -3
cc_tab_z  = [61, 73.5];                // top under the lug's lowest point (scan, Z 57.3) lifted 17 mm for R6: 0.8 mm
cc_foot_y = [cc_front - 5.3, cc_front];
cc_foot_x = [48, cc_col_x[1]];         // in front of the fence (it ends at X 50) to the column
cc_foot_z = [5.2, cam_z];              // over the baseplate rim (4.65)
cc_lip_y  = [cc_foot_y[0], cc_front + 3.2];   // lip on the foot and the plate's top, clear of the camera (fence line Y -7.2)
cc_plate_h = [[52.8, 9], [58.6, 9]];   // foot pilots into the plate's front face: [X, Z]; at X 52.8 the door well starts 4.5 mm in
cc_cap_h   = [[-13.0, 65.2], [-9.2, 70.0]];   // tab pilots through the end plate: [Y, Z]
cc_pilot  = 2.5;                       // hand drill for the pilots in the printed cap and plate
module cap_clamp() {
    difference() {
        union() {
            box(cc_col_x, cc_y, [cc_foot_z[0], cc_tab_z[0] + 0.5]);                       // column
            box(cc_tab_x, cc_tab_y, cc_tab_z);                                            // tab
            box(cc_foot_x, cc_foot_y, cc_foot_z);                                         // foot
            box([50.5, cc_plate_e], cc_lip_y, [cam_z, cam_z + 2]);                        // lip, past the fence
        }
        for (h = cc_plate_h) translate([h[0], cc_foot_y[0] - 1, h[1]]) rotate([-90, 0, 0]) cylinder(d = m3_d, h = cc_foot_y[1] - cc_foot_y[0] + 2);
        for (h = cc_cap_h) translate([cc_tab_x[0] - 1, h[0], h[1]]) rotate([0, 90, 0]) cylinder(d = m3_d, h = cc_tab_x[1] - cc_tab_x[0] + 2);
    }
}
module cap_drill() for (h = cc_cap_h) translate([end_x - 1, h[0], h[1]]) rotate([0, 90, 0]) cylinder(d = cc_pilot, h = arm_x1 - end_x + 2);
module plate_drill() {   // hand-drilled 2.5 mm pilots in the printed camera plate
    for (h = cc_plate_h) translate([h[0], cc_front - 1, h[1]]) rotate([-90, 0, 0]) cylinder(d = cc_pilot, h = 1 + 5);   // 5 deep: may open into the door well at X 52.8
    translate([cc_plate_e + 1, cg_rblk_h[0], cg_rblk_h[1]]) rotate([0, -90, 0]) cylinder(d = cc_pilot, h = 1 + 5);   // right end face, behind the well (solid there)
    for (y = cg_lh) translate([-cc_plate_e - 1, y, 9]) rotate([0, 90, 0]) cylinder(d = cc_pilot, h = 1 + 10);   // left end face
}
module cap_drilled() cap();   // v4: the cap prints with its pilots
module camera_plate_drilled() camera_plate();   // v4.1: the side frames are part of the plate; nothing to drill
module bolts_cap_clamp_plate() for (h = cc_plate_h) translate([h[0], cc_foot_y[0], h[1]]) rotate([-90, 0, 0]) m3(10, true);
module bolts_cap_clamp_cap() for (h = cc_cap_h) translate([cc_tab_x[1], h[0], h[1]]) rotate([0, -90, 0]) m3(8, true);

/* ---------- v4 cage (2026-12-13): two side frames, a top frame over the camera, the ON/OFF hanger ----------
   The v3 frame (one 4 mm upright on a single Gridfinity cell, brackets hanging off it) flexed under a press. The cage:
   a 6 mm side frame beside each end of the camera plate, screwed into the plate's ends, tied at the top by a closed
   frame (two beams and two rails) 31 mm above the camera. The OK servo sits in the right side frame's plane; the ON/OFF
   servo hangs from the rear beam in a hanger. Every load path is a plate loaded in its own plane, or a closed frame.
   The cap still takes both stops: it sits on the camera and is screwed to the right side frame. */
cg_e      = cp_cx + cp_w / 2;          // camera plate's right end face, X (62.75); the left one is at -cg_e
cg_front  = cp_cy - cp_d / 2;          // camera plate's front face, Y (-11.7)
cg_t      = 6.4;                       // side frame thickness: 1.8 mm walls round the top frame's pilots
cg_r      = [68.7, 68.7 + cg_t];        // right side frame, X: where v4.1 had the OK servo's tabs, kept so the top frame and the cap tab stay as printed
cg_l      = [-cg_e - 0.25 - cg_t, -cg_e - 0.25];   // left side frame, X: 0.25 off the plate and the Pi bin
cg_y      = [-17, 46];                 // side frames and top frame, Y
cg_z      = [5.2, 112];                // side frames, Z: over the baseplate rim (4.65) to the top frame
cg_top    = [112, 136];                // top frame, Z: over the cap lifted 17 mm (104) and the ON/OFF lever parked up (111); v4.1 24 deep (was 12)
cg_rear   = [26, 46];                  // rear beam, Y: carries the ON/OFF hanger
cg_fb     = [-17, -5];                 // front beam, Y: in front of the shutter's fingertip zone (Y -4.5)
// v4.2: one window in the right side frame (it held the OK servo in v4.1): room for the USB plug, the open USB flap and
// the camera's USB cable, and less plastic. Posts in front (the cap tab) and behind, a rail under the top frame's screws.
cg_win    = [[0, 34], [13, 98]];
// right side frame to the plate: the v3.4 cap clamp's foot (2 x M3 x 10 into the plate's front face, same pilots) and lip,
// and a block on the plate's right end face behind the cable slot (1 x M3 x 16 along -X)
cg_foot_x = [48, cg_r[1]];
cg_foot_y = [cg_front - 5.3, cg_front];
cg_rblk   = [[cg_e, cg_r[0] + eps], [20.5, 28], [5.2, cam_z]];
cg_rblk_h = [24, 9];                   // its pilot into the plate's end face: [Y, Z]
// cap tab: from the right side frame onto the cap end plate's outer face (2 x M3 x 16 through frame and tab)
cg_tab    = [[arm_x1, cg_r[0] + eps], [-17, -5.5], [61, 73.5]];
// left side frame to the plate: a pad on the plate's left end face, a lip on its top, 3 x M3 x 16 along +X
cg_lh     = [0, 11, 22];               // pilots into the plate's left end face, Y (straight face from -7.95 to 26.05), Z 9
// top frame on the side frames: 8 x M3 x 16 down into the side frames' top edges, heads in 6 mm counterbores
cg_th     = [for (x = [(cg_l[0] + cg_l[1]) / 2, (cg_r[0] + cg_r[1]) / 2], y = [-7.5, 15, 37.5]) [x, y]];   // v4.1: three a side, so each counterbore's Y slot (-3 to +4) keeps 1.8 mm walls (was four at -11.5, -3, 31, 40.5)
// ON/OFF hanger: holds the SG90 like the v3.3 cradle (tab supports above and below the body, a back plate behind its
// bottom end), with a rear wall that takes the press's bending; its flange slides -3 to +4 mm along Y under the rear beam
on_hg_x   = [-30.5, 9.5];                // flange and rear wall: past the back plate for a screw, clear of the ON/OFF lever (10.8)
on_hg_y   = [on3_ys - sg_w / 2 - 0.4, on3_ys + sg_w / 2 + 0.4 + 8];   // front of the back plate to the rear wall's back face
on_hg_wall = [on3_ys + sg_w / 2 + 0.4, on_hg_y[1]];   // rear wall, 8 mm, behind the body
on_hg_fl  = [cg_top[0] - 4, cg_top[0]];   // flange under the rear beam
on_hg_hx  = [-27, 5.5];              // flange screws, X: beside the back plate and beside the upper tab, heads under the flange
on_hg_sy  = [14, 32];                  // their Y: in the top frame's cross member and in the rear beam (4 x M3 x 10 up into them); the flange's slots take the slide
on_hg_fy0 = 10;                        // the flange runs forward under the cross member
// v4.1: the side frames print as one part with the camera plate (camera_plate below), so neither the OK servo's mount
// nor the top frame's seat has a screwed joint to the plate. Each frame stands on the table beside the baseplate (its
// lower 5.2 mm outside the baseplate's 126 mm), a block joins it to the plate's end over the baseplate's rim, and a slot
// at its foot lets the dummy battery's cable out of the plate's channel.
cg_slot = [-cam_front + door_w / 2 - cable_w / 2, -cam_front + door_w / 2 + cable_w / 2];   // the plate's cable slot, Y
module side_r() {
    difference() {
        union() {
            box(cg_r, cg_y, [0, cg_z[1]]);
            box([cg_e - 1, cg_r[0] + eps], [cg_front, cp_cy + cp_d / 2], [5.2, cam_z]);         // join to the plate's right end
            hull() {                                                                         // cap tab, on a 45 degree gusset (it prints with no support)
                box(cg_tab[0], cg_tab[1], cg_tab[2]);
                box([cg_r[0] - eps, cg_r[0]], cg_tab[1], [cg_tab[2][0] - (cg_r[0] - cg_tab[0][0]), cg_tab[2][1]]);
            }
        }
        box([cg_r[0] - 1, cg_r[1] + 1], cg_win[0], cg_win[1]);
        box([cg_e - 2, cg_r[1] + 1], cg_slot, [-1, cam_z + 1]);                            // the dummy battery's cable out of the plate's slot
        for (h = cc_cap_h) translate([cg_tab[0][0] - 1, h[0], h[1]]) rotate([0, 90, 0]) cylinder(d = m3_d, h = cg_r[1] - cg_tab[0][0] + 2);
        for (h = cg_th) if (h[0] > 0) translate([h[0], h[1], cg_z[1] - tap_depth - 2]) cylinder(d = m3_tap, h = tap_depth + 3);
    }
}
module side_l() {
    difference() {
        union() {
            box(cg_l, cg_y, [5.2, cg_z[1]]);
            box([cg_l[0], -gf_pitch * 1.5 - 0.5], cg_y, [0, 5.2 + eps]);                      // its foot, 0.5 mm off the baseplate's edge
            box([cg_l[1] - eps, -cg_e + 1], [cg_front, cp_cy + cp_d / 2], [5.2, cam_z]);      // join to the plate's left end
            box([cg_l[1] - eps, stop_x - lip_t - 0.5], [-7.5, 25.5], [cam_z, cam_z + 2]);   // lip on the plate's top, outside the end stop
        }
        for (h = cg_th) if (h[0] < 0) translate([h[0], h[1], cg_z[1] - tap_depth - 2]) cylinder(d = m3_tap, h = tap_depth + 3);
    }
}
module camera_plate() { plate_core(); side_r(); side_l(); }
// v4.1: the ON/OFF hanger prints as one part with the top frame, so the servo's mount has no screwed joint to it. The
// ON/OFF nose's slide along Y (-3 to +4 mm, set by eye) moves to the top frame's eight screws, in slots.
module top_frame_core() {
    difference() {
        union() {
            box([cg_l[0] - 6, cg_r[1] + 6], cg_rear, cg_top);                               // rear beam
            box([cg_l[0] - 6, cg_r[1] + 6], cg_fb, cg_top);                                 // front beam
            box(on_hg_x, [cg_fb[1] - eps, cg_rear[0] + eps], cg_top);                     // cross member over the ON/OFF hanger: front and rear beams share its load
            box([cg_l[0] - 6, cg_l[1] + 6], cg_y, cg_top);                                  // rails on the side frames, 18 wide for the counterbores
            box([cg_r[0] - 6, cg_r[1] + 6], cg_y, cg_top);
        }
        for (h = cg_th) {
            hull() for (d = on_slide) translate([h[0], h[1] - d, cg_top[0] - 1]) cylinder(d = m3_d, h = 40);
            hull() for (d = on_slide) translate([h[0], h[1] - d, cg_top[0] + 6]) cylinder(d = 6.5, h = 40);   // counterbore: M3 x 16 reaches 10 mm into the side frame
        }
    }
}
module top_frame() { translate([0, on_dy, 0]) top_frame_core(); on_hanger(); }   // the hanger follows on_dy through its own Y
module on_hanger() {
    zl = on3_zc - sg_pitch / 2;
    zu = on3_zc + sg_pitch / 2;
    lo = [zl - 2.35, on3_zs - 6];      // as the v3.3 cradle
    up = on3_zs + sg_l - sg_shaft;
    difference() {
        union() {
            box([on_br_x0, on3_tab], [on3_ys - 3, on_hg_wall[1]], lo);                      // lower tab support, under the body, out to the rear wall
            box([on_br_x0, on3_tab], [on_hg_y[0], on_hg_wall[1]], [up, on_hg_fl[0] + eps]); // upper tab support, over the body
            box([on_br_x0 - 3, on3_bot], [on_hg_y[0], on_hg_wall[1]], [lo[0], on_hg_fl[0] + eps]);   // back plate, 7 mm
            box([on_br_x0, on_hg_x[1]], on_hg_wall, [lo[0] + 0.4, on_hg_fl[0] + eps]);      // rear wall, from the back plate: clear of erase's fingertip zone
            box(on_hg_x, [on_hg_fy0 + on_dy, on_hg_y[1]], on_hg_fl);                         // flange under the rear beam and the cross member
        }
        for (z = [zl, zu]) translate([on3_tab - plate_t - 1, on3_ys, z]) rotate([0, 90, 0]) cylinder(d = sg_pilot_d, h = plate_t + 2);
    }
}
module bolts_cage() for (h = cg_th) translate([h[0], h[1], cg_top[0] + 6]) mirror([0, 0, 1]) m3(16, true);   // v4.1: the top frame's eight; the plate, side frames and hanger have no screws now
module bolts_cage_cap() for (h = cc_cap_h) translate([cg_r[1], h[0], h[1]]) rotate([0, -90, 0]) m3(16, true);

/* ---------- cap ---------- */
// v5 (2026-12-21): it locates like fit_onoff on the camera's own top, not on the rounded end and back faces (PLAN.md,
// "Cap v5"): a hole 0.3 mm over the shutter's 12 mm ring, two 0.6 mm lips beside the rail, an underside that clears the
// rail's rise toward the hot shoe. Nothing bears on the end or back faces; the end plate keeps the side frame's two
// screw pilots and stands 1.5 mm off the end panel. The plunger's bore is in an eccentric insert (onoff_inserts, offsets
// ins_e) in a flanged pocket on ON/OFF's estimate: turn it on the bench until the plunger lands on the button, then lock
// it with an M3 x 8 from the front. Its top stays at v4.2's height (cap_z1), so the plunger set, lever and top frame stay.
ins_e     = [0, 0.4, 0.8, 1.2];                // insert offsets: they reach 1.2 mm from the estimate (go/no-go plate 1: 0.75 +-0.3, corrected)
ins_d     = pl_bore + 2 * ins_e[len(ins_e) - 1] + 2 * 1.0;   // insert body: 1 mm of wall at the largest offset
ins_fl    = [ins_d + 1.3, 1.0];                // flange diameter, thickness: it hangs the insert in its counterbore, top flush
ins_fit   = 0.3;                               // pocket over the insert (bore_fit's value)
ins_z0    = cam_top + 0.5;                     // insert's lower end: clear of ON/OFF's bezel
function cap_rise() = concat(fo_rise, [[-24.7, 2.5], [-34, 2.5]]);   // the underside's relief toward the hot shoe, [u, z] from the shutter: traced rise + 0.3; 2.2 mm high from 25 mm on (470b42fb)
module cap(pre = flex_pre) {
    difference() {
        union() {
            box(pf_x, pf_y, [cap_z0, cap_z1]);                                               // ON/OFF platform
            box([pf_x[1] - eps, end_x + 1 + eps], [bridge_y0, cam_rear], [cap_z0, cap_z1]); // rear bridge, platform to end plate, behind the shutter's and Fn's zones
            box([end_x + 1, arm_x1], [endp_y[0], arm_y[0] + eps], [cam_top - 15, cap_z1]);   // end plate: its outer face meets the side frame's tab; 1.5 mm off the end panel (traced 22.5 mm from the shutter)
            translate([fo_sh[0], fo_sh[1], fo_z0]) fo_base();                                // the locator: plate and rail lips round the shutter ring
        }
        translate([fo_sh[0], fo_sh[1], fo_z0]) fo_holes();                                   // shutter ring hole (the position) and Fn's clearance
        translate([fo_sh[0], pf_y[1] + 2, fo_z0]) rotate([90, 0, 0])                         // the underside clears the rail's rise toward the hot shoe
            linear_extrude(pf_y[1] - pf_y[0] + 4) polygon(concat([[cap_rise()[0][0], -2]], cap_rise(), [[cap_rise()[len(cap_rise()) - 1][0], -2]]));
        for (h = cc_cap_h) translate([end_x - 1, h[0], h[1]]) rotate([0, 90, 0]) cylinder(d = m3_tap, h = arm_x1 - end_x + 2);   // v4: the side frame's two cap screws
        // the right strap lug (and a strap on it) passes through the end plate, open at the bottom
        box([cam_right - 1, arm_x1 + 1], [lug_r[1][0] - 2.3, lug_r[1][1] + 1.8], [cam_top - 16, cam_z + lug_r[2][1] + 2]);
        translate([pl_c[0], pl_c[1], cam_top - 1]) cylinder(d = ins_d + ins_fit, h = cap_z1 - cam_top + 2, $fn = 96);            // the insert's pocket
        translate([pl_c[0], pl_c[1], cap_z1 - ins_fl[1]]) cylinder(d = ins_fl[0] + ins_fit, h = ins_fl[1] + 1, $fn = 96);      // its flange's counterbore
        translate([pl_c[0], pf_y[0] - 1, cap_z0 + 3]) rotate([-90, 0, 0]) cylinder(d = m3_tap, h = pl_c[1] - pf_y[0] + 1, $fn = 24);   // the insert's lock: M3 x 8 from the front face
        box([pf_x[0] - 1, on_face - 1], [cam_rear, pf_y[1] + 1], [cap_z0 - 1, cap_z1 + 1]);   // the ON/OFF servo body slides over here
        // 2026-12-18: the lever, 3 mm further forward with the top frame, passes over the platform's rear top edge: a 45 degree
        // chamfer under it keeps R3's 1.5 mm (it prints, upside down, as a 45 degree overhang)
        hull() { box([on_face - 1, on_face + on_zs + 1], [pf_y[1] - 3, pf_y[1] + 1], [cap_z1, cap_z1 + 1]); box([on_face - 1, on_face + on_zs + 1], [pf_y[1] + 1, pf_y[1] + 1.1], [cap_z1 - 4, cap_z1 + 1]); }
        // the Movie button's fingertip zone passes the platform's rear corner
        box([movie_c[0] - finger_d / 2 - 0.5, pf_x[1] + 1], [cam_rear - 0.01, pf_y[1] + 1], [cap_z0 - 1, cam_z + movie_c[1] + finger_d / 2 + 0.2]);
    }
}
// one insert, local frame (bore axis at the origin's offset e along +x; the pocket's axis at the origin), as fitted: flange on top
module onoff_insert_local(i) difference() {
    union() {
        translate([0, 0, ins_z0]) cylinder(d = ins_d, h = cap_z1 - ins_z0, $fn = 96);
        translate([0, 0, cap_z1 - ins_fl[1]]) cylinder(d = ins_fl[0], h = ins_fl[1], $fn = 96);
    }
    translate([ins_e[i], 0, ins_z0 - 1]) cylinder(d = pl_bore, h = cap_z1 - ins_z0 + 2, $fn = 64);   // the plunger's bore, e off the axis
    translate([ins_fl[0] / 2, 0, cap_z1 - ins_fl[1] - 1]) cylinder(d = 1.6, h = ins_fl[1] + 2, $fn = 3);   // a V notch in the flange: the side the bore is offset to
    for (k = [0 : i - 1]) if (i > 0) rotate(120 + 30 * k) translate([ins_fl[0] / 2 - 0.8, 0, cap_z1 - 0.5]) cylinder(d = 0.9, h = 1, $fn = 12);   // i dimples on the flange
}
module onoff_insert(i = 0, turn = 0) translate([pl_c[0], pl_c[1], 0]) rotate(turn) onoff_insert_local(i);
/* ---------- lever ----------
   x from the shaft to the nose tip, z along the shaft (z = 0 faces the servo and is the print bed face), u away from the
   button (the lever frame's y; OK's frame mirrors it). The horn arm sits in a tapered tunnel at hang degrees off the
   lever line; one M3 x 8 clamps it. A pad near the nose carries the M3 x 10 stop screw along -u, its tip st_out past the
   pad's face. The nose: a cone from the pad's face (u = un) to a round tip at u = 0, z = za. */
// the horn arm seen from above, shaft at the origin, along +X; grown by g on every side, cut at the hub (x = 4)
module horn_arm2d(g = 0, x0 = 4) intersection() {
    hull() { translate([0, -horn_w / 2 - g]) square([eps, horn_w + 2 * g]); translate([horn_len + g - horn_w_tip / 2 - g, 0]) circle(d = horn_w_tip + 2 * g, $fn = 24); }
    translate([x0, -10]) square([horn_len + 10, 20]);
}
lv_r0 = horn_hub_d / 2 + 0.25;          // v4: the lever's horn part starts here, beside the hub (was 5): the horn arm has no free length
// v4.1: stip, sang, ssz: the stop screw (tip at first touch, axis angle from +u, z); sz0, sz1: its block's z range;
// ext: the block sits past the nose and joins the lever above the nose's front (OK); spine: the body this much deeper
// (away from the button) than v4; zs: the body's thickness along the shaft
module lever(L, xs, ut, un, za, rtip, hang, phi, t0 = 3.2, r0 = lv_r0, under = 0, foot0 = 0, step = 0, stip = [0, 0], sang = 0, ssz = 3.8, sz0 = 0, sz1 = lv_t, ext = false, spine = 0, zs = lv_t, stop = true) {   // v4.2 stop: false leaves out the stop screw's block and pilot   // under: v4 web on the servo side   // t0: where the horn tunnel opens (inside the hub's clearance)
    pad = [xs - 5, ut + st_out];       // v4.1: the body's block where v4 had its stop pad (no screw in it now)
    ftop = pad[1] + st_len - st_out + spine;   // the body's and the foot's back face (u)
    module stop_frame() translate(stip) rotate(sang) children();
    module stop2d() stop_frame() translate([-4, st_out]) square([8, st_len - st_out]);   // the stop screw's block, its tip st_out out of it
    module horn2d() rotate(hang) translate([r0, -lv_hw]) square([horn_len + 2 - r0, 2 * lv_hw]);
    module pad2d() translate(pad) square([10, ftop - pad[1]]);
    nb = max(un + 1.5, 3.5);
    // the horn part, the body and the foot as one plate: in v4 the horn's tunnel walls alone carried the root, and the
    // lever's turn there and its bending were most of the nose's travel
    module plate2d() hull() { horn2d(); pad2d(); translate([L - 4.4, nb - 0.2]) square([7.3, ftop - nb + 0.1]); if (!ext && stop) stop2d(); }   // 0.1 inside the foot: no coincident edges with it
    module ext2d() hull() { stop2d(); translate([L - 4.5, max(nb, ftop - 6)]) square([7.5, ftop - max(nb, ftop - 6)]); }           // nose base: above the pad's face, so the lever's underside clears the cap near the tip
    module nose2d() hull() {   // under the whole nose, its tilted underside included
        translate([L - 4, nb]) square([6, max(4, za + rtip + 1 - nb)]);
        translate([L, 0]) rotate(phi) translate([-L, 0]) translate([L - 2.5, nb]) square([5, za + rtip + 1 - nb]);
    }
    difference() {
        union() {
            // the horn part joins the pad at its shaft-side end only, so the pad's face stays the lever's front there
            linear_extrude(zs) { plate2d(); nose2d(); }
            // v4: a web on the servo side, clear of the hub (r 5) and 0.5 mm off the servo's top
            if (under > 0) translate([0, 0, -under]) linear_extrude(under + eps) difference() { hull() { horn2d(); pad2d(); } circle(r = 5); }   // under the horn part and the body only: clear of the cap's column
            if (ext) linear_extrude(lv_t) ext2d();                       // past the nose on the lever's own thickness: clear of the cap's column
            if (stop) translate([0, 0, sz0]) linear_extrude(sz1 - sz0) stop2d();
            intersection() {
                union() {
                    // the nose: a cone to the round tip along the button's normal (phi off u), 5 mm across where it leaves the foot
                    translate([L, 0, 0]) rotate(phi) translate([-L, 0, 0]) hull() {
                        translate([L, rtip, za]) sphere(r = rtip, $fn = 24);
                        translate([L - 2, nb + 0.2, za - 2.5]) cube([4, 0.3, 5]);
                        translate([L - 2, za + rtip, 0]) cube([4, 0.3, 0.01]);   // 45 degree underside down to the bed: no support
                    }
                    translate([L - 4.5, nb - 0.3, 0]) cube([7.5, max(4, ftop - nb), za + 2.5]);   // foot from the lever plate, 0.3 past its face; v4: as deep as the plate (was 4 mm), so the nose does not bend back
                    // v4: the foot runs back from foot0, and a step of height `step` from the pad's end to foot0 (OK: clear of INFO's zone)
                    if (foot0 > 0) linear_extrude(za + 2.5) intersection() { offset(delta = -0.05) plate2d(); translate([foot0, -50]) square([100, 100]); }   // 0.05 inside the plate's outline: no coincident faces
                    if (step > 0) linear_extrude(step) intersection() { offset(delta = -0.05) plate2d(); translate([pad[0] + 10 - eps, -50]) square([foot0 - pad[0] - 10 + 0.5, 100]); }   // 0.5 into the foot: no near-coincident faces
                }
                translate([L - 10, -1, 0]) cube([20, za + 30, za + 10]);   // flat on the bed
            }
        }
        // tapered tunnel fitted to the horn arm: torque goes through its side walls, the arm tip stops on its end
        translate([0, 0, 2]) linear_extrude(horn_t + horn_fit) rotate(hang) horn_arm2d(horn_fit / 2, t0);
        rotate(hang) translate([lv_clamp_x, 0, 2]) cylinder(d = m3_tap, h = lv_t);
        // stop screw pilot, and the way in for its head and a 2.5 mm hex key past the block
        // (the head's way is a slot open to the servo-side face, so it leaves no thin skin there)
        if (stop) stop_frame() { translate([0, -1, ssz]) rotate([-90, 0, 0]) cylinder(d = m3_tap, h = st_len + 2); hull() for (z = [ssz, ssz - 10]) translate([0, st_len, z]) rotate([-90, 0, 0]) cylinder(d = 6.5, h = 40); }
    }
}
// lever frames (see "direct press"): x to the nose tip, z along the shaft away from the servo, u away from the button
// Both frames are reflections (z points away from the servo, u away from the button): each printed lever is its shape mirrored in y
module on_lever_frame() multmatrix([[0, 0, 1, on_face], [-cos(on_phi), -sin(on_phi), 0, on_sy], [-sin(on_phi), cos(on_phi), 0, on_sz], [0, 0, 0, 1]]) children();
lv_spine = 6;   // v4.1: both levers' bodies 6 mm deeper (away from the button)
on_zs    = 8.6;  // v4.1: the ON/OFF lever's body along the shaft (lv_t + 1), in the cap's wider corridor
on_rmax  = 29;   // v4.1: the ON/OFF lever within this radius of its shaft: parked up it passes 1 mm under the top frame (Z 112)
module lever_onoff_shape() intersection() {
    lever(on_L, on_xs, on_ut, on_un, on_za, on_rtip, on_hang, on_phi, spine = lv_spine, zs = on_zs, stop = false);   // v4.2: no stop screw, the plunger's head stops on its bushing
    translate([0, 0, -20]) cylinder(r = on_rmax, h = 60, $fn = 120);
}   // lv_t thick: the cap's corridor and rear tab
// the horn's way in, lever frame: its arm (grown by the fit) slides along the arm's line into the tunnel, the hub
// last, ending on the shaft. v3.4 (2026-12-13): the v3.3 lever_ok kept 63 mm3 of its pad's hull on this path, so the
// tunnel was a closed pocket and the horn could not go in; lever_ok now has the path cut out, lever_onoff never met it
module horn_path(hang) rotate(hang) {
    translate([-100, -horn_w / 2 - horn_fit / 2, 2]) cube([100 + 2 * eps, horn_w + horn_fit, horn_t + horn_fit]);   // the arm, up to the tunnel
    translate([-100, -horn_hub_d / 2 - 0.15, -1]) cube([100, horn_hub_d + 0.3, 3 + horn_t + horn_fit]);           // the hub, up to the shaft
    hull() {   // the hub on the shaft, and the pad's hull beside the tunnel's mouth out to the lever's edge: one convex cut, no thin wedge
        translate([0, 0, -1]) cylinder(d = horn_hub_d + 0.3, h = 3 + horn_t + horn_fit);
        translate([-1, 2.2, -1]) cube([6.5, 6.2, 3 + horn_t + horn_fit]);
    }
}
module lever_onoff_placed() on_lever_frame() lever_onoff_shape();

/* ---------- v4.2 ON/OFF plunger ---------- */
// tip at the origin, axis +Z; dl lengthens it (the printed set); n dimples on the head's top mark plunger n
module plunger_local(dl = 0, notches = 0) difference() {
    union() {
        hull() { translate([0, 0, pl_tip_r]) sphere(r = pl_tip_r, $fn = 24); translate([0, 0, pl_cone]) cylinder(d = pl_d, h = eps, $fn = 48); }
        translate([0, 0, pl_cone]) cylinder(d = pl_d, h = pl_len + dl - pl_cone + eps, $fn = 48);
        translate([0, 0, pl_len + dl]) cylinder(d = pl_head_d, h = pl_head_t, $fn = 64);
    }
    if (notches > 0) for (i = [0 : notches - 1]) rotate(i * 72) translate([2.6, 0, pl_len + dl + pl_head_t - 0.6]) cylinder(d = 1.2, h = 1, $fn = 16);   // dimples in the head's top face, clear of the nose's spot and of the stop ring below
}
// the long set's plunger: n notches through the head's rim, which a first layer cannot close as it does the dimples
module plunger_long_local(dl, notches) difference() {
    plunger_local(dl);
    for (i = [0 : notches - 1]) rotate(i * 40) translate([pl_head_d / 2, 0, pl_len + dl - 1]) cylinder(d = 1.6, h = pl_head_t + 2, $fn = 24);
}
module plunger(drop = pl_drop) translate([pl_c[0], pl_c[1], btn_top - drop]) plunger_local();
// bores of 6.1 to 6.4 mm, each straight down as in the cap; a dimple in the top marks the 6.1 end. A plunger from the set is the pin
fit_bores = [0.1, 0.2, 0.3, 0.4];
// fit_onoff (2026-12-19, go/no-go plate; before it, three measuring plates): it locates on the camera's own top features, not on the rounded end and
// rear faces (PLAN.md, "Tracings of the right end"). Position: a hole 0.3 mm over the shutter's 12 mm outer ring, which
// stands 1.5 mm above the raised top strip (owner's calipers). Rotation: two lips that hang 1 mm down beside the strip's
// straight front and rear edges, ending before the top rises toward the hot shoe. Its underside follows that rise
// (traced on 470b42fb, PLAN.md, "The top is not flat") with 0.3 mm to spare. Fn (0.25 mm proud) gets clearance only.
// A round hole 0.5 mm over ON/OFF's bezel sits on the predicted ON/OFF centre: pass when the bezel shows in it with an
// even ring of gap all round. A through-cut arrow points toward the lens.
fo_sh     = shutter_c;                         // the plate's frame: origin on the shutter's centre (u toward the right end, v toward the screen)
fo_on     = [onoff_x, onoff_y] - shutter_c;   // = [-15.9, 2.4];                      // predicted ON/OFF centre from the shutter, at the 12 mm ring's scale: 17abe401 15.7 / 2.2, b5ad942a 15.6 / 2.5, aeb8d302 16.0 / 2.0, 29241dba 16.2 / 2.8 (mean, sd 0.3)
fo_c      = fo_sh + fo_on;                     // the same in the source frame (release check 6b)
fo_fn     = [12.3, 3.6];                       // Fn centre from the shutter (17abe401 11.9 / 3.7, b5ad942a 12.5 / 3.4, 29241dba 12.4 / 3.7)
fo_strip  = [-7.0 + 2.2, 7.0 + 2.2];           // channel between the lips, v: the strip is 13.6 wide at its foot (b5ad942a), centred 2.2 behind the shutter (both top photos), + 0.2 a side
fo_bezel  = onoff_bezel;                             // ON/OFF bezel diameter: d1ebf7af 6.84, 17abe401 6.89, b5ad942a 6.69, 29241dba 7.1 mm at the 12 mm ring's scale (sd 0.17)
fo_hole   = fo_bezel + 0.5;                    // go/no-go hole over the bezel
fo_t      = 2;                                 // plate: covers the shutter ring's 1.5 mm
fo_u      = [-23, 16];                         // plate length on the strip: the top rises from -20 (2.2 mm step at -25), the strip's flat top ends at +17
fo_lipu   = [-19, 16];                         // the lips stop before the rise
fo_lip    = [1.6, 0.6];                        // lip width, drop below the rail's top: the body beside the rail is 1.1 (front) and 1.5 (rear) mm below it (end view 4eac13e9)
fo_rise   = [[-19.5, 0], [-20, 0.3], [-21.6, 0.7], [-23, 1.0], [-24, 1.3]];   // underside relief [u, z]: traced rise + 0.3 (0 at -20, 0.4 at -21.6, 0.7 at -23, 1.0 at -24)
fo_z0     = cam_top;                           // underside on the strip's top
fo_z1     = fo_z0 + fo_t;
module fo_base() {   // the plate and its rail lips (plate frame); the cap v5 carries the same
    translate([fo_u[0], fo_strip[0] - fo_lip[0], 0]) cube([fo_u[1] - fo_u[0], fo_strip[1] - fo_strip[0] + 2 * fo_lip[0], fo_t]);
    for (v = [fo_strip[0] - fo_lip[0], fo_strip[1]]) translate([fo_lipu[0], v, -fo_lip[1]]) cube([fo_lipu[1] - fo_lipu[0], fo_lip[0], fo_lip[1] + eps]);
}
module fo_holes() {
    translate([0, 0, -2]) cylinder(d = 12 + 0.3, h = fo_t + 4, $fn = 96);              // shutter ring: the position
    translate([fo_fn[0], fo_fn[1], -2]) cylinder(d = 7 + 2.5, h = fo_t + 4, $fn = 64); // Fn: clearance only
}
module fo_local() difference() {
    fo_base();
    fo_holes();
    translate([fo_on[0], fo_on[1], -2]) cylinder(d = fo_hole, h = fo_t + 4, $fn = 96);   // ON/OFF: the go/no-go hole
    translate([-8.8, 0, -2]) linear_extrude(fo_t + 4) polygon([[-1.6, 0.2], [1.6, 0.2], [0, -2.6]]);   // arrow head toward the lens (-v)
    translate([-9.4, 0.2, -2]) cube([1.2, 3.6, fo_t + 4]);                                                         // its shaft
    translate([-21, fo_on[1], -2]) cylinder(d = 1.5, h = fo_t + 4, $fn = 24);                                     // plate 2's mark: a small hole left of ON/OFF
    translate([0, fo_strip[1] + fo_lip[0] + 1, 0]) rotate([90, 0, 0])                  // the underside follows the rise toward the hot shoe
        linear_extrude(fo_strip[1] - fo_strip[0] + 2 * fo_lip[0] + 2) polygon(concat([[fo_rise[0][0], -2]], fo_rise, [[fo_rise[len(fo_rise) - 1][0], -2]]));
}
module fit_onoff() translate([fo_sh[0], fo_sh[1], fo_z0]) fo_local();
module fit_bore() difference() {
    cube([4 * 12 + 2, 14, 10]);
    for (i = [0 : 3]) translate([7 + 12 * i, 7, -1]) cylinder(d = pl_d + fit_bores[i], h = 12, $fn = 64);
    translate([3, 3, 8]) cylinder(d = 2, h = 3, $fn = 16);   // a dimple marks the 6.1 end
}

/* ---------- fit tests ---------- */
module fit_datum() {
    difference() {
        union() {
            translate([stop_x - lip_t, fence_y - lip_t, 0]) cube([deck_x1 - (stop_x - lip_t), cam_rear - (fence_y - lip_t), 2.4]);
            translate([stop_x - lip_t, -cam_front, 0]) cube([lip_t, cam_front + cam_rear, 2.4 + lip_h]);
            translate([fence_x[0], fence_y - lip_t, 0]) cube([fence_x[1] - fence_x[0], lip_t, 2.4 + lip_h]);
        }
        translate([0, 0, -1]) sock_slot(tripod_d, 5);
    }
}
module sg_cut2d() {
    square([sg_l + sg_fit, sg_w + sg_fit], center = true);
    for (s = [-1, 1]) translate([s * sg_pitch / 2, 0]) circle(d = sg_hole_d);
}
module fit_servo() {
    difference() {
        union() { gf_foot(); translate([0, 0, 5 - eps]) rrect(41.5, 41.5, 3.75, plate_t + eps); }
        translate([0, 0, -1]) linear_extrude(20) sg_cut2d();
    }
}

/* ---------- Raspberry Pi bin ---------- */
pi_bin_cx = okb_cx - gf_pitch;
pi_bin_cy = row2_y + gf_pitch;            // three cells: the block row and the two behind it
pi_x      = pi_bin_cx;
pi_y      = pi_bin_cy - (3 * gf_pitch - 0.5) / 2 + pi_y0 + pi_l / 2;
pi_z      = blk_top + pi_stand_h;         // underside of the board
module pi_holes() for (sx = [-1, 1], sy = [-1, 1]) translate([pi_x + sx * pi_hole_w / 2, pi_y + sy * pi_hole_l / 2]) children();
module pi_bin() {
    difference() {
        union() {
            translate([pi_bin_cx, pi_bin_cy, 0]) gf_base(1, 3, blk_slab);
            pi_holes() translate([0, 0, blk_top - eps]) {
                cylinder(d = 6, h = pi_stand_h + eps);
                if (pi_fix == "peg") cylinder(d = 2.5, h = pi_stand_h + 1.4 + 1.2); // through the board and 1.2 above
            }
        }
        if (pi_fix == "m25") pi_holes() translate([0, 0, blk_top]) cylinder(d = 2.1, h = pi_stand_h + 1);
        cam_foot_holes() translate([0, 0, blk_top - tap_depth]) cylinder(d = m3_tap, h = tap_depth + 1);
    }
}

/* ---------- Pi camera arm: mast on the Pi bin, slotted arm, tilting head ---------- */
mast_slot_y = [mast_y - 10, mast_y + 10];
arm_tip_y   = mast_y - arm_reach;        // pivot
module cam_foot_holes() for (dy = [-6, 6]) translate([mast_x - 12, mast_y + dy]) children();
module cam_mast() {
    difference() {
        union() {
            translate([mast_x - 20, mast_y - 15, blk_top]) cube([20, 30, 4]);                   // foot
            translate([mast_x, mast_y - 15, blk_top]) cube([mast_t, 30, mast_h]);              // mast
            translate([mast_x, mast_y - 15, blk_top + 4]) rotate([90, 0, 0]) mirror([0, 0, 1]) // gusset
                linear_extrude(4) polygon([[0, 0], [-16, 0], [0, 40]]);
        }
        cam_foot_holes() translate([0, 0, blk_top - 1]) cylinder(d = m3_d, h = 6);
        for (y = mast_slot_y) translate([mast_x - 1, y, (arm_z_min() + arm_z_max()) / 2]) rotate([0, 90, 0])
            linear_extrude(mast_t + 2) slot2d(arm_z_max() - arm_z_min(), m3_d);
    }
}
function arm_z_min() = blk_top + 30;
function arm_z_max() = blk_top + mast_h - 5;
module cam_arm() {
    difference() {
        translate([mast_x + mast_t, arm_tip_y - 6, arm_z - 6]) cube([arm_t, arm_len, 12]);
        // slot: the two mast screws stay in it from reach 40 to arm_len - 21
        translate([mast_x + mast_t - 1, arm_tip_y + (30 + arm_len - 11) / 2, arm_z]) rotate([0, 90, 0]) linear_extrude(arm_t + 2)
            rotate(90) slot2d(arm_len - 41, m3_d);
        for (dy = [0, 12]) translate([mast_x + mast_t - 1, arm_tip_y + dy, arm_z]) rotate([0, 90, 0]) cylinder(d = m3_tap, h = arm_t + 2);
    }
}
// head in its own frame: pivot at the origin, the arm runs along +Y, X is across the arm (head on the +X side)
module cam_head_local() {
    difference() {
        union() {
            translate([0, -15, -14]) cube([head_t, 31, 28]);                    // pivot plate, 3.3 mm past the lock slot
            translate([0, -18, -15]) cube([32, 3, 30]);                        // camera plate, faces -Y
            for (sx = [-1, 1], sz = [-1, 1]) translate([16 + sx * 10.5, -18, sz * 6.25]) rotate([90, 0, 0]) {
                cylinder(d = 4, h = 2);                                         // standoffs behind the module
                if (cam_fix == "peg") cylinder(d = cam_peg_d, h = 2 + 1 + 1.2);
            }
        }
        translate([-1, 0, 0]) rotate([0, 90, 0]) cylinder(d = m3_d, h = head_t + 2);
        // lock slot: arc of radius 12 around the pivot, so the head can tilt -5 to 65 degrees
        for (a = [-65 : 5 : 0]) hull() for (b = [a, a + 5])
            translate([-1, 12 * cos(b), 12 * sin(b)]) rotate([0, 90, 0]) cylinder(d = m3_d, h = head_t + 2);
        if (cam_fix == "m2") for (sx = [-1, 1], sz = [-1, 1]) translate([16 + sx * 10.5, -14, sz * 6.25]) rotate([90, 0, 0]) cylinder(d = 1.6, h = 10);
    }
}
module cam_head_placed() translate([mast_x + mast_t + arm_t, arm_tip_y, arm_z]) rotate([tilt, 0, 0]) cam_head_local();
// a screw bar with its two holes along Y, spacing apart, holes along X, bar t thick in X (local frame)
module screw_bar_y(spacing, t) {
    difference() {
        translate([0, -spacing / 2 - 6, -4]) cube([t, spacing + 12, 8]);
        for (y = [-spacing / 2, spacing / 2]) translate([-1, y, 0]) rotate([0, 90, 0]) cylinder(d = m3_tap, h = t + 2);
    }
}
module cam_bar_at() translate([mast_x - cam_bar_t, mast_y, arm_z]) screw_bar_y(20, cam_bar_t);


/* ---------- reference bodies (not printed) ---------- */
module usb_keepout() {
    translate([cam_right, usb_y - 6, cam_z + usb_z - 5]) cube([usb_plug_l, 12, 10]);
    translate([cam_right + usb_plug_l, usb_y - 6, cam_z + usb_z - 10]) cube([usb_bend, 12 + usb_bend, 20]);
}
module breadboard() translate([bb_c[0] - 82 / 2, bb_c[1] - 55 / 2, el_top - 2]) cube([82, 55, 8.5]);
module relay_board() translate([relay_c[0] - 34.3 / 2, relay_c[1] - 21.6 / 2, el_top - 1.2]) cube([34.3, 21.6, 11.3]);
module tube(pts, d) for (i = [0 : len(pts) - 2]) hull() { translate(pts[i]) sphere(d = d, $fn = 12); translate(pts[i + 1]) sphere(d = d, $fn = 12); }
cz = cam_z + 2 + usb_d / 2;
pi_usb_y = pi_y - pi_l / 2 + 41.4;
pi_pwr_y = pi_y - pi_l / 2 + 54;
ct = 4.65 + usb_d / 2 + 0.1;
route_usb_cam = [[cam_right + usb_plug_l, usb_y, cam_z + usb_z], [cam_right + usb_plug_l + 12, usb_y, cam_z + usb_z],
    [cam_right + usb_plug_l + 12, clip_y, cz], [clip_x, clip_y - 1.5, cz], [clip_x, clip_y + 4, cz], [66, clip_y + 6.7, cz], [66, cg_y[1] + 2, ct], [70, cg_y[1] + 6, ct], [70, relay_c[1], ct], [66, relay_c[1], el_top + 5],
    [relay_c[0] + relay_l / 2 + 4, relay_c[1], el_top + 5]];
route_usb_ext = [[relay_c[0] + relay_l / 2 + 4, relay_c[1] + 4, el_top + 5], [66, relay_c[1] + 6, el_top + 5], [66, relay_c[1] + 6, ct], [66, 160, ct], [-68, 160, ct],
    [-68, pi_usb_y, ct], [pi_x - pi_w / 2, pi_usb_y, pi_z + 1]];
route_pi_pwr = [[pi_x - pi_w / 2, pi_pwr_y, pi_z + 1], [-74, pi_pwr_y, pi_z + 1], [-78, pi_pwr_y, 1.75], [-90, pi_pwr_y, 1.75]];   // down to the table, off to the wall supply
// servo leads leave each body's bottom end (the end away from the shaft); ON/OFF's runs out in front of its hanger, past the
// back plate and up behind the top frame
route_servo_on = [[on3_bot + 1, on3_ys, on3_zc + 8], [on3_bot + 1, on_hg_y[0] - 1.5, on3_zc + 8], [-34, on_hg_y[0] - 1.5, on3_zc + 8], [-34, 54, on3_zc + 8], [-34, 60, 125], [58, 60, 125], [58, 80, 97], [56, 90, 22], [44, bb_c[1] - 10, el_top + 7]];   // ends plugged into the breadboard
route_servo_pwr = [[80, bb_c[1] + 20, 1.5], [70, bb_c[1] + 20, 1.5], [70, bb_c[1] + 20, 12], [62, bb_c[1] + 20, el_top + 7.5]];   // on the table, up over the USB extension, plugged into the breadboard
route_signal = [[0, bb_c[1] - 20, el_top + 7], [0, relay_c[1] + relay_w / 2 + 3, 24], [pi_x + pi_w / 2 - 3.5, pi_y, pi_z + 1.4 + 8.5 + 0.5]];   // breadboard to the Pi's header pins

rail_y    = [shutter_c[1] - 4.6, shutter_c[1] + 9.0];   // 2026-12-21: the raised middle rail, 13.6 wide, centred 2.2 behind the shutter (PLAN.md, "The rail and the body beside it")
rail_drop = [1.1, 1.5];                       // the body beside it, below the rail's top: in front, behind (end view 4eac13e9)
module camera_body() {
    difference() {
        union() {
            translate([-cam_left, -cam_front, cam_z]) cube([cam_left + cam_right, cam_front + cam_rear, cam_h]);
            translate([grip_x[0], grip_front, cam_z + 20]) cube([grip_x[1] - grip_x[0], -cam_front - grip_front + eps, cam_h - 20]); // grip (inferred)
        }
        box([-cam_left - 1, cam_right + 1], [grip_front - 1, rail_y[0]], [cam_top - rail_drop[0], cam_top + 1]);   // the top in front of the rail
        box([-cam_left - 1, cam_right + 1], [rail_y[1], cam_rear + 1], [cam_top - rail_drop[1], cam_top + 1]);   // and behind it
    }
    translate([cam_right - eps, lug_r[1][0], cam_z + lug_r[2][0]]) cube([lug_r[0] + eps, lug_r[1][1] - lug_r[1][0], lug_r[2][1] - lug_r[2][0]]);
    translate([-cam_left - lug_l[0], lug_l[1][0], cam_z + lug_l[2][0]]) cube([lug_l[0] + eps, lug_l[1][1] - lug_l[1][0], lug_l[2][1] - lug_l[2][0]]);
}
module back_button(c, d, h = 1) translate([c[0], cam_rear - eps, cam_z + c[1]]) rotate([-90, 0, 0]) cylinder(d = d, h = h);
// every button and the shoe at the brief's estimates; OK and ON/OFF themselves are in buttons()
module camera_features() {
    translate([shoe_x[0], shoe_y[0], cam_top - eps]) cube([shoe_x[1] - shoe_x[0], shoe_y[1] - shoe_y[0], shoe_h]);
    translate([shutter_c[0], shutter_c[1], cam_top - eps]) { cylinder(d = shutter_ring, h = 1); cylinder(d = shutter_d, h = 2); }
    translate([fn_c[0], fn_c[1], cam_top - eps]) cylinder(d = fn_d, h = 1);
    translate([onoff_x, onoff_y, cam_top - eps]) difference() { cylinder(d = onoff_bezel, h = 0.3);   // bezel: its measured outside diameter (was drawn 2 mm wider, no source)
    translate([0, 0, -1]) cylinder(d = onoff_d + 0.2, h = 3); }
    translate([ok_x, cam_rear - eps, ok_zc]) rotate([-90, 0, 0]) difference() { cylinder(d = ring_d, h = 1); translate([0, 0, -1]) cylinder(d = 7, h = 3); }
    for (b = [info_c, menu_c, play_c, erase_c]) back_button(b, back_btn_d);
    back_button(movie_c, 6);
    translate([at_end(thumb_e[1]), cam_rear - eps, cam_z + thumb_b[0]]) cube([thumb_e[1] - thumb_e[0], thumb_h, thumb_b[1] - thumb_b[0]]); // thumb rest
}
module lcd() translate([lcd_c[0] - lcd_w / 2, cam_rear, cam_z + lcd_c[1] - lcd_h / 2]) cube([lcd_w, 0.1, lcd_h]);
module ok_button() translate([ok_x, cam_rear, ok_zc]) rotate([-90, 0, 0]) cylinder(d = ok_d, h = ok_face - cam_rear);
module onoff_button() translate([onoff_x, onoff_y, cam_top]) cylinder(d = onoff_d, h = onoff_top - cam_h);
// R13: a fingertip cylinder along each free button's normal, from its face; nothing below the camera plate's top
module finger_back(c, z0 = cam_rear) intersection() {
    translate([c[0], z0, cam_z + c[1]]) rotate([-90, 0, 0]) cylinder(d = finger_d, h = finger_l);
    translate([-200, -200, cam_z]) cube(400);
}
module fingers_other() {
    for (b = [info_c, menu_c, movie_c, play_c, erase_c]) finger_back(b, cam_rear + 1);
    translate([fn_c[0], fn_c[1], cam_top + 1]) cylinder(d = finger_d, h = finger_l);
    translate([shutter_c[0], shutter_c[1], cam_top + 2]) cylinder(d = finger_d, h = finger_l);
}
module fingers_arrows() { finger_back([ok_x, ok_z], ok_face); for (a = [0, 90, 180, 270]) finger_back([ok_x + arrow_r * cos(a), ok_z + arrow_r * sin(a)], cam_rear + 1); }   // v4.2: OK is a free button too
// lens axis from the phone scan 2026-12-10 (mount ring fit, +-1.5): 44.9 mm from the left end, 33.3 up (was 0 / 36.6, unsourced)
lens_x = -8.7;
lens_z = 33.3;
module lens(d, l) translate([lens_x, -cam_front + eps, cam_z + lens_z]) rotate([90, 0, 0]) cylinder(d = d, h = l, $fn = 64);
module lens_keepout() translate([lens_x, -cam_front - 0.2, cam_z + lens_z]) rotate([90, 0, 0]) cylinder(d = 65, h = 150, $fn = 64);
module tripod_access() translate([0, 0, -40]) sock_slot(head_d - 0.5, 40 + cam_z - skin - 0.2);
module door_at(deg) translate([door_x0, -cam_front, cam_z]) rotate([0, deg, 0]) cube([door_len, door_w, 1]);
module door_open() door_at(door_open_deg);
module pi_board() {
    difference() { translate([pi_x - pi_w / 2, pi_y - pi_l / 2, pi_z]) cube([pi_w, pi_l, 1.4]); pi_holes() translate([0, 0, pi_z - 1]) cylinder(d = 2.75, h = 4); }
    translate([pi_x + pi_w / 2 - 3.5 - 2.5, pi_y - 25.5, pi_z + 1.4]) cube([5, 51, 8.5]);
    translate([pi_x - 6, pi_y - pi_l / 2 - 2, pi_z - 1.4]) cube([12, 13, 1.4]);
    translate([pi_x - 8.5, pi_y + pi_l / 2 - 4, pi_z + 1.4]) cube([17, 4, 1.2]);   // camera connector, 22-pin, on the end facing the mast
}
module cam_module() translate([mast_x + mast_t + arm_t, arm_tip_y, arm_z]) rotate([tilt, 0, 0]) translate([16, -18 - 2, 0]) {
    difference() { translate([-12.5, -1, -12]) cube([25, 1, 24]);
        for (sx = [-1, 1], sz = [-1, 1]) translate([sx * 10.5, 1, sz * 6.25]) rotate([90, 0, 0]) cylinder(d = 2.2, h = 3); }
    translate([-4.25, -1 - 5.5, -4.25 + 2.25]) cube([8.5, 5.5, 8.5]);
    translate([-rb_conn_w / 2, 0, -12]) cube([rb_conn_w, 1.2, 5.5]);   // ribbon connector, 15-pin, on the back at the image's bottom edge
}

/* ---------- Pi camera ribbon: Pi Zero camera cable, 22-pin 0.5 mm pitch (Pi) to 15-pin 1 mm pitch (module) ----------
   Route: out of the Pi's connector toward the mast, up 0.8 mm in front of the gusset, a 45 degree fold toward the
   camera's side, across the mast's front face (held there by rb_clip), a second 45 degree fold down, and a U into the
   module's connector from below. The two folds put the contacts of each end against its own board (inferred from the
   cable convention: contacts toward the board at both ends). Source frame. */
rb_w = 16; rb_w22 = 11.5;   // width at the 15-pin and at the 22-pin end
rb_t = 0.4;                 // drawn thickness (the cable is about 0.15)
rb_y = mast_y - 15 - 1;     // the ribbon's plane: 1 mm in front of the mast's front face
rb_conn_w = 16.5;
rb_drop = 23;               // band centre below the arm axis: the clip's top stays 7 mm under the arm
function rot_x(a, v) = [v[0], v[1] * cos(a) - v[2] * sin(a), v[1] * sin(a) + v[2] * cos(a)];
function head_pt(p, az, reach, tl) = [mast_x + mast_t + arm_t, mast_y - reach, az] + rot_x(tl, p);
function bez(p0, p1, p2, p3, n = 8) = [for (i = [0 : n]) let(t = i / n) pow(1 - t, 3) * p0 + 3 * pow(1 - t, 2) * t * p1 + 3 * (1 - t) * t * t * p2 + pow(t, 3) * p3];
rb_xc = mast_x + mast_t + arm_t + 16;   // module centre X
// Pi end: out of the connector (+Y), a flat service loop back over the Pi (it takes the slack: ex mm long, the cable
// lies in three layers 4 mm apart), forward again, a bend up into the ribbon plane, up to the first fold
rb_rl = 2;   // radius of the loop's two half turns
function rb_pi(zf, ex = 0) = let(y0 = pi_y + pi_l / 2, z0 = pi_z + 1.4 + 0.6, y1 = y0 - ex, zt = z0 + 4 * rb_rl, r = rb_y - y0)
    concat([[pi_x, y0 - 2.5, z0]],
           [for (a = [0 : 30 : 180]) [pi_x, y0 + rb_rl * sin(a), z0 + rb_rl * (1 - cos(a))]],
           [for (a = [0 : 30 : 180]) [pi_x, y1 - rb_rl * sin(a), z0 + 3 * rb_rl - rb_rl * cos(a)]],
           [for (a = [0 : 15 : 90]) [pi_x, y0 + r * sin(a), zt + r * (1 - cos(a))]], [[pi_x, rb_y, zf]]);
// module end: from the fold down to the U, into the connector (listed from the fold)
function rb_mod(az, reach, tl, ex = 0) = let(zf = az - rb_drop, d = rot_x(tl, [0, 0, -1]), c = head_pt([16, -19.4, -12], az, reach, tl),
    q = c + 6 * d, zv = min(q[2], zf) - 10 - ex, v = [rb_xc, rb_y, zv])
    concat([[rb_xc, rb_y, zf]], [for (pt = [for (i = [len(bez(q, q + 10 * d, v - [0, 0, 10], v)) - 1 : -1 : 0]) bez(q, q + 10 * d, v - [0, 0, 10], v)[i]]) pt],
           [c, head_pt([16, -19.4, -10.5], az, reach, tl)]);
function plen(ps) = len(ps) < 2 ? 0 : [for (i = [0 : len(ps) - 2]) norm(ps[i + 1] - ps[i])] * [for (i = [0 : len(ps) - 2]) 1];
// centreline length, connector to connector, folds taken as square corners (a 45 degree fold keeps the length)
function rb_len(az, reach, tl, ex = 0) = let(zf = az - rb_drop) plen(rb_pi(zf, ex)) + abs(rb_xc - pi_x) + plen(rb_mod(az, reach, tl));
rb_buy = 300;   // the cable to buy (the 150 mm Zero cable is too short at every arm setting)
// service-loop length that makes the drawn cable rb_buy long: the loop adds 2 mm of cable per mm
function rb_slack(az, reach, tl) = (rb_buy - rb_len(az, reach, tl)) / 2;
module rb_strip(ps, w, along_z = false) for (i = [0 : len(ps) - 2]) hull() for (pt = [ps[i], ps[i + 1]])
    translate(pt) cube(along_z ? [rb_t, rb_t, w] : [w, rb_t, rb_t], center = true);
module ribbon(az = arm_z, reach = arm_reach, tl = tilt) {
    zf = az - rb_drop;
    ex = rb_slack(az, reach, tl);
    assert(ex >= 0, str("the ", rb_buy, " mm ribbon is ", -2 * ex, " mm short at this arm setting"));
    pi = rb_pi(zf, ex);
    n = len(pi);
    rb_strip([for (i = [0 : n - 9]) pi[i]], rb_w22);                     // 22-pin end and the service loop
    rb_strip(concat([for (i = [n - 9 : n - 2]) pi[i]], [pi[n - 1] + [0, 0, rb_w / 2]]), rb_w);   // widens to the full width as it bends up
    rb_strip([[pi_x - rb_w / 2, rb_y, zf], [rb_xc + rb_w / 2, rb_y, zf]], rb_w, true);   // across the mast, between the folds
    m = rb_mod(az, reach, tl);
    rb_strip(concat([m[0] + [0, 0, rb_w / 2]], [for (i = [1 : len(m) - 1]) m[i]]), rb_w);
}
// clip: slides on the mast's front edge (friction, 0.1 mm a side) and holds the ribbon in a 1.4 x 17.2 mm slot against
// the mast's front face. Its front plate reaches over to the Pi's side, so the first fold sits inside it; the ribbon
// comes up into it from below there. Set it 7 mm under the arm.
rbc_x = [pi_x - rb_w / 2 - 2, mast_x + mast_t + 2];
rbc_y = [rb_y - rb_t / 2 - 0.2 - 2, mast_y - 15 + 8];
module rb_clip_local(zf) {
    f = rb_y - rb_t / 2 - 0.2;   // front plate's back face
    box(rbc_x, [rbc_y[0], f], [zf - 11, zf + 11]);                                          // front plate
    box(rbc_x, [rbc_y[0], mast_y - 15], [zf + 8.6, zf + 11]);                               // bridge over the ribbon
    box([pi_x + rb_w / 2 + 1, rbc_x[1]], [rbc_y[0], mast_y - 15], [zf - 11, zf - 8.6]);     // bridge under it, clear of the rising ribbon
    for (x = [[mast_x - 2, mast_x - 0.1], [mast_x + mast_t + 0.1, rbc_x[1]]]) box(x, [mast_y - 15 - 0.01, rbc_y[1]], [zf - 11, zf + 11]);  // side walls
}
module rb_clip() rb_clip_local(arm_z - rb_drop);

// Fasteners at their nominal positions: head, shank (minor diameter where it cuts a thread).
module m3(len, tapped = false) { translate([0, 0, -3]) cylinder(d = 5.5, h = 3); cylinder(d = tapped ? 2.4 : 2.9, h = len); }
module bolts_cam() {
    cam_foot_holes() translate([0, 0, blk_top + 4]) mirror([0, 0, 1]) m3(10, true);
    for (y = mast_slot_y) translate([mast_x + mast_t + arm_t, y, arm_z]) rotate([0, -90, 0]) m3(16, true);
    for (dy = [0, 12]) translate([mast_x + mast_t + arm_t + head_t, arm_tip_y + dy, arm_z]) rotate([0, -90, 0]) m3(8, true);
}
module bolts_j1() for (b = j1_bolts) translate([b[0], b[1], cam_z + 4]) mirror([0, 0, 1]) m3(8, true);
module bolts_onoff() for (z = on_bolt_z) translate([slot_x, up_y - plate_t, z]) rotate([-90, 0, 0]) m3(16, true);
// lever screws in the lever frame: the M3 x 8 horn clamp (its tip on the horn arm) and the M3 x 10 stop screw (tip at u = ut)
module lever_bolt(hang) rotate(hang) translate([lv_clamp_x, 0, 2 + 0.15 + horn_t]) { cylinder(d = 2.4, h = 8); translate([0, 0, 8]) cylinder(d = 5.5, h = 3); }
module stop_bolt(tip, ang, sz) translate(tip) rotate(ang) translate([0, 0, sz]) rotate([-90, 0, 0]) { cylinder(d = 2.4, h = st_len); translate([0, 0, st_len]) cylinder(d = 5.5, h = 3); }
module bolts_lever_onoff() on_lever_frame() lever_bolt(on_hang);   // v4.2: the horn clamp only
module bolts_levers() bolts_lever_onoff();
// SG90 envelope: body, tabs, horn boss, with the body bottom at the origin and the shaft on +Z, at x = 0.
module sg90(arm, body = true, horn = true) {
    if (body) {
        translate([-sg_shaft, -sg_w / 2, 0]) cube([sg_l, sg_w, 22.7]);
        translate([-sg_shaft - (32.2 - sg_l) / 2, -sg_w / 2, sg_tab_z]) cube([32.2, sg_w, 2.5]);
        cylinder(d = 7, h = sg_lever_h - horn_t / 2 - (horn_h - horn_t));   // output shaft boss, up to the horn hub
    }
    if (horn) rotate(arm) translate([0, 0, sg_lever_h - horn_t / 2]) difference() {   // stock single-arm horn: hub below the arm
        union() {
            translate([0, 0, horn_t - horn_h]) cylinder(d = horn_hub_d, h = horn_h);
            hull() { translate([0, -horn_w / 2]) cube([eps, horn_w, horn_t]); translate([horn_len - horn_w_tip / 2, 0]) cylinder(d = horn_w_tip, h = horn_t, $fn = 24); }
        }
        for (i = [0 : horn_holes - 1]) translate([horn_hole1 + i * horn_pitch, 0, -1]) cylinder(d = horn_hole_d, h = horn_t + 2, $fn = 8);
        translate([0, 0, -horn_h]) cylinder(d = 2.2, h = 2 * horn_h);
    }
}
// both servos: shaft along X, body length up; OK's body toward +X, ON/OFF's toward -X (dir); the horn sits in its lever's tunnel
module servo_at(bot, sy, sz, dir = 1) translate([bot, sy, sz]) multmatrix([[0, 0, -dir, 0], [0, dir, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]]) sg90(0, true, false);
module horn_in_lever(hang) rotate(hang) translate([0, 0, lv_mid - horn_t / 2 - sg_lever_h + horn_t / 2]) sg90(0, false, true);
module servo_onoff(body = true, horn = true) {
    if (body) servo_at(on3_bot, on3_ys, on3_zs, -1);
    if (horn) on_lever_frame() horn_in_lever(on_hang);
}

mirror([mirror_out ? 1 : 0, 0, 0]) {
if (part == "camera_plate") camera_plate();
else if (part == "block_onoff") block_onoff();
else if (part == "bracket_onoff") rotate([-90, 0, 0]) translate([0, -up_y, 0]) bracket_onoff();   // print pose: foot on the bed
else if (part == "cradle_onoff") translate([0, 0, -on_br_x0]) rotate([0, -90, 0]) cradle_onoff();  // print pose: back plate on the bed
else if (part == "bar_onoff") rotate([90, 0, 0]) screw_bar(on_bolt_z[1] - on_bolt_z[0]);
else if (part == "cap") translate([0, 0, cap_z1]) rotate([180, 0, 0]) cap(cap_pre);   // print pose: upside down, top face on the bed (turned, not mirrored: v3.3 printed a mirror image)
else if (part == "onoff_inserts") for (i = [0 : len(ins_e) - 1]) translate([i * (ins_fl[0] + 3), 0, cap_z1]) rotate([180, 0, 0]) onoff_insert_local(i);   // print pose: flanges on the bed, no supports
else if (part == "plunger_long") for (i = [0 : len(pl_long) - 1]) translate([(i % 4) * (pl_head_d + 4), floor(i / 4) * (pl_head_d + 4), pl_len + pl_long[i] + pl_head_t]) rotate([180, 0, 0]) plunger_long_local(pl_long[i], i + 1);   // print pose: heads on the bed
else if (part == "plunger_set") for (i = [0 : len(pl_set) - 1]) translate([i * (pl_head_d + 4), 0, pl_len + pl_set[i] + pl_head_t]) rotate([180, 0, 0]) plunger_local(pl_set[i], i + 1);   // print pose: heads on the bed
else if (part == "fit_bore") fit_bore();
else if (part == "fit_onoff") translate([0, 0, fo_z1]) rotate([180, 0, 0]) fit_onoff();   // print pose: top face on the bed, lips up, no supports
else if (part == "lever_onoff") mirror([0, 1, 0]) lever_onoff_shape();   // servo-side face on the bed, nose up
else if (part == "fit_datum") fit_datum();
else if (part == "fit_servo") fit_servo();
else if (part == "pi_bin") pi_bin();
else if (part == "cam_mast") rotate([0, 90, 0]) cam_mast();
else if (part == "cam_arm") rotate([0, 90, 0]) cam_arm();
else if (part == "cam_head") rotate([0, -90, 0]) cam_head_local();
else if (part == "cam_bar") rotate([0, -90, 0]) screw_bar_y(20, cam_bar_t);
else if (part == "elec_bin") elec_bin();
else if (part == "top_frame") translate([0, 0, cg_top[1]]) rotate([180, 0, 0]) translate([0, -on_dy, 0]) top_frame();   // print pose: top face on the bed, the hanger up (turned, not mirrored)
else if (part == "cap_clamp") translate([0, 0, -cc_y[0]]) rotate([90, 0, 0]) cap_clamp();   // print pose: front face on the bed
else if (part == "rb_clip") rotate([90, 0, 0]) translate([0, -rbc_y[0], -(arm_z - rb_drop)]) rb_clip();   // front plate on the bed
else if (part == "none") { }
else {
    camera_plate(); top_frame();
    cap_drilled(); lever_onoff_placed(); plunger();
    pi_bin(); cam_mast(); cam_arm(); cam_head_placed(); cam_bar_at(); rb_clip();
    elec_bin();
    %camera_body(); %camera_features(); %servo_onoff(); #ok_button(); #onoff_button(); %door_open(); %pi_board(); %cam_module();
    %usb_keepout(); %breadboard(); %relay_board(); cables();
}
}
module cables() {
    color("black") tube(route_usb_cam, usb_d);
    color("dimgray") tube(route_usb_ext, usb_d);
    color("red") tube(route_pi_pwr, 3.5);
    color("orange") tube(route_servo_on, 2);
    color("blue") tube(route_servo_pwr, 3);
    color("green") tube(route_signal, 2);
    color("cyan") ribbon();
}
