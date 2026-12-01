#!/usr/bin/env python3
"""Export the ESPET base and removable cover without requiring OpenSCAD.

Requires: pip install trimesh manifold3d
"""

from pathlib import Path

import trimesh
from trimesh.boolean import difference, union


# Keep these values synchronized with espet_enclosure.scad.
BOARD_W, BOARD_H = 163.0, 55.0
CLEARANCE, T, R = 1.0, 2.4, 3.5
REAR_STACK_D, COVER_D = 25.0, 28.0
W, H, BASE_D = 180.0, 65.0, 32.0
TOTAL_D = BASE_D + COVER_D
POST_D, POST_Z_INSET, SCREW_D, HEAD_D = 7.4, 12.0, 3.2, 6.4
NUT_FLAT, NUT_H = 5.7, 2.6
LIP_T, LIP_H = 1.2, 4.0
BX, BZ = (W - BOARD_W) / 2, (H - BOARD_H) / 2

CAMERA = (38, 35, 12, 12, 9)
OLED = (149, 34, 27, 20)
BUTTON = (117, 28, 13, 13)
MIC = (98, 28, 3)
SPEAKER = (36, H / 2, 42)
BATTERY_VENT_X0, BATTERY_VENT_X1 = 108.0, 166.0
BATTERY_VENT_Z0, BATTERY_VENT_SLOTS = 16.0, 6
BATTERY_VENT_H, BATTERY_VENT_GAP = 2.2, 3.2
SWITCH_POS = (118, 12, 14, 8)
CHARGE_POS = (142, 12, 12, 7)


def box(origin, size):
    mesh = trimesh.creation.box(extents=size)
    mesh.apply_translation([origin[i] + size[i] / 2 for i in range(3)])
    return mesh


def cylinder_z(center, diameter, height, bottom=0):
    mesh = trimesh.creation.cylinder(radius=diameter / 2, height=height, sections=40)
    mesh.apply_translation([center[0], center[1], bottom + height / 2])
    return mesh


def cylinder_y(center, diameter, length, start_y, sections=40):
    mesh = trimesh.creation.cylinder(radius=diameter / 2, height=length, sections=sections)
    mesh.apply_transform(trimesh.transformations.rotation_matrix(-1.57079632679, [1, 0, 0]))
    mesh.apply_translation([center[0], start_y + length / 2, center[1]])
    return mesh


def rounded_box(w, d, h, r, origin=(0, 0, 0)):
    x, y, z = origin
    parts = [
        box((x + r, y, z), (w - 2 * r, d, h)),
        box((x, y + r, z), (w, d - 2 * r, h)),
    ]
    for cx in (x + r, x + w - r):
        for cy in (y + r, y + d - r):
            parts.append(cylinder_z((cx, cy), 2 * r, h, z))
    return union(parts, engine="manifold")


def screw_points():
    return [(x, z) for x in (POST_D / 2, W - POST_D / 2)
            for z in (POST_Z_INSET, H - POST_Z_INSET)]


