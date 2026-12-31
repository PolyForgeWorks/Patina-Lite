# SPDX-License-Identifier: GPL-3.0-or-later

"""
Fast UV-Seam-Safe BMesh Dual-Curvature & Cavity Baker for Patina (EEVEE Next & Cycles Parity).

Automatically welds split UV-seam vertices inside a temporary analysis BMesh (common in
imported glTF/GLB, FBX & OBJ game assets) so mirror/UV seams NEVER create false wear stripes!
Maps true continuous surface convexity (`patina_edge`) and concavity (`patina_cavity`) back
to every original vertex via mathutils.kdtree.KDTree in milliseconds.
"""

import math
import bmesh
from mathutils import Vector, kdtree

ATTR_EDGE = "patina_edge"
ATTR_CAVITY = "patina_cavity"


def _ensure_float_point_attr(mesh, name):
    attr = mesh.attributes.get(name)
    if attr is not None:
        if attr.domain == "POINT" and attr.data_type == "FLOAT":
            return attr
        mesh.attributes.remove(attr)
    return mesh.attributes.new(name=name, type="FLOAT", domain="POINT")


def has_patina_attributes(obj):
    if not obj or obj.type != "MESH" or not obj.data:
        return False
    attrs = obj.data.attributes
    return (ATTR_EDGE in attrs) and (ATTR_CAVITY in attrs)


