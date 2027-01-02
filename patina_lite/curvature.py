# SPDX-License-Identifier: GPL-3.0-or-later

"""
Patina v2.0 Multi-Scale UV-Seam-Safe BMesh Bevel-Aware Curvature & Cavity Baker.

v2.0 Upgrade:
- Combines 1-Ring Dihedral Curvature with 2-Ring Integrated Bevel-Strip Curvature!
  Multi-segment beveled hard-surface assets (2-4 bevel segments, weighted normals, SubD)
  now produce razor-sharp edge wear & crevice masks in BOTH EEVEE Next and Cycles!
- Automatically welds split UV-seam vertices inside a temporary analysis BMesh and maps
  seamless attributes back via KDTree so mirror/UV seams NEVER create false wear stripes.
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
    attributes on a Mesh object in pure BMesh with multi-segment bevel detection.

    Returns (vert_count, edge_nonzero_ratio, cavity_nonzero_ratio).
    """
    if not obj or obj.type != "MESH" or not obj.data:
        return (0, 0.0, 0.0)

    mesh = obj.data
    orig_count = len(mesh.vertices)
    if orig_count == 0:
        return (0, 0.0, 0.0)

    orig_cos = [v.co.copy() for v in mesh.vertices]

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

    # Bounding-box scale for bevel-strip width normalization
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    bbox_diag = max(1e-3, Vector((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))).length)
    bevel_dist_limit = bbox_diag * 0.085  # Bevel strips are compact relative to part size

    # 1. Signed 1-Ring Dihedral Curvature (lower deadzone catches chamfered bevel loops!)
    edge_max = [0.0] * n_verts
    edge_sum = [0.0] * n_verts
    cav_max = [0.0] * n_verts
    cav_sum = [0.0] * n_verts
    deg = [0] * n_verts

    EDGE_DEADZONE = math.radians(9.0)
    CAV_DEADZONE = math.radians(9.0)
    FULL_RANGE = math.radians(62.0)

    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        f0, f1 = e.link_faces[0], e.link_faces[1]
        n0, n1 = f0.normal, f1.normal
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

    # 2. Precompute vertex positions, normals & 1-ring adjacency
    welded_cos = [None] * n_verts
    welded_nrms = [None] * n_verts
    neighbors = [[] for _ in range(n_verts)]
    lap_e = [0.0] * n_verts
    lap_c = [0.0] * n_verts

    for v in bm.verts:
        i = v.index
        co = v.co.copy()
        vn = v.normal.copy()
        welded_cos[i] = co
        welded_nrms[i] = vn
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

        if avg_len > 0.0 and vn.length_squared > 1e-8:
            proj = (avg_disp / avg_len).dot(vn)
            if proj < -0.10:
                lap_e[i] = min(1.0, (-proj - 0.10) * 3.1)
            elif proj > 0.08:
                lap_c[i] = min(1.0, (proj - 0.08) * 3.2)

    bm.free()

    # 3. v2.0 2-Ring Integrated Bevel-Strip Curvature!
    # Catches 2-4 segment smooth bevels whose individual edges are only 18-30 deg apart
    # by measuring normal turn across compact 2-ring spans (high angle / short distance)!
    bevel_e = [0.0] * n_verts
    bevel_c = [0.0] * n_verts
    BEVEL_MIN_ANG = math.radians(24.0)
    BEVEL_FULL_ANG = math.radians(68.0)

    for i in range(n_verts):
        nbs1 = neighbors[i]
        if not nbs1:
            continue
        co_i = welded_cos[i]
        n_i = welded_nrms[i]
        if n_i.length_squared < 1e-8:
            continue

        # Collect compact 2-ring candidates (fast bounded set)
        ring2 = set()
        for nb1 in nbs1:
            ring2.add(nb1)
            for nb2 in neighbors[nb1]:
                if nb2 != i:
                    ring2.add(nb2)

        best_be = 0.0
        best_bc = 0.0
        for j in ring2:
            diff = welded_cos[j] - co_i
            dist = diff.length
            if dist < 1e-6 or dist > bevel_dist_limit:
                continue
            n_j = welded_nrms[j]
            dot = max(-1.0, min(1.0, n_i.dot(n_j)))
            ang = math.acos(dot)
            if ang < BEVEL_MIN_ANG:
                continue
            # Tightness bonus: smaller distance with large normal turn = crisp bevel strip (not big smooth sphere!)
            compact_w = max(0.0, 1.0 - (dist / bevel_dist_limit))
            val = min(1.0, ((ang - BEVEL_MIN_ANG) / BEVEL_FULL_ANG) * (0.55 + 0.75 * compact_w))
            # Convex vs Concave sign from chord projection onto vertex normal
            chord_sign = (diff / dist).dot(n_i)
            if chord_sign < -0.06:
                if val > best_be:
                    best_be = val
            elif chord_sign > 0.06:
                if val > best_bc:
                    best_bc = val

        bevel_e[i] = best_be
        bevel_c[i] = best_bc

    # Combine 1-ring dihedral + 2-ring bevel curvature + Laplacian curvature
    raw_edge = [0.0] * n_verts
    raw_cav = [0.0] * n_verts
    for i in range(n_verts):
        d = max(1, deg[i])
        e_dihed = 0.75 * edge_max[i] + 0.25 * (edge_sum[i] / d)
        c_dihed = 0.72 * cav_max[i] + 0.28 * (cav_sum[i] / d)
        raw_edge[i] = min(1.0, max(e_dihed, bevel_e[i] * 0.95, lap_e[i] * 0.88) * sensitivity)
        raw_cav[i] = min(1.0, max(c_dihed, bevel_c[i] * 0.92, lap_c[i] * 0.92) * sensitivity)

    # 4. Tight peak-preserving neighbor feathering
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
            next_edge[i] = max(raw_edge[i] * 0.94, 0.65 * raw_edge[i] + 0.35 * e_avg) if (raw_edge[i] > 0.02 or e_avg > 0.12) else 0.0
            next_cav[i] = max(raw_cav[i] * 0.92, 0.55 * raw_cav[i] + 0.45 * c_avg) if (raw_cav[i] > 0.02 or c_avg > 0.09) else 0.0
        raw_edge = next_edge
        raw_cav = next_cav

    # 5. Crisp contrast shaping (gamma 1.15 preserves rich mid-strength bevel chips!)
    def _shape_mask(vals, gamma):
        nonzero = [x for x in vals if x > 0.03]
        if not nonzero:
            return vals
        nonzero.sort()
        p94 = nonzero[min(len(nonzero) - 1, int(len(nonzero) * 0.94))]
        scale = 1.0 / max(0.28, p94)
        out = [0.0] * len(vals)
        for idx, x in enumerate(vals):
            v_norm = max(0.0, min(1.0, x * scale))
            out[idx] = pow(v_norm, gamma)
        return out

    welded_edge = _shape_mask(raw_edge, gamma=1.18)
    welded_cav = _shape_mask(raw_cav, gamma=1.15)

    # 6. Transfer seamless welded curvature back to original vertices via KDTree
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
