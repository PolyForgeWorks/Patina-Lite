# SPDX-License-Identifier: GPL-3.0-or-later

bl_info = {
    "name": "Patina Lite",
    "author": "PolyForgeWorks",
    "version": (2, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar (N) > Patina Lite",
    "description": "Free Bevel-Aware Edge Wear, Primer Chips, Inter-Part AO Grime & Rust (EEVEE Next & Cycles)",
    "category": "Material",
}

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import curvature, presets, shader_engine

PRO_URL = "https://polyforgeworks.gumroad.com/l/patina-pro/PATINA25"
_SYNCING = False


def _props_to_dict(props):
    pdata = presets.PRESETS[props.preset_key]
    out = dict(pdata)
    out["intensity"] = props.intensity
    out["scale"] = props.scale
    out["bump"] = props.bump
    out["seed"] = props.seed
    out["edge_amount"] = props.edge_amount
    out["cavity_amount"] = props.cavity_amount
    out["cavity_streak"] = props.cavity_streak
    return out


def _apply_preset_to_props(props, key):
    global _SYNCING
    pdata = presets.PRESETS[key]
    _SYNCING = True
    try:
        props.intensity = pdata["intensity"]
        props.scale = pdata["scale"]
        props.bump = pdata["bump"]
        props.edge_amount = pdata["edge_amount"]
        props.cavity_amount = pdata["cavity_amount"]
        props.cavity_streak = pdata["cavity_streak"]
    finally:
        _SYNCING = False


def _push_live(context, props):
    params = _props_to_dict(props)
    targets = [o for o in context.selected_objects if o.type == "MESH"]
    if context.active_object and context.active_object.type == "MESH" and context.active_object not in targets:
        targets.append(context.active_object)
    for obj in targets:
        shader_engine.update_patina_on_object(obj, params, preview_mode=0.0)


def _on_preset_change(self, context):
    if _SYNCING:
        return
    _apply_preset_to_props(self, self.preset_key)
    _push_live(context, self)


def _on_live_change(self, context):
    if _SYNCING:
        return
    _push_live(context, self)


class PatinaLiteSettings(PropertyGroup):
    preset_key: EnumProperty(
        name="Preset",
        description="Choose a free weathering preset",
        items=presets.preset_enum_items(),
        default="BATTLE_WORN",
        update=_on_preset_change,
    )
    smooth_passes: IntProperty(
        name="Mask Feather",
        description="Curvature smoothing rings",
        default=1,
        min=0,
        max=3,
    )
    intensity: FloatProperty(name="Intensity", default=1.0, min=0.0, max=1.0, subtype="FACTOR", update=_on_live_change)
    scale: FloatProperty(name="Detail Scale", default=1.0, min=0.05, max=15.0, update=_on_live_change)
    bump: FloatProperty(name="Micro Bump", default=0.48, min=0.0, max=2.0, update=_on_live_change)
    seed: FloatProperty(name="Seed", default=0.0, min=-500.0, max=500.0, update=_on_live_change)
    edge_amount: FloatProperty(name="Edge Wear", default=0.85, min=0.0, max=1.0, subtype="FACTOR", update=_on_live_change)
    cavity_amount: FloatProperty(name="Cavity Rust / Dirt", default=0.72, min=0.0, max=1.0, subtype="FACTOR", update=_on_live_change)
    cavity_streak: FloatProperty(name="Rain Streaks", default=0.45, min=0.0, max=1.0, subtype="FACTOR", update=_on_live_change)


class PATINALITE_OT_apply(Operator):
    bl_idname = "patinalite.apply"
    bl_label = "Apply Patina Lite"
    bl_description = "Auto-bake EEVEE/Cycles curvature masks and splice Patina weathering non-destructively"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.patina_lite
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes and context.active_object and context.active_object.type == "MESH":
            meshes = [context.active_object]
        if not meshes:
            self.report({"WARNING"}, "Select at least one Mesh object first.")
            return {"CANCELLED"}

        params = _props_to_dict(props)
        total_mats = 0
        total_skipped = 0
        for obj in meshes:
            if not curvature.has_patina_attributes(obj):
                curvature.bake_curvature_attributes(obj, smooth_passes=props.smooth_passes, sensitivity=1.0)
            ap, sk = shader_engine.apply_patina_to_object(obj, params, preview_mode=0.0, skip_glass_emissive=True)
            total_mats += ap
            total_skipped += sk

        label = presets.PRESETS[props.preset_key]["label"]
        skip_note = f", {total_skipped} lens/glow protected" if total_skipped else ""
        self.report({"INFO"}, f"Applied '{label}' to {len(meshes)} mesh(es) ({total_mats} mat(s){skip_note}).")
        return {"FINISHED"}


class PATINALITE_OT_rebake(Operator):
    bl_idname = "patinalite.rebake"
    bl_label = "Re-Bake Masks"
    bl_description = "Recompute convex edge & concave cavity attributes after editing geometry"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.patina_lite
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes and context.active_object and context.active_object.type == "MESH":
            meshes = [context.active_object]
        if not meshes:
            self.report({"WARNING"}, "Select at least one Mesh object.")
            return {"CANCELLED"}

        total_verts = 0
        for obj in meshes:
            nv, _, _ = curvature.bake_curvature_attributes(obj, smooth_passes=props.smooth_passes, sensitivity=1.0)
            total_verts += nv

        self.report({"INFO"}, f"Re-baked curvature masks ({total_verts:,} verts).")
        return {"FINISHED"}


class PATINALITE_OT_remove(Operator):
    bl_idname = "patinalite.remove"
    bl_label = "Remove"
    bl_description = "Remove Patina non-destructively and restore all original texture links"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes and context.active_object and context.active_object.type == "MESH":
            meshes = [context.active_object]
        if not meshes:
            self.report({"WARNING"}, "Select at least one Mesh object.")
            return {"CANCELLED"}

        removed = 0
        for obj in meshes:
            removed += shader_engine.remove_patina_from_object(obj)

        self.report({"INFO"}, f"Restored {removed} material slot(s) cleanly.")
        return {"FINISHED"}


class PATINALITE_PT_main(Panel):
    bl_label = "Patina Lite v2.0 (Free)"
    bl_idname = "PATINALITE_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Patina Lite"

    def draw(self, context):
        layout = self.layout
        props = context.scene.patina_lite
        obj = context.active_object
        has_fx = shader_engine.has_patina_on_object(obj) if obj else False

        box = layout.box()
        box.prop(props, "preset_key", text="")
        row = box.row(align=True)
        row.scale_y = 1.35
        row.operator("patinalite.apply", icon="BRUSH_DATA", text="Apply Weathering" if not has_fx else "Update Weathering")
        row2 = box.row(align=True)
        row2.operator("patinalite.rebake", icon="FILE_REFRESH", text="Re-Bake Masks")
        row2.operator("patinalite.remove", icon="X", text="Remove")

        s_box = layout.box()
        col = s_box.column(align=True)
        col.prop(props, "intensity", slider=True)
        col.prop(props, "scale")
        col.prop(props, "bump", slider=True)
        col.separator(factor=0.35)
        col.prop(props, "edge_amount", slider=True)
        col.prop(props, "cavity_amount", slider=True)
        col.prop(props, "cavity_streak", slider=True)
        row_s = col.row(align=True)
        row_s.prop(props, "seed")
        row_s.prop(props, "smooth_passes", text="Feather")

        # Tasteful Pro Upgrade Box
        up = layout.box()
        col_u = up.column(align=True)
        col_u.label(text="Need Orbital Ceramic, Rain, Frost & 4K Bake?", icon="SOLO_ON")
        col_u.label(text="Pro v2.0: 10 Presets + Scratches + 4K Bake")
        op = col_u.operator("wm.url_open", text="Upgrade to Pro (25% OFF: PATINA25)", icon="URL")
        op.url = PRO_URL

        s_row = layout.row()
        s_row.alignment = "CENTER"
        s_row.label(text="Support: codesummer369@gmail.com", icon="QUESTION")


CLASSES = (
    PatinaLiteSettings,
    PATINALITE_OT_apply,
    PATINALITE_OT_rebake,
    PATINALITE_OT_remove,
    PATINALITE_PT_main,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.patina_lite = bpy.props.PointerProperty(type=PatinaLiteSettings)


def unregister():
    if hasattr(bpy.types.Scene, "patina_lite"):
        del bpy.types.Scene.patina_lite
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
