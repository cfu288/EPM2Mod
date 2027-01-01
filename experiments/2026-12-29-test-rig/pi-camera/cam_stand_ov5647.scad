// Stand for the innomaker CAM-OV5647 board at the outer edge of the tray, level with the camera's screen. It screws onto
// the Pi bin's two pilot holes (made for the camera mast) and reaches over the empty part of the electronics bin.
// Source frame of the harness (X mirrored, +Y toward the outer edge, Z up from the table); every export is mirrored back.
include <../harness/harness.scad>
part = "none";       // draws nothing from harness.scad
n = "stand";         // stand | clamp | fit | placed_* (assembly position, used by release/check.py)

/* ---------- measure these on the real board ---------- */
board_w  = 39.0;     // along the ribbon's edge (maker)
board_h  = 39.0;     // from the ribbon's edge to the opposite edge (maker)
board_t  = 1.6;      // usual thickness, not published; the clamps take 1.2 to 2.0

/* ---------- where the lens is ---------- */
lens_at  = [1.5, 133, 45];   // front of the lens; it looks straight along -Y
lens_len = 23;       // board's front face to the lens's front: 22 to the image plane (maker) + 1 for the sensor (inferred)

/* ---------- board frame, in its own frame: board's front centre at the origin, lens along -Y, ribbon edge at -Z ---------- */
fit      = 0.3;      // gap at each edge of the board
ledge    = 3;        // the board's front rests on this rim
ft       = 4;        // rim thickness in front of the board
wall     = 2.4;
scr_x    = 3.5;      // clamp screw outside the board's edge
bar_t    = 3;        // clamp thickness
lift     = 0.6;      // clamp's feet
foot     = 5;        // the clamps touch the board only in its corners: copper pads, no parts there in the maker's photo
bw2 = board_w / 2; bh2 = board_h / 2;   // the ribbon leaves at -Z, so its edge runs along x
half_x   = bw2 + 7.5;
half_z   = bh2 + fit + wall;
module win2d() { a = bw2 - ledge; b = bh2 - ledge; c = 9;   // 45 degree corners: a short bridge in print, thicker corners under the clamps
    polygon([[a, b - c], [a - c, b], [c - a, b], [-a, b - c], [-a, c - b], [c - a, -b], [a - c, -b], [a, c - b]]); }
module along_y(y0, y1) translate([0, y0, 0]) rotate([-90, 0, 0]) linear_extrude(y1 - y0) children();
module pocket() {
    box([-bw2 - fit, bw2 + fit], [0, board_t + 1], [-bh2 - fit, bh2 + fit]);
    // the edge that prints as a ceiling slopes 45 degrees, so that it does not sag onto the board
    translate([-bw2 - fit, 0, -bh2 - fit]) linear_extrude(2 * (bh2 + fit)) polygon([[eps, 0], [-board_t, board_t], [-board_t, board_t + 1], [eps, board_t + 1]]);
    box([-11.5, 11.5], [0, board_t + 1], [-half_z - 1, 0]);                                  // the ribbon's way out
}
module frame() difference() {
    box([-half_x, half_x], [-ft, board_t], [-half_z, half_z]);
    along_y(-ft - 1, board_t + 1) win2d();
    pocket();
    for (s = [-1, 1]) translate([s * (bw2 + scr_x), -ft - 1, 0]) rotate([-90, 0, 0]) cylinder(d = m3_tap, h = ft + board_t + 2);
}
module clamp_local() difference() {   // clamp for the +X edge; the other edge takes the same part turned round
    union() {
        box([bw2 + 0.5, half_x], [lift, lift + bar_t], [-bh2, bh2]);
        box([half_x - 1.5, half_x], [0, lift + eps], [-bh2, bh2]);
        for (s = [-1, 1]) box([bw2 - 3, half_x], [lift, lift + bar_t], s > 0 ? [bh2 - foot, bh2] : [-bh2, foot - bh2]);
        for (s = [-1, 1]) box([bw2 - 3, bw2 - 0.5], [0, lift + eps], s > 0 ? [bh2 - foot, bh2] : [-bh2, foot - bh2]);
    }
    translate([bw2 + scr_x, -1, 0]) rotate([-90, 0, 0]) cylinder(d = m3_d, h = 10);
}
module fit_ring() difference() {
    box([-bw2 - fit - wall, bw2 + fit + wall], [-1.2, board_t], [-half_z, half_z]);
    along_y(-ft - 1, board_t + 1) win2d();
    pocket();
}
// the ribbon's edge turned to the Pi's side: the film then needs a quarter twist and no fold
module at_board() translate(lens_at + [0, lens_len, 0]) rotate([0, 90, 0]) children();

