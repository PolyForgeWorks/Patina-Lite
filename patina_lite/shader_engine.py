# SPDX-License-Identifier: GPL-3.0-or-later

"""
Non-Destructive Multi-Layer PBR Weathering Shader Engine for Patina (Blender 4.2 - 5.3+).

Builds a clean, reusable Shader Node Group (`Patina_Weathering_FX_v1`) that splices right
in front of any material's Principled BSDF—100% preserving all linked Base Color, Metallic,
Roughness, and Normal textures! Removing Patina restores every original link cleanly.

3 Physical Weathering Layers (100% EEVEE Next & Cycles Parity):
  1. Edge Wear / Chipped Paint  (Attribute `patina_edge` + 2-octave domain-warped fractal chips)
  2. Cavity Rust / Grime        (Attribute `patina_cavity` + organic seam bloom + grounded rain streaks)
  3. Top Deposit / Snow / Dust  (World Normal Z + crisp frost/dust breakup + crevice catch)
Plus live Viewport Mask Preview (Final / Edge / Cavity / Top).
"""

import bpy
from .curvature import ATTR_EDGE, ATTR_CAVITY

GROUP_NAME = "Patina_Weathering_FX_v1"
NODE_NAME = "Patina_Weathering_Node"
BASE_MAT_NAME = "Patina_Base_Metal"


def _add_sock(tree, name, in_out, socket_type, default=None, min_val=None, max_val=None):
    sock = tree.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    if default is not None and hasattr(sock, "default_value"):
        sock.default_value = default
    if min_val is not None and hasattr(sock, "min_value"):
        sock.min_value = min_val
    if max_val is not None and hasattr(sock, "max_value"):
        sock.max_value = max_val
    return sock


def _mix_color(nodes, links, fac_sock, col_a, col_b, loc, clamp=True):
    m = nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.clamp_factor = clamp
    m.clamp_result = False
    m.location = loc
    links.new(fac_sock, m.inputs["Factor"])
    links.new(col_a, m.inputs[6])
    links.new(col_b, m.inputs[7])
    return m.outputs[2]


def _mix_float(nodes, links, fac_sock, flt_a, flt_b, loc, clamp=True):
    m = nodes.new("ShaderNodeMix")
    m.data_type = "FLOAT"
    m.clamp_factor = clamp
    m.clamp_result = False
    m.location = loc
    links.new(fac_sock, m.inputs["Factor"])
    links.new(flt_a, m.inputs[2])
    links.new(flt_b, m.inputs[3])
    return m.outputs[0]


def _math(nodes, links, op, a, b, loc, clamp=False):
    m = nodes.new("ShaderNodeMath")
    m.operation = op
    m.use_clamp = clamp
    m.location = loc
    if isinstance(a, (int, float)):
        m.inputs[0].default_value = float(a)
    elif a is not None:
        links.new(a, m.inputs[0])
    if isinstance(b, (int, float)):
        m.inputs[1].default_value = float(b)
    elif b is not None:
        links.new(b, m.inputs[1])
    return m.outputs["Value"]


