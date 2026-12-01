// ESPET — one breadboard enclosure with a removable cover
//
// This is ONE device enclosure, not a front device plus a separate battery/speaker box.
// The 400-point breadboard is the single structural assembly. Tape the 40 mm speaker
// and battery board to its back, lower that assembly into base(), then fasten the
// removable cover() over its front.
//
// Export workflow:
//   PART = "base"      -> export base.stl
//   PART = "cover"     -> export cover.stl
//   PART = "assembly"  -> check the complete enclosure; do not export this view

PART = "assembly";   // "base", "cover", or "assembly"

// ── Measured hardware envelope (mm) ─────────────────────────────────────────
// Measured 830-hole breadboard: 163 x 55 mm.
BOARD_W = 163;
BOARD_H = 55;
BOARD_T = 9;
CLEARANCE = 1.0;     // clearance around the breadboard

// Speaker + battery board are attached with double-sided tape to the breadboard's back.
// This depth is deliberately empty: it is NOT a second printed hardware compartment.
REAR_STACK_D = 25;

// ── Case dimensions ─────────────────────────────────────────────────────────
T = 2.4;             // printable wall thickness
R = 3.5;             // outside corner radius
// User-selected outside face is 180 x 65 mm; 60 mm total depth is split
// between the rear taped stack and the front-facing electronics.
W = 180;
H = 65;
BASE_D = 32;
COVER_D = 28;
TOTAL_D = BASE_D + COVER_D;

// ── Fasteners ───────────────────────────────────────────────────────────────
SCREW_D = 3.2;       // M3 clearance
HEAD_D = 6.4;        // recessed M3 head diameter
POST_D = 7.4;
POST_Z_INSET = 12;
NUT_FLAT = 5.7;      // standard M3 hex-nut width across flats
NUT_H = 2.6;
SCREW_LENGTH = 30;   // M3 countersunk machine screw, cover to nut trap
LIP_T = 1.2;         // cover locating lip; includes printer tolerance
LIP_H = 4;

// ── Breadboard location; all face cutouts are referenced to this origin ──────
BX = (W - BOARD_W) / 2;
BZ = (H - BOARD_H) / 2;

// Component openings in [x, z], measured from the case lower-left corner.
// These retain the front layout from the former two-layer concept.
CAMERA = [38, 35, 12, 12, 9]; // x, z, square W/H, lens diameter
OLED   = [149, 34, 27, 20];
BUTTON = [117, 28, 13, 13];
MIC    = [98, 28, 3];

// Rear-facing 40 mm speaker grille. The speaker is taped to the left rear;
// the battery shield occupies the right rear, as in the reference photo.
SPEAKER = [36, H / 2, 42];
GRILLE_SLOT_W = 2.2;
GRILLE_SLOT_GAP = 3.2;

// Battery-shield ventilation: separate from the speaker grille, on the rear-right
// base wall where the taped charging/boost electronics sit.
BATTERY_VENT_X0 = 108;
BATTERY_VENT_X1 = 166;
BATTERY_VENT_Z0 = 16;
BATTERY_VENT_SLOTS = 6;
BATTERY_VENT_H = 2.2;
BATTERY_VENT_GAP = 3.2;

// The battery USB-A output and ESP32 USB-C are joined by a short internal cable.
// Only the battery switch and charging port need external access.
SWITCH_POS = [118, 12, 14, 8];           // top of base
CHARGE_POS = [142, 12, 12, 7];           // top of base

$fn = 40;

module rounded_box(w, d, h, r) {
    hull()
        for (x = [r, w-r])
            for (y = [r, d-r])
                for (z = [r, h-r])
                    translate([x, y, z]) sphere(r=r);
}

module screw_post(height) {
    difference() {
        cylinder(d=POST_D, h=height);
        translate([0, 0, -0.1]) cylinder(d=SCREW_D, h=height+0.2);
        // Open toward the base cavity so an M3 hex nut can be pressed in
        // before the cover is installed.
        translate([0, 0, height-NUT_H])
            cylinder(d=NUT_FLAT/cos(30), h=NUT_H+0.1, $fn=6);
    }
}

module countersunk_screw(depth) {
    cylinder(d=SCREW_D, h=depth + 0.2);
    translate([0, 0, depth - 2.1]) cylinder(d1=SCREW_D, d2=HEAD_D, h=2.2);
}

module screw_points() {
    // Posts sit just outside the breadboard's long edges, rather than in its
    // corners, so they cannot collide with the 163 × 55 mm board.
    for (x = [POST_D/2, W-POST_D/2])
        for (z = [POST_Z_INSET, H-POST_Z_INSET])
            children();
}

// Four thin strips form a locating ring. Do not replace this with one solid
// cube: the center must stay open so the cover remains a true hollow tray.
module locating_lip() {
    LIP_INSET = T+0.35;
    LIP_SPAN_X = W-2*LIP_INSET;
    LIP_SPAN_Z = H-2*LIP_INSET;
    translate([LIP_INSET, BASE_D-LIP_H, LIP_INSET])
        cube([LIP_SPAN_X, LIP_H, LIP_T]);
    translate([LIP_INSET, BASE_D-LIP_H, LIP_INSET+LIP_SPAN_Z-LIP_T])
        cube([LIP_SPAN_X, LIP_H, LIP_T]);
    translate([LIP_INSET, BASE_D-LIP_H, LIP_INSET])
        cube([LIP_T, LIP_H, LIP_SPAN_Z]);
    translate([LIP_INSET+LIP_SPAN_X-LIP_T, BASE_D-LIP_H, LIP_INSET])
        cube([LIP_T, LIP_H, LIP_SPAN_Z]);
}