def bake_curvature_attributes(obj, smooth_passes=1, sensitivity=1.0):
    """
    Compute UV-seam-free `patina_edge` (convexity) and `patina_cavity` (concavity) vertex
    attributes on a Mesh object in pure BMesh.

    Returns (vert_count, edge_nonzero_ratio, cavity_nonzero_ratio).
    """
    if not obj or obj.type != "MESH" or not obj.data:
        return (0, 0.0, 0.0)

    mesh = obj.data
    orig_count = len(mesh.vertices)
    if orig_count == 0:
        return (0, 0.0, 0.0)

    # Record original vertex coordinates before temporary seam-welding
    orig_cos = [v.co.copy() for v in mesh.vertices]

    # Build temporary welded analysis BMesh (eliminates fake UV-seam / mirror-seam stripes!)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    n_verts = len(bm.verts)
    if n_verts == 0:
        bm.free()
        return (orig_count, 0.0, 0.0)

    # 1. Signed dihedral angle across manifold edges with smooth-surface deadzone
    edge_max = [0.0] * n_verts
    edge_sum = [0.0] * n_verts
    cav_max = [0.0] * n_verts
    cav_sum = [0.0] * n_verts
    deg = [0] * n_verts

    EDGE_DEADZONE = math.radians(15.0)
    CAV_DEADZONE = math.radians(12.0)
    FULL_RANGE = math.radians(76.0)

    for e in bm.edges:
        if len(e.link_faces) != 2:
            # Never fabricate wear on open boundary/UV seams
            continue

        f0, f1 = e.link_faces[0], e.link_faces[1]
        n0 = f0.normal
        n1 = f1.normal
        dot = max(-1.0, min(1.0, n0.dot(n1)))
        angle = math.acos(dot)

        for v in e.verts:
            deg[v.index] += 1

        if angle < CAV_DEADZONE:
            continue

        c0 = f0.calc_center_median()
        c1 = f1.calc_center_median()
        sign = -n0.dot(c1 - c0)

        if sign > 1e-6 and angle > EDGE_DEADZONE:
            strength = min(1.0, (angle - EDGE_DEADZONE) / FULL_RANGE)
            for v in e.verts:
                idx = v.index
                if strength > edge_max[idx]:
                    edge_max[idx] = strength
                edge_sum[idx] += strength
        elif sign < -1e-6 and angle > CAV_DEADZONE:
            strength = min(1.0, (angle - CAV_DEADZONE) / FULL_RANGE)
            for v in e.verts:
                idx = v.index
                if strength > cav_max[idx]:
                    cav_max[idx] = strength
                cav_sum[idx] += strength

    # 2. High-threshold local mean curvature (catches tight bevels & deep hollows cleanly)
    raw_edge = [0.0] * n_verts
    raw_cav = [0.0] * n_verts
    neighbors = [[] for _ in range(n_verts)]
    welded_cos = [None] * n_verts

    for v in bm.verts:
        i = v.index
        co = v.co
        welded_cos[i] = co.copy()
        vn = v.normal
        nbs = []
        avg_disp = Vector((0.0, 0.0, 0.0))
        avg_len = 0.0
        for e in v.link_edges:
            ov = e.other_vert(v)
            nbs.append(ov.index)
            diff = ov.co - co
            dlen = diff.length
            if dlen > 1e-7:
                avg_disp += diff / dlen
                avg_len += 1.0
        neighbors[i] = nbs

        lap_convex = 0.0
        lap_concave = 0.0
        if avg_len > 0.0 and vn.length_squared > 1e-8:
            proj = (avg_disp / avg_len).dot(vn)
            if proj < -0.17:
                lap_convex = min(1.0, (-proj - 0.17) * 2.6)
            elif proj > 0.11:
                lap_concave = min(1.0, (proj - 0.11) * 2.8)

        d = max(1, deg[i])
        e_dihed = 0.75 * edge_max[i] + 0.25 * (edge_sum[i] / d)
        c_dihed = 0.72 * cav_max[i] + 0.28 * (cav_sum[i] / d)

        raw_edge[i] = min(1.0, max(e_dihed, lap_convex * 0.85) * sensitivity)
        raw_cav[i] = min(1.0, max(c_dihed, lap_concave * 0.92) * sensitivity)

    bm.free()

    # 3. Tight, peak-preserving neighbor feathering
    passes = max(0, min(4, int(smooth_passes)))
    for _ in range(passes):
        next_edge = [0.0] * n_verts
        next_cav = [0.0] * n_verts
        for i in range(n_verts):
            nbs = neighbors[i]
            if not nbs:
                next_edge[i] = raw_edge[i]
                next_cav[i] = raw_cav[i]
                continue
            e_avg = sum(raw_edge[j] for j in nbs) / len(nbs)
            c_avg = sum(raw_cav[j] for j in nbs) / len(nbs)
            next_edge[i] = max(raw_edge[i] * 0.92, 0.65 * raw_edge[i] + 0.35 * e_avg) if (raw_edge[i] > 0.02 or e_avg > 0.14) else 0.0
            next_cav[i] = max(raw_cav[i] * 0.90, 0.55 * raw_cav[i] + 0.45 * c_avg) if (raw_cav[i] > 0.02 or c_avg > 0.10) else 0.0
        raw_edge = next_edge
        raw_cav = next_cav

    # 4. Crisp contrast shaping
    def _shape_mask(vals, gamma):
        nonzero = [x for x in vals if x > 0.04]
        if not nonzero:
            return vals
        nonzero.sort()
        p96 = nonzero[min(len(nonzero) - 1, int(len(nonzero) * 0.96))]
        scale = 1.0 / max(0.35, p96)
        out = [0.0] * len(vals)
        for idx, x in enumerate(vals):
            v_norm = max(0.0, min(1.0, x * scale))
            out[idx] = pow(v_norm, gamma)
        return out

    welded_edge = _shape_mask(raw_edge, gamma=1.45)
    welded_cav = _shape_mask(raw_cav, gamma=1.25)

    # 5. Transfer seamless welded curvature back to original (potentially UV-split) vertices via KDTree
    if n_verts == orig_count:
        final_edge = welded_edge
        final_cav = welded_cav
    else:
        kd = kdtree.KDTree(n_verts)
        for idx, co in enumerate(welded_cos):
            kd.insert(co, idx)
        kd.balance()
        final_edge = [0.0] * orig_count
        final_cav = [0.0] * orig_count
        for oi, oco in enumerate(orig_cos):
            _, widx, _ = kd.find(oco)
            final_edge[oi] = welded_edge[widx]
            final_cav[oi] = welded_cav[widx]

    attr_e = _ensure_float_point_attr(mesh, ATTR_EDGE)
    attr_c = _ensure_float_point_attr(mesh, ATTR_CAVITY)
    attr_e.data.foreach_set("value", final_edge)
    attr_c.data.foreach_set("value", final_cav)
    mesh.update()

    e_ratio = sum(1 for x in final_edge if x > 0.20) / orig_count
    c_ratio = sum(1 for x in final_cav if x > 0.20) / orig_count
    return (orig_count, e_ratio, c_ratio)