def ensure_patina_node_group(force_rebuild=False):
    """Create or return the shared Patina multi-layer PBR weathering ShaderNodeTree."""
    ng = bpy.data.node_groups.get(GROUP_NAME)
    if ng is not None and not force_rebuild:
        return ng
    if ng is not None:
        bpy.data.node_groups.remove(ng)

    ng = bpy.data.node_groups.new(GROUP_NAME, "ShaderNodeTree")

    # ---- Interface Sockets ----
    _add_sock(ng, "Base Color", "INPUT", "NodeSocketColor", default=(0.14, 0.17, 0.20, 1.0))
    _add_sock(ng, "Base Metallic", "INPUT", "NodeSocketFloat", default=0.25, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Base Roughness", "INPUT", "NodeSocketFloat", default=0.38, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Base Normal", "INPUT", "NodeSocketVector")

    _add_sock(ng, "Intensity", "INPUT", "NodeSocketFloat", default=1.0, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Scale", "INPUT", "NodeSocketFloat", default=1.0, min_val=0.05, max_val=20.0)
    _add_sock(ng, "Bump Strength", "INPUT", "NodeSocketFloat", default=0.45, min_val=0.0, max_val=2.0)
    _add_sock(ng, "Seed", "INPUT", "NodeSocketFloat", default=0.0, min_val=-1000.0, max_val=1000.0)

    _add_sock(ng, "Edge Amount", "INPUT", "NodeSocketFloat", default=0.90, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Edge Contrast", "INPUT", "NodeSocketFloat", default=0.62, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Edge Chip", "INPUT", "NodeSocketFloat", default=0.65, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Edge Color", "INPUT", "NodeSocketColor", default=(0.68, 0.71, 0.75, 1.0))
    _add_sock(ng, "Edge Metallic", "INPUT", "NodeSocketFloat", default=0.96, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Edge Roughness", "INPUT", "NodeSocketFloat", default=0.22, min_val=0.0, max_val=1.0)

    _add_sock(ng, "Cavity Amount", "INPUT", "NodeSocketFloat", default=0.78, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Cavity Streak", "INPUT", "NodeSocketFloat", default=0.48, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Cavity Color", "INPUT", "NodeSocketColor", default=(0.14, 0.035, 0.01, 1.0))
    _add_sock(ng, "Cavity Metallic", "INPUT", "NodeSocketFloat", default=0.05, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Cavity Roughness", "INPUT", "NodeSocketFloat", default=0.85, min_val=0.0, max_val=1.0)

    _add_sock(ng, "Top Amount", "INPUT", "NodeSocketFloat", default=0.18, min_val=0.0, max_val=1.0)
    _add_sock(ng, "Top Slope", "INPUT", "NodeSocketFloat", default=0.70, min_val=0.0, max_val=0.98)
    _add_sock(ng, "Top Color", "INPUT", "NodeSocketColor", default=(0.84, 0.90, 0.97, 1.0))
    _add_sock(ng, "Top Roughness", "INPUT", "NodeSocketFloat", default=0.72, min_val=0.0, max_val=1.0)

    _add_sock(ng, "Preview Mode", "INPUT", "NodeSocketFloat", default=0.0, min_val=0.0, max_val=3.0)

    _add_sock(ng, "Color", "OUTPUT", "NodeSocketColor")
    _add_sock(ng, "Metallic", "OUTPUT", "NodeSocketFloat")
    _add_sock(ng, "Roughness", "OUTPUT", "NodeSocketFloat")
    _add_sock(ng, "Normal", "OUTPUT", "NodeSocketVector")

    nodes = ng.nodes
    links = ng.links

    gi = nodes.new("NodeGroupInput")
    gi.location = (-1700, 0)
    go = nodes.new("NodeGroupOutput")
    go.location = (1750, 0)

    # ---- Shared 3D Object Coordinates + Seed Offset ----
    texcoord = nodes.new("ShaderNodeTexCoord")
    texcoord.location = (-1650, -520)

    seed_vec = nodes.new("ShaderNodeCombineXYZ")
    seed_vec.location = (-1450, -680)
    links.new(gi.outputs["Seed"], seed_vec.inputs["X"])
    seed_y = _math(nodes, links, "MULTIPLY", gi.outputs["Seed"], 1.73, (-1520, -760))
    seed_z = _math(nodes, links, "MULTIPLY", gi.outputs["Seed"], 2.41, (-1520, -840))
    links.new(seed_y, seed_vec.inputs["Y"])
    links.new(seed_z, seed_vec.inputs["Z"])

    coord_seeded = nodes.new("ShaderNodeVectorMath")
    coord_seeded.operation = "ADD"
    coord_seeded.location = (-1250, -560)
    links.new(texcoord.outputs["Object"], coord_seeded.inputs[0])
    links.new(seed_vec.outputs["Vector"], coord_seeded.inputs[1])

    coord_scaled = nodes.new("ShaderNodeVectorMath")
    coord_scaled.operation = "SCALE"
    coord_scaled.location = (-1060, -560)
    links.new(coord_seeded.outputs["Vector"], coord_scaled.inputs[0])
    links.new(gi.outputs["Scale"], coord_scaled.inputs["Scale"])

    # ---- Pre-baked Mesh Attributes (EEVEE Next + Cycles identical!) ----
    attr_edge = nodes.new("ShaderNodeAttribute")
    attr_edge.attribute_name = ATTR_EDGE
    attr_edge.location = (-1450, 480)

    attr_cav = nodes.new("ShaderNodeAttribute")
    attr_cav.attribute_name = ATTR_CAVITY
    attr_cav.location = (-1450, -60)

    # =========================================================================
    # LAYER 1: EDGE WEAR / CHIPPED PAINT MASK (2-Octave Fractal Paint Chips!)
    # =========================================================================
    # Macro jagged paint flakes (domain-warped high-detail fractal noise — zero polka dots!)
    edge_macro = nodes.new("ShaderNodeTexNoise")
    edge_macro.location = (-1060, 560)
    edge_macro.inputs["Scale"].default_value = 9.0
    edge_macro.inputs["Detail"].default_value = 12.0
    edge_macro.inputs["Roughness"].default_value = 0.74
    edge_macro.inputs["Distortion"].default_value = 0.35
    links.new(coord_scaled.outputs["Vector"], edge_macro.inputs["Vector"])

    # Fine micro-scratches & jagged paint fracture border
    edge_micro = nodes.new("ShaderNodeTexNoise")
    edge_micro.location = (-1060, 300)
    edge_micro.inputs["Scale"].default_value = 36.0
    edge_micro.inputs["Detail"].default_value = 10.0
    edge_micro.inputs["Roughness"].default_value = 0.82
    edge_micro.inputs["Distortion"].default_value = 0.15
    links.new(coord_scaled.outputs["Vector"], edge_micro.inputs["Vector"])

    chip_mix = _mix_float(
        nodes, links,
        _math(nodes, links, "MULTIPLY", 0.32, 1.0, (-860, 340)),
        edge_macro.outputs["Fac"], edge_micro.outputs["Fac"],
        (-740, 440),
    )

    # Modulate curvature with centered fractal breakup so wear breaks into crisp paint chips
    # ONLY where curvature actually exists (multiply breakup strength by mask presence!)
    chip_centered = _math(nodes, links, "SUBTRACT", chip_mix, 0.48, (-560, 440))
    chip_scaled = _math(nodes, links, "MULTIPLY", chip_centered, gi.outputs["Edge Chip"], (-380, 440))
    edge_broken = _math(nodes, links, "SUBTRACT", attr_edge.outputs["Fac"], chip_scaled, (-200, 480), clamp=True)
    # Gate strictly by curvature > 0.04 so smooth panels NEVER get random stray edge noise!
    edge_gate = nodes.new("ShaderNodeMapRange")
    edge_gate.clamp = True
    edge_gate.location = (-200, 340)
    edge_gate.inputs["From Min"].default_value = 0.04
    edge_gate.inputs["From Max"].default_value = 0.18
    links.new(attr_edge.outputs["Fac"], edge_gate.inputs["Value"])

    # Crisp paint-chip threshold controlled by Edge Contrast
    e_low_node = nodes.new("ShaderNodeMath")
    e_low_node.operation = "MULTIPLY_ADD"
    e_low_node.location = (-380, 620)
    links.new(gi.outputs["Edge Contrast"], e_low_node.inputs[0])
    e_low_node.inputs[1].default_value = 0.42
    e_low_node.inputs[2].default_value = 0.16

    e_span = nodes.new("ShaderNodeMath")
    e_span.operation = "MULTIPLY_ADD"
    e_span.location = (-380, 740)
    links.new(gi.outputs["Edge Contrast"], e_span.inputs[0])
    e_span.inputs[1].default_value = -0.22
    e_span.inputs[2].default_value = 0.28

    e_high = _math(nodes, links, "ADD", e_low_node.outputs["Value"], e_span.outputs["Value"], (-200, 680))

    edge_map = nodes.new("ShaderNodeMapRange")
    edge_map.interpolation_type = "SMOOTHSTEP"
    edge_map.clamp = True
    edge_map.location = (-20, 520)
    links.new(edge_broken, edge_map.inputs["Value"])
    links.new(e_low_node.outputs["Value"], edge_map.inputs["From Min"])
    links.new(e_high, edge_map.inputs["From Max"])

    edge_gated = _math(nodes, links, "MULTIPLY", edge_map.outputs["Result"], edge_gate.outputs["Result"], (120, 520), clamp=True)
    edge_mask_raw = _math(nodes, links, "MULTIPLY", edge_gated, gi.outputs["Edge Amount"], (240, 520), clamp=True)
    edge_mask = _math(nodes, links, "MULTIPLY", edge_mask_raw, gi.outputs["Intensity"], (380, 520), clamp=True)

    # =========================================================================
    # LAYER 2: CAVITY RUST / GRIME + GROUNDED VERTICAL RAIN STREAKS
    # =========================================================================
    cav_blotch = nodes.new("ShaderNodeTexNoise")
    cav_blotch.location = (-1060, -100)
    cav_blotch.inputs["Scale"].default_value = 7.5
    cav_blotch.inputs["Detail"].default_value = 11.0
    cav_blotch.inputs["Roughness"].default_value = 0.74
    cav_blotch.inputs["Distortion"].default_value = 0.25
    links.new(coord_scaled.outputs["Vector"], cav_blotch.inputs["Vector"])

    # Streak coordinate: stretch along Z so drips run vertically down side walls
    streak_coord = nodes.new("ShaderNodeVectorMath")
    streak_coord.operation = "MULTIPLY"
    streak_coord.location = (-1060, -340)
    streak_coord.inputs[1].default_value = (2.2, 2.2, 0.16)
    links.new(coord_scaled.outputs["Vector"], streak_coord.inputs[0])

    cav_streak_noise = nodes.new("ShaderNodeTexNoise")
    cav_streak_noise.location = (-860, -340)
    cav_streak_noise.inputs["Scale"].default_value = 8.0
    cav_streak_noise.inputs["Detail"].default_value = 8.0
    cav_streak_noise.inputs["Roughness"].default_value = 0.68
    links.new(streak_coord.outputs["Vector"], cav_streak_noise.inputs["Vector"])

    geom = nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1450, -960)
    sep_n = nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-1250, -960)
    links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    abs_nz = _math(nodes, links, "ABSOLUTE", sep_n.outputs["Z"], None, (-1060, -880))
    wall_fac = _math(nodes, links, "SUBTRACT", 1.0, abs_nz, (-860, -880), clamp=True)

    # Crisp narrow drip streaks, anchored near cavities so they don't wash over smooth visors
    streak_map = nodes.new("ShaderNodeMapRange")
    streak_map.clamp = True
    streak_map.location = (-660, -340)
    streak_map.inputs["From Min"].default_value = 0.56
    streak_map.inputs["From Max"].default_value = 0.78
    links.new(cav_streak_noise.outputs["Fac"], streak_map.inputs["Value"])

    streak_wall = _math(nodes, links, "MULTIPLY", streak_map.outputs["Result"], wall_fac, (-460, -340), clamp=True)
    streak_weighted = _math(nodes, links, "MULTIPLY", streak_wall, gi.outputs["Cavity Streak"], (-280, -340), clamp=True)
    cav_anchor = _math(nodes, links, "ADD", 0.22, _math(nodes, links, "MULTIPLY", attr_cav.outputs["Fac"], 1.15, (-280, -480), clamp=True), (-140, -480), clamp=True)
    streak_scaled = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", streak_weighted, cav_anchor, (-120, -340), clamp=True), 0.52, (20, -340), clamp=True)

    # Cavity + organic blotch modulation (hugs seams tightly, with subtle natural rust blooming)
    blotch_map = nodes.new("ShaderNodeMapRange")
    blotch_map.clamp = True
    blotch_map.location = (-860, -100)
    blotch_map.inputs["From Min"].default_value = 0.26
    blotch_map.inputs["From Max"].default_value = 0.74
    links.new(cav_blotch.outputs["Fac"], blotch_map.inputs["Value"])

    cav_core = nodes.new("ShaderNodeMapRange")
    cav_core.clamp = True
    cav_core.location = (-660, -20)
    cav_core.inputs["From Min"].default_value = 0.08
    cav_core.inputs["From Max"].default_value = 0.65
    links.new(attr_cav.outputs["Fac"], cav_core.inputs["Value"])

    # Strong grime/rust inside actual crevices, modulated gently by organic blotch
    blotch_lift = _math(nodes, links, "ADD", 0.35, _math(nodes, links, "MULTIPLY", blotch_map.outputs["Result"], 0.65, (-660, -180)), (-460, -180), clamp=True)
    cav_organic = _math(nodes, links, "MULTIPLY", cav_core.outputs["Result"], blotch_lift, (-340, -60), clamp=True)

    # Very subtle sparse oxidation specks outside seams (only when Cavity Amount is high)
    bloom_base = _math(nodes, links, "POWER", blotch_map.outputs["Result"], 4.2, (-660, 100), clamp=True)
    bloom_small = _math(nodes, links, "MULTIPLY", bloom_base, 0.20, (-460, 100), clamp=True)

    cav_union1 = _math(nodes, links, "MAXIMUM", cav_organic, bloom_small, (-180, -60), clamp=True)
    cav_union2 = _math(nodes, links, "MAXIMUM", cav_union1, streak_scaled, (0, -140), clamp=True)

    cav_mask_raw = _math(nodes, links, "MULTIPLY", cav_union2, gi.outputs["Cavity Amount"], (180, -140), clamp=True)
    cav_mask = _math(nodes, links, "MULTIPLY", cav_mask_raw, gi.outputs["Intensity"], (360, -140), clamp=True)

    # Multi-tone organic cavity color variation (darker oxidized core, warmer mid-oxide fringe)
    cav_dark = nodes.new("ShaderNodeHueSaturation")
    cav_dark.location = (120, -360)
    cav_dark.inputs["Saturation"].default_value = 1.15
    cav_dark.inputs["Value"].default_value = 0.45
    links.new(gi.outputs["Cavity Color"], cav_dark.inputs["Color"])

    cav_var_col = _mix_color(
        nodes, links, cav_blotch.outputs["Fac"],
        cav_dark.outputs["Color"], gi.outputs["Cavity Color"],
        (340, -360),
    )

    # =========================================================================
    # LAYER 3: TOP DEPOSIT (SNOW / FROST / DUST / SAND / MOSS)
    # =========================================================================
    top_noise = nodes.new("ShaderNodeTexNoise")
    top_noise.location = (-1060, -1100)
    top_noise.inputs["Scale"].default_value = 8.5
    top_noise.inputs["Detail"].default_value = 10.0
    top_noise.inputs["Roughness"].default_value = 0.72
    top_noise.inputs["Distortion"].default_value = 0.20
    links.new(coord_scaled.outputs["Vector"], top_noise.inputs["Vector"])

    # World Normal Z + subtle cavity catch on upward-facing crevices + crisp organic breakup
    up_only = _math(nodes, links, "MAXIMUM", sep_n.outputs["Z"], 0.0, (-1040, -1000))
    top_cav_boost = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", attr_cav.outputs["Fac"], up_only, (-880, -1020)), 0.26, (-740, -1020))
    top_n_plus = _math(nodes, links, "ADD", sep_n.outputs["Z"], top_cav_boost, (-580, -1000))
    top_n_mod = _math(nodes, links, "SUBTRACT", top_noise.outputs["Fac"], 0.50, (-860, -1180))
    top_n_scaled = _math(nodes, links, "MULTIPLY", top_n_mod, 0.36, (-680, -1180))
    top_signal = _math(nodes, links, "ADD", top_n_plus, top_n_scaled, (-420, -1040))

    top_hi = _math(nodes, links, "ADD", gi.outputs["Top Slope"], 0.16, (-420, -1200), clamp=True)
    top_map = nodes.new("ShaderNodeMapRange")
    top_map.interpolation_type = "SMOOTHSTEP"
    top_map.clamp = True
    top_map.location = (-220, -1060)
    links.new(top_signal, top_map.inputs["Value"])
    links.new(gi.outputs["Top Slope"], top_map.inputs["From Min"])
    links.new(top_hi, top_map.inputs["From Max"])

    top_mask_raw = _math(nodes, links, "MULTIPLY", top_map.outputs["Result"], gi.outputs["Top Amount"], (140, -1060), clamp=True)
    top_mask = _math(nodes, links, "MULTIPLY", top_mask_raw, gi.outputs["Intensity"], (340, -1060), clamp=True)

    # =========================================================================
    # COMPOSITE PBR LAYERS: Base -> Edge Wear -> Cavity Rust/Grime -> Top Deposit
    # =========================================================================
    col_1 = _mix_color(nodes, links, edge_mask, gi.outputs["Base Color"], gi.outputs["Edge Color"], (660, 420))
    col_2 = _mix_color(nodes, links, cav_mask, col_1, cav_var_col, (880, 320))
    col_final = _mix_color(nodes, links, top_mask, col_2, gi.outputs["Top Color"], (1100, 220))

    met_1 = _mix_float(nodes, links, edge_mask, gi.outputs["Base Metallic"], gi.outputs["Edge Metallic"], (660, 120))
    met_2 = _mix_float(nodes, links, cav_mask, met_1, gi.outputs["Cavity Metallic"], (880, 40))
    zero_val = _math(nodes, links, "MULTIPLY", 0.0, 0.0, (880, -80))
    met_final = _mix_float(nodes, links, top_mask, met_2, zero_val, (1100, -40))

    r_jitter = _math(nodes, links, "MULTIPLY", _math(nodes, links, "SUBTRACT", cav_blotch.outputs["Fac"], 0.5, (420, -640)), 0.14, (560, -640))
    cav_r_var = _math(nodes, links, "ADD", gi.outputs["Cavity Roughness"], r_jitter, (700, -640), clamp=True)

    rgh_1 = _mix_float(nodes, links, edge_mask, gi.outputs["Base Roughness"], gi.outputs["Edge Roughness"], (660, -240))
    rgh_2 = _mix_float(nodes, links, cav_mask, rgh_1, cav_r_var, (880, -320))
    rgh_final = _mix_float(nodes, links, top_mask, rgh_2, gi.outputs["Top Roughness"], (1100, -400))

    # Physical Micro-Bump (crisp paint-chip lip + fine rust pitting + granular snow/dust)
    fine_grain = nodes.new("ShaderNodeTexNoise")
    fine_grain.location = (340, -820)
    fine_grain.inputs["Scale"].default_value = 46.0
    fine_grain.inputs["Detail"].default_value = 10.0
    fine_grain.inputs["Roughness"].default_value = 0.78
    links.new(coord_scaled.outputs["Vector"], fine_grain.inputs["Vector"])

    h_edge = _math(nodes, links, "MULTIPLY", edge_mask, -0.32, (640, -760))
    h_cav = _math(nodes, links, "MULTIPLY", cav_mask, _math(nodes, links, "MULTIPLY", fine_grain.outputs["Fac"], 0.85, (520, -880)), (700, -880))
    h_top = _math(nodes, links, "MULTIPLY", top_mask, _math(nodes, links, "ADD", 0.30, _math(nodes, links, "MULTIPLY", fine_grain.outputs["Fac"], 0.45, (520, -1000)), (680, -1000)), (840, -1000))

    h_sum1 = _math(nodes, links, "ADD", h_edge, h_cav, (920, -820))
    h_total = _math(nodes, links, "ADD", h_sum1, h_top, (1080, -860))

    bump_node = nodes.new("ShaderNodeBump")
    bump_node.location = (1300, -780)
    bump_node.inputs["Distance"].default_value = 0.0055
    links.new(gi.outputs["Bump Strength"], bump_node.inputs["Strength"])
    links.new(h_total, bump_node.inputs["Height"])
    links.new(gi.outputs["Base Normal"], bump_node.inputs["Normal"])

    # =========================================================================
    # VIEWPORT MASK INSPECTOR (0=Final, 1=Edge, 2=Cavity, 3=Top)
    # =========================================================================
    def _mask_rgb(mask_sock, tint, loc):
        comb = nodes.new("ShaderNodeCombineColor")
        comb.location = loc
        links.new(_math(nodes, links, "MULTIPLY", mask_sock, tint[0], (loc[0] - 180, loc[1] + 60)), comb.inputs["Red"])
        links.new(_math(nodes, links, "MULTIPLY", mask_sock, tint[1], (loc[0] - 180, loc[1])), comb.inputs["Green"])
        links.new(_math(nodes, links, "MULTIPLY", mask_sock, tint[2], (loc[0] - 180, loc[1] - 60)), comb.inputs["Blue"])
        return comb.outputs["Color"]

    edge_vis = _mask_rgb(edge_mask, (0.25, 0.88, 1.0), (1180, 760))
    cav_vis = _mask_rgb(cav_mask, (1.0, 0.42, 0.12), (1180, 560))
    top_vis = _mask_rgb(top_mask, (0.65, 1.0, 0.35), (1180, 380))

    is_e = nodes.new("ShaderNodeMath")
    is_e.operation = "COMPARE"
    is_e.inputs[1].default_value = 1.0
    is_e.inputs[2].default_value = 0.25
    is_e.location = (1280, 680)
    links.new(gi.outputs["Preview Mode"], is_e.inputs[0])

    is_c = nodes.new("ShaderNodeMath")
    is_c.operation = "COMPARE"
    is_c.inputs[1].default_value = 2.0
    is_c.inputs[2].default_value = 0.25
    is_c.location = (1280, 520)
    links.new(gi.outputs["Preview Mode"], is_c.inputs[0])

    is_t = nodes.new("ShaderNodeMath")
    is_t.operation = "COMPARE"
    is_t.inputs[1].default_value = 3.0
    is_t.inputs[2].default_value = 0.25
    is_t.location = (1280, 360)
    links.new(gi.outputs["Preview Mode"], is_t.inputs[0])

    out_col_1 = _mix_color(nodes, links, is_e.outputs["Value"], col_final, edge_vis, (1440, 480))
    out_col_2 = _mix_color(nodes, links, is_c.outputs["Value"], out_col_1, cav_vis, (1520, 320))
    out_col = _mix_color(nodes, links, is_t.outputs["Value"], out_col_2, top_vis, (1600, 180))

    links.new(out_col, go.inputs["Color"])
    links.new(met_final, go.inputs["Metallic"])
    links.new(rgh_final, go.inputs["Roughness"])
    links.new(bump_node.outputs["Normal"], go.inputs["Normal"])

    return ng


def _find_principled(nt):
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _ensure_object_has_material(obj):
    if obj.data.materials and any(m is not None for m in obj.data.materials):
        return [m for m in obj.data.materials if m is not None]

    mat = bpy.data.materials.get(BASE_MAT_NAME)
    if mat is None:
        mat = bpy.data.materials.new(BASE_MAT_NAME)
        mat.use_nodes = True
        bsdf = _find_principled(mat.node_tree)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.12, 0.16, 0.21, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.35
            bsdf.inputs["Roughness"].default_value = 0.36
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat
    return [mat]


def splice_patina_into_material(mat, params, preview_mode=0.0):
    if not mat:
        return None
    if not mat.use_nodes:
        mat.use_nodes = True

    nt = mat.node_tree
    bsdf = _find_principled(nt)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (200, 0)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            out.location = (520, 0)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    ng = ensure_patina_node_group()
    pnode = nt.nodes.get(NODE_NAME)

    if pnode is None:
        pnode = nt.nodes.new("ShaderNodeGroup")
        pnode.name = NODE_NAME
        pnode.label = "Patina Weathering"
        pnode.node_tree = ng
        pnode.width = 240
        pnode.location = (bsdf.location.x - 320, bsdf.location.y)

        channel_map = [
            ("Base Color", "Base Color", "Color"),
            ("Metallic", "Base Metallic", "Metallic"),
            ("Roughness", "Base Roughness", "Roughness"),
            ("Normal", "Base Normal", "Normal"),
        ]
        for bsdf_in_name, grp_in_name, grp_out_name in channel_map:
            b_in = bsdf.inputs.get(bsdf_in_name)
            g_in = pnode.inputs.get(grp_in_name)
            g_out = pnode.outputs.get(grp_out_name)
            if not (b_in and g_in and g_out):
                continue

            if b_in.is_linked:
                src_sock = b_in.links[0].from_socket
                for lnk in list(b_in.links):
                    nt.links.remove(lnk)
                nt.links.new(src_sock, g_in)
            elif hasattr(b_in, "default_value") and hasattr(g_in, "default_value"):
                try:
                    if bsdf_in_name == "Base Color":
                        g_in.default_value = tuple(b_in.default_value)
                    elif bsdf_in_name != "Normal":
                        g_in.default_value = float(b_in.default_value)
                except Exception:
                    pass

            nt.links.new(g_out, b_in)

    apply_params_to_node(pnode, params, preview_mode=preview_mode)
    return pnode


def apply_params_to_node(pnode, params, preview_mode=0.0):
    if not pnode:
        return
    mapping = {
        "Intensity": float(params.get("intensity", 1.0)),
        "Scale": float(params.get("scale", 1.0)),
        "Bump Strength": float(params.get("bump", 0.45)),
        "Seed": float(params.get("seed", 0.0)),
        "Edge Amount": float(params.get("edge_amount", 0.90)),
        "Edge Contrast": float(params.get("edge_contrast", 0.62)),
        "Edge Chip": float(params.get("edge_chip", 0.65)),
        "Edge Color": tuple(params.get("edge_color", (0.68, 0.71, 0.75, 1.0))),
        "Edge Metallic": float(params.get("edge_metallic", 0.96)),
        "Edge Roughness": float(params.get("edge_roughness", 0.22)),
        "Cavity Amount": float(params.get("cavity_amount", 0.78)),
        "Cavity Streak": float(params.get("cavity_streak", 0.48)),
        "Cavity Color": tuple(params.get("cavity_color", (0.14, 0.035, 0.01, 1.0))),
        "Cavity Metallic": float(params.get("cavity_metallic", 0.05)),
        "Cavity Roughness": float(params.get("cavity_roughness", 0.85)),
        "Top Amount": float(params.get("top_amount", 0.18)),
        "Top Slope": float(params.get("top_slope", 0.70)),
        "Top Color": tuple(params.get("top_color", (0.84, 0.90, 0.97, 1.0))),
        "Top Roughness": float(params.get("top_roughness", 0.72)),
        "Preview Mode": float(preview_mode),
    }
    for sock_name, val in mapping.items():
        sock = pnode.inputs.get(sock_name)
        if sock is not None:
            sock.default_value = val


def apply_patina_to_object(obj, params, preview_mode=0.0):
    mats = _ensure_object_has_material(obj)
    count = 0
    for mat in mats:
        if splice_patina_into_material(mat, params, preview_mode=preview_mode) is not None:
            count += 1
    return count


def update_patina_on_object(obj, params, preview_mode=0.0):
    if not obj or obj.type != "MESH" or not obj.data:
        return 0
    updated = 0
    for mat in obj.data.materials:
        if mat and mat.use_nodes and mat.node_tree:
            pnode = mat.node_tree.nodes.get(NODE_NAME)
            if pnode:
                apply_params_to_node(pnode, params, preview_mode=preview_mode)
                updated += 1
    return updated


def has_patina_on_object(obj):
    if not obj or obj.type != "MESH" or not obj.data:
        return False
    for mat in obj.data.materials:
        if mat and mat.use_nodes and mat.node_tree and mat.node_tree.nodes.get(NODE_NAME):
            return True
    return False


def remove_patina_from_object(obj):
    if not obj or obj.type != "MESH" or not obj.data:
        return 0
    removed = 0
    channel_map = [
        ("Base Color", "Base Color", "Color"),
        ("Metallic", "Base Metallic", "Metallic"),
        ("Roughness", "Base Roughness", "Roughness"),
        ("Normal", "Base Normal", "Normal"),
    ]
    for mat in obj.data.materials:
        if not (mat and mat.use_nodes and mat.node_tree):
            continue
        nt = mat.node_tree
        pnode = nt.nodes.get(NODE_NAME)
        if pnode is None:
            continue
        bsdf = _find_principled(nt)
        if bsdf is not None:
            for bsdf_in_name, grp_in_name, _ in channel_map:
                b_in = bsdf.inputs.get(bsdf_in_name)
                g_in = pnode.inputs.get(grp_in_name)
                if not (b_in and g_in):
                    continue
                for lnk in list(b_in.links):
                    nt.links.remove(lnk)
                if g_in.is_linked:
                    src = g_in.links[0].from_socket
                    nt.links.new(src, b_in)
                elif hasattr(b_in, "default_value") and hasattr(g_in, "default_value"):
                    try:
                        if bsdf_in_name == "Base Color":
                            b_in.default_value = tuple(g_in.default_value)
                        elif bsdf_in_name != "Normal":
                            b_in.default_value = float(g_in.default_value)
                    except Exception:
                        pass
        nt.nodes.remove(pnode)
        removed += 1
    return removed