def make_base():
    outer = rounded_box(W, BASE_D, H, R)
    cavity = box((T, T, T), (W - 2 * T, BASE_D + 1, H - 2 * T))
    rails = [
        box((BX - CLEARANCE, BASE_D - T - 1.8, BZ - CLEARANCE),
            (BOARD_W + 2 * CLEARANCE, 1.8, 2.2)),
        box((BX - CLEARANCE, BASE_D - T - 1.8, BZ + BOARD_H + CLEARANCE - 2.2),
            (BOARD_W + 2 * CLEARANCE, 1.8, 2.2)),
        box((BX - CLEARANCE, BASE_D - T - 1.8, BZ - CLEARANCE),
            (2.2, 1.8, BOARD_H + 2 * CLEARANCE)),
        box((BX + BOARD_W + CLEARANCE - 2.2, BASE_D - T - 1.8, BZ - CLEARANCE),
            (2.2, 1.8, BOARD_H + 2 * CLEARANCE)),
    ]
    posts = [cylinder_y((x, z), POST_D, 8, BASE_D - POST_D / 2 - T)
             for x, z in screw_points()]
    # Mirror the OpenSCAD model: hollow the tray first, then add the posts
    # inside its cavity. Cutting after the union would accidentally remove them.
    shell = difference([outer, cavity], engine="manifold")
    base = union([shell, *rails, *posts], engine="manifold")

    cutters = []
    for z in _frange(SPEAKER[1] - SPEAKER[2] / 2 + 4,
                     SPEAKER[1] + SPEAKER[2] / 2 - 4, 3.2):
        cutters.append(box((SPEAKER[0] - SPEAKER[2] / 2 + 4, -0.1, z - 1.1),
                           (SPEAKER[2] - 8, T + 0.3, 2.2)))
    for index in range(BATTERY_VENT_SLOTS):
        cutters.append(box((
            BATTERY_VENT_X0, -0.1,
            BATTERY_VENT_Z0 + index * (BATTERY_VENT_H + BATTERY_VENT_GAP)),
            (BATTERY_VENT_X1 - BATTERY_VENT_X0, T + 0.3, BATTERY_VENT_H)))
    cutters.append(box((SWITCH_POS[0] - SWITCH_POS[2] / 2,
                        SWITCH_POS[1] - SWITCH_POS[3] / 2, H - T - 0.1),
                       (SWITCH_POS[2], SWITCH_POS[3], T + 0.3)))
    cutters.append(box((CHARGE_POS[0] - CHARGE_POS[2] / 2,
                        CHARGE_POS[1] - CHARGE_POS[3] / 2, H - T - 0.1),
                       (CHARGE_POS[2], CHARGE_POS[3], T + 0.3)))
    for x, z in screw_points():
        cutters.append(cylinder_y(
            (x, z), NUT_FLAT / 0.8660254, NUT_H,
            BASE_D - POST_D / 2 - T + (8 - NUT_H), sections=6))
    return difference([base, *cutters], engine="manifold")


def make_cover():
    outer = rounded_box(W, COVER_D, H, R, origin=(0, BASE_D, 0))
    cavity = box((T, BASE_D - 0.1, T), (W - 2 * T, COVER_D - T + 0.2, H - 2 * T))
    lip_inset = T + 0.35
    lip_span_x, lip_span_z = W - 2 * lip_inset, H - 2 * lip_inset
    # A ring, not a panel: the central opening must remain empty.
    lip_parts = [
        box((lip_inset, BASE_D - LIP_H, lip_inset), (lip_span_x, LIP_H, LIP_T)),
        box((lip_inset, BASE_D - LIP_H, lip_inset + lip_span_z - LIP_T),
            (lip_span_x, LIP_H, LIP_T)),
        box((lip_inset, BASE_D - LIP_H, lip_inset), (LIP_T, LIP_H, lip_span_z)),
        box((lip_inset + lip_span_x - LIP_T, BASE_D - LIP_H, lip_inset),
            (LIP_T, LIP_H, lip_span_z)),
    ]
    cover = union([outer, *lip_parts], engine="manifold")

    front_y = BASE_D + COVER_D - T - 0.1
    cutters = [
        cavity,
        box((CAMERA[0] - CAMERA[2] / 2, front_y, CAMERA[1] - CAMERA[3] / 2),
            (CAMERA[2], T + 0.3, CAMERA[3])),
        cylinder_y((CAMERA[0], CAMERA[1]), CAMERA[4], T + 0.3, front_y),
        box((OLED[0] - OLED[2] / 2, front_y, OLED[1] - OLED[3] / 2),
            (OLED[2], T + 0.3, OLED[3])),
        box((BUTTON[0] - BUTTON[2] / 2, front_y, BUTTON[1] - BUTTON[3] / 2),
            (BUTTON[2], T + 0.3, BUTTON[3])),
        cylinder_y((MIC[0], MIC[1]), MIC[2], T + 0.3, front_y),
    ]
    for x, z in screw_points():
        cutters.append(cylinder_y((x, z), SCREW_D, COVER_D + 1, BASE_D - 0.1))
        cutters.append(cylinder_y((x, z), HEAD_D, 2.2, BASE_D + COVER_D - 2.2))
    return difference([cover, *cutters], engine="manifold")


def _frange(start, stop, step):
    value = start
    while value <= stop + 1e-9:
        yield value
        value += step


def export(mesh, filename):
    if not mesh.is_volume:
        raise RuntimeError(f"{filename} is not watertight")
    mesh.remove_unreferenced_vertices()
    mesh.export(filename)
    print(f"Wrote {filename}: {len(mesh.faces)} triangles, bounds={mesh.extents.round(2)} mm")


if __name__ == "__main__":
    output = Path(__file__).resolve().parent
    export(make_base(), output / "base.stl")
    export(make_cover(), output / "cover.stl")