/* ---------- stand ---------- */
bz    = blk_top;                    // top of the Pi bin
ez    = el_top + 0.2;               // over the electronics bin, 2 mm higher
pt    = 4;                          // foot thickness: M3 x 10 goes 6 mm into the bin, as for the mast
fy    = lens_at[1] + lens_len;      // board's front face
bar_x = [lens_at[0] - half_z, lens_at[0] + 17];   // stops short of the relay board
tie_x = [-15, 9]; tie_y = 82;       // tongue: the wires are strapped onto its end
pi_top = pi_z + 1.4;
module stand() difference() {
    union() {
        box([-53, -21.5], [113, 147], [bz, bz + pt]);                                        // foot on the Pi bin
        box([-24, -21.5], [113, fy + board_t], [bz, ez + pt]);
        box([-24, bar_x[1]], [132, fy + board_t], [ez, ez + pt]);                            // base, over the electronics bin
        box([-24 + eps, -21.5], [132, 147], [bz, ez + pt]);
        box(tie_x, [tie_y, 133], [ez, ez + 3]);                                              // tongue for the wires
        box([lens_at[0] - half_z, lens_at[0] + half_z], [fy - ft, fy + board_t], [ez + (lens_at[0] + half_z > bar_x[1] ? pt : 0), lens_at[2] - half_x + eps]);
        box([lens_at[0] - half_z, bar_x[1]], [fy - ft, fy + board_t], [ez, lens_at[2] - half_x + eps]);
        for (x = [lens_at[0] - half_z, lens_at[0] + 17]) translate([x, 0, 0]) rotate([90, 0, 90]) linear_extrude(4)   // two ribs beside the window
            polygon([[133, ez + pt - 1], [fy - ft + eps, ez + pt - 1], [fy - ft + eps, 52]]);
        for (sx = [-1, 1]) {                                                                 // two fingers over the Pi's rear corners
            x = pi_x + sx * pi_hole_w / 2;
            box([x - 2.5, x + 2.5], [pi_y + pi_l / 2 - 1.9, 118], [pi_top + 0.5, pi_top + 2.5]);
            box([x - 2.5, x + 2.5], [113, 118], [bz + pt - eps, pi_top + 2.5]);
        }
        at_board() frame();
    }
    cam_foot_holes() translate([0, 0, bz - 1]) cylinder(d = m3_d, h = pt + 2);
    cam_foot_holes() translate([0, 0, bz + pt]) cylinder(d = 7, h = 20);
    box([-10, 4], [94, 98], [ez - 1, ez + 4]);                                               // strap slot
    at_board() { along_y(-ft - 1, board_t + 1) win2d(); pocket(); }
}

/* ---------- reference bodies: maker's numbers and photos, not the real board ---------- */
module ref_board() {
    rotate([-90, 0, 0]) linear_extrude(board_t) offset(3.2) square([board_w - 6.4, board_h - 6.4], center = true);
    box([-10.5, 10.5], [-8, eps], [-10.5, 10.5]);                                            // lens holder, in line with the board
    hull() for (z = [-11, 11]) translate([0, eps, z]) rotate([90, 0, 0]) cylinder(d = 5, h = 8);
    hull() for (x = [-11, 11]) translate([x, eps, 0]) rotate([90, 0, 0]) cylinder(d = 5, h = 8); // its two screw ears, drawn on both axes
    translate([0, -7, 0]) rotate([90, 0, 0]) cylinder(d = 16, h = 7);
    translate([0, -7, 0]) rotate([90, 0, 0]) cylinder(d = 12, h = lens_len - 8);
    translate([0, 5.8 - lens_len, 0]) rotate([90, 0, 0]) cylinder(d = 14, h = 5.8);
    box([-10.4, 10.4], [board_t - eps, board_t + 2.6], [-bh2 + 1, -bh2 + 8]);                // ribbon connector
}
module ref_parts() translate([0, board_t, 0]) difference() {                                 // room for the parts on the back
    box([1 - bw2, bw2 - 1], [0, 3], [1 - bh2, bh2 - 1]);
    for (x = [-1, 1], z = [-1, 1]) translate([x * bw2, 1, z * bh2]) cube([13, 8, 13], center = true);
}
module ref_hand() translate([0, -lens_len, 0]) rotate([-90, 0, 0]) difference() { cylinder(d = 30, h = 12); translate([0, 0, -1]) cylinder(d = 14.2, h = 14); }
module foot_screws() cam_foot_holes() translate([0, 0, bz + pt]) mirror([0, 0, 1]) m3(10, true);
module clamp_screws() for (s = [-1, 1]) translate([s * (bw2 + scr_x), board_t + lift + bar_t, 0]) rotate([90, 0, 0]) m3(8, true);
// the tray as it is in the owner's photos (2026-12-31): the electronics bin turned round, a small breadboard, the relay
module turned() translate([2 * el_cx, 2 * el_cy, 0]) rotate(180) children();
module real_board() box([20, 57], [83, 123], [el_top - 2, 17.5]);
module real_plugs() {   // jumper plugs: on the breadboard and on the Pi's header (14 mm housings)
    box([18.5, 22], [92, 101], [17.5, 32]); box([28, 38], [100, 119], [17.5, 32]); box([53, 58], [112, 122], [17.5, 32]);
    box([pi_x + pi_w / 2 - 6, pi_x + pi_w / 2 - 1], [pi_y - 26, pi_y - 1], [pi_top + 2.5, pi_top + 19]);
}
module real_cap() translate([31.5, 88, 20]) cylinder(d = 17, h = 35);
module real_relay() turned() translate([relay_c[0] - 34.3 / 2, relay_c[1] - 21.6 / 2, el_top - 1.2]) cube([34.3, 21.6, 16]);

