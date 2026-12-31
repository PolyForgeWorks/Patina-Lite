# SPDX-License-Identifier: GPL-3.0-or-later

"""
Calibrated Free Lite weathering presets for Patina Lite (Blender 4.2 - 5.3+).
"""

PRESETS = {
    "BATTLE_WORN": {
        "label": "Battle-Worn Steel",
        "description": "Chipped paint exposing bright brushed bare steel on sharp edges with dark oil in recesses",
        "intensity": 1.0,
        "scale": 1.0,
        "bump": 0.42,
        "edge_amount": 0.94,
        "edge_contrast": 0.56,
        "edge_chip": 0.65,
        "edge_color": (0.72, 0.75, 0.80, 1.0),
        "edge_metallic": 0.96,
        "edge_roughness": 0.22,
        "cavity_amount": 0.80,
        "cavity_streak": 0.52,
        "cavity_color": (0.032, 0.030, 0.028, 1.0),
        "cavity_metallic": 0.05,
        "cavity_roughness": 0.82,
        "top_amount": 0.12,
        "top_slope": 0.76,
        "top_color": (0.28, 0.26, 0.24, 1.0),
        "top_roughness": 0.88,
    },
    "HEAVY_RUST": {
        "label": "Heavy Corroded Rust",
        "description": "Deep burnt iron-oxide rust blooming from crevices with vertical rain drips and pitted bump",
        "intensity": 1.0,
        "scale": 1.15,
        "bump": 0.72,
        "edge_amount": 0.82,
        "edge_contrast": 0.46,
        "edge_chip": 0.72,
        "edge_color": (0.34, 0.10, 0.028, 1.0),
        "edge_metallic": 0.25,
        "edge_roughness": 0.82,
        "cavity_amount": 0.96,
        "cavity_streak": 0.88,
        "cavity_color": (0.17, 0.038, 0.008, 1.0),
        "cavity_metallic": 0.04,
        "cavity_roughness": 0.92,
        "top_amount": 0.26,
        "top_slope": 0.66,
        "top_color": (0.22, 0.068, 0.018, 1.0),
        "top_roughness": 0.94,
    },
}

PRESET_ORDER = ["BATTLE_WORN", "HEAVY_RUST"]


def preset_enum_items():
    return [
        (k, PRESETS[k]["label"], PRESETS[k]["description"])
        for k in PRESET_ORDER
    ]