// The base holds the complete breadboard assembly. Four small rails support the board
// while leaving its taped rear surface, speaker, and battery free of printed plastic.
module base() {
    difference() {
        union() {
            difference() {
                rounded_box(W, BASE_D, H, R);
                translate([T, T, T]) cube([W-2*T, BASE_D+1, H-2*T]);
            }

            // Board support rails at the removable-cover seam.
            translate([BX-CLEARANCE, BASE_D-T-1.8, BZ-CLEARANCE])
                cube([BOARD_W+2*CLEARANCE, 1.8, 2.2]);
            translate([BX-CLEARANCE, BASE_D-T-1.8, BZ+BOARD_H+CLEARANCE-2.2])
                cube([BOARD_W+2*CLEARANCE, 1.8, 2.2]);
            translate([BX-CLEARANCE, BASE_D-T-1.8, BZ-CLEARANCE])
                cube([2.2, 1.8, BOARD_H+2*CLEARANCE]);
            translate([BX+BOARD_W+CLEARANCE-2.2, BASE_D-T-1.8, BZ-CLEARANCE])
                cube([2.2, 1.8, BOARD_H+2*CLEARANCE]);

            // Four posts receive screws from the cover.
            screw_points()
                translate([0, BASE_D-POST_D/2-T, 0]) rotate([-90, 0, 0]) screw_post(8);
        }

        // Back speaker grille: sound exits through the base, behind the taped speaker.
        for (z = [SPEAKER[1]-SPEAKER[2]/2+4 : GRILLE_SLOT_GAP : SPEAKER[1]+SPEAKER[2]/2-4])
            translate([SPEAKER[0]-SPEAKER[2]/2+4, -0.1, z-GRILLE_SLOT_W/2])
                cube([SPEAKER[2]-8, T+0.3, GRILLE_SLOT_W]);

        // Independent rear ventilation slots for the battery shield's charger/boost IC.
        for (i = [0 : BATTERY_VENT_SLOTS-1])
            translate([BATTERY_VENT_X0, -0.1, BATTERY_VENT_Z0+i*(BATTERY_VENT_H+BATTERY_VENT_GAP)])
                cube([BATTERY_VENT_X1-BATTERY_VENT_X0, T+0.3, BATTERY_VENT_H]);

        // Battery shield switch and charging-port openings on the top.
        translate([SWITCH_POS[0]-SWITCH_POS[2]/2, SWITCH_POS[1]-SWITCH_POS[3]/2, H-T-0.1])
            cube([SWITCH_POS[2], SWITCH_POS[3], T+0.3]);
        translate([CHARGE_POS[0]-CHARGE_POS[2]/2, CHARGE_POS[1]-CHARGE_POS[3]/2, H-T-0.1])
            cube([CHARGE_POS[2], CHARGE_POS[3], T+0.3]);
    }
}

// The cover is one removable faceplate. Its locating lip prevents lateral movement;
// four M3 screws make it easy to remove for wiring or battery service.
module cover() {
    difference() {
        union() {
            translate([0, BASE_D, 0])
                difference() {
                    rounded_box(W, COVER_D, H, R);
                    translate([T, -0.1, T]) cube([W-2*T, COVER_D-T+0.2, H-2*T]);
                }

            // Locating ring nests just inside the base opening.
            locating_lip();
        }

        // Camera square and lens aperture.
        translate([CAMERA[0]-CAMERA[2]/2, BASE_D+COVER_D-T-0.1, CAMERA[1]-CAMERA[3]/2])
            cube([CAMERA[2], T+0.3, CAMERA[3]]);
        translate([CAMERA[0], BASE_D+COVER_D-T-0.1, CAMERA[1]])
            rotate([-90, 0, 0]) cylinder(d=CAMERA[4], h=T+0.3);

        // OLED, push-to-talk button, and microphone windows.
        translate([OLED[0]-OLED[2]/2, BASE_D+COVER_D-T-0.1, OLED[1]-OLED[3]/2])
            cube([OLED[2], T+0.3, OLED[3]]);
        translate([BUTTON[0]-BUTTON[2]/2, BASE_D+COVER_D-T-0.1, BUTTON[1]-BUTTON[3]/2])
            cube([BUTTON[2], T+0.3, BUTTON[3]]);
        translate([MIC[0], BASE_D+COVER_D-T-0.1, MIC[1]])
            rotate([-90, 0, 0]) cylinder(d=MIC[2], h=T+0.3);
        // Cover screw holes and recessed heads; screws are inserted from the front.
        screw_points()
            translate([0, BASE_D+COVER_D-T-0.1, 0]) rotate([-90, 0, 0]) countersunk_screw(T+0.3);
    }
}

if (PART == "base") {
    color("SlateGray") base();
} else if (PART == "cover") {
    color("Gainsboro") cover();
} else {
    color("SlateGray") base();
    color("Gainsboro") cover();
}