// film cable, connector to connector: out of the Pi along +Y, into the board along +X, contacts toward both boards
fb0 = [pi_x, pi_y + pi_l / 2 - 1, pi_top + 0.6];
fb1 = lens_at + [-bh2 + 1, lens_len + board_t + 1.2, 0];
// Bezier through control points found by a search for 140 mm and wide bends: the slack hangs in one loop behind the tray's corner
fc  = [fb0, fb0 + [0, 41.8, 0], [-153.9, 142.5, 61.9], [-8.7, 230.9, 37.3], fb1 - [40, 0, 0], fb1];
fk  = [1, 5, 10, 10, 5, 1];
fp  = [for (i = [0 : 40]) let(t = i / 40, p = [for (k = [0 : 5]) fk[k] * pow(1 - t, 5 - k) * pow(t, k) * fc[k]]) p[0] + p[1] + p[2] + p[3] + p[4] + p[5]];
film_len = plen(fp);
film_min = plen(bez(fb0, fb0 + [0, 30, 0], fb1 - [22, 0, 0], fb1, 40));
function film_w(i) = let(t = (i <= 1 ? 0 : i >= 39 ? 1 : i / 40), s = t * t * (3 - 2 * t)) [cos(90 * s), 0, sin(90 * s)];   // width direction: along X at the Pi, along Z at the board
module film() for (i = [0 : len(fp) - 2]) hull() for (j = [i, i + 1]) for (e = [-1, 1])
    translate(fp[j] + film_w(j) * e * (j > 36 ? 7.5 : 5.5)) cube(0.3, center = true);

mirror([1, 0, 0]) {
if (n == "stand") translate([0, 0, -bz]) stand();                               // print pose: as it stands
else if (n == "clamp") for (i = [0, 1]) translate([i * 14, 0, lift + bar_t]) rotate([-90, 0, 0]) clamp_local();
else if (n == "fit") translate([0, 0, 1.2]) rotate([90, 0, 0]) fit_ring();
else if (n == "placed_stand") stand();
else if (n == "placed_clamps") at_board() translate([0, board_t, 0]) { clamp_local(); rotate([0, 180, 0]) clamp_local(); }
else if (n == "placed_board") at_board() ref_board();
else if (n == "placed_parts") at_board() ref_parts();
else if (n == "placed_hand") at_board() ref_hand();
else if (n == "placed_footscrews") foot_screws();
else if (n == "placed_clampscrews") at_board() clamp_screws();
else if (n == "placed_film") film();
else if (n == "placed_pibin") pi_bin();
else if (n == "placed_pi") pi_board();
else if (n == "placed_elecbin") turned() elec_bin();
else if (n == "placed_breadboard") real_board();
else if (n == "placed_plugs") real_plugs();
else if (n == "placed_cap") real_cap();
else if (n == "placed_relay") real_relay();
else if (n == "echo") echo(str("OV{\"lens\":", lens_at, ",\"film\":", film_len, ",\"film_min\":", film_min, ",\"fp\":", fp, ",\"m3_tap\":", m3_tap, ",\"bw2\":", bw2, ",\"tip\":", board_t + lift + bar_t - 8, "}"));
else assert(false, str("unknown body ", n));
}
