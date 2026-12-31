# Patina Lite — Free Procedural Edge Wear & Rust for Blender 4.2 – 5.3+

![Patina Lite Before and After](images/patina_lite_cover_1280x720.png)

**1-Click Substance-style procedural edge wear & corroded rust inside Blender — works identically in BOTH EEVEE Next and Cycles!**

> Why does Patina exist? Blender's native `Geometry > Pointiness` node **does not work in EEVEE Next** and creates ugly seams across UV-split `.glb`/`.fbx` meshes. Patina's pure BMesh dual-curvature baker pre-computes UV-seam-free convex ridge (`patina_edge`) and concave crevice (`patina_cavity`) Mesh Attributes in milliseconds, then splices a non-destructive multi-layer PBR weathering group cleanly ahead of your `Principled BSDF` — **preserving every existing Base Color, Metallic, Roughness, and Normal texture**.

---

## Features (Free Lite v1.0.0)
- **EEVEE Next & Cycles 100% Parity**: Fast UV-seam-safe BMesh curvature & cavity attribute baker (works on imported `.glb`, `.fbx`, `.obj` assets with zero UV-seam stripes!).
- **100% Non-Destructive**: Splices cleanly ahead of your `Principled BSDF`; 1-Click **Remove** restores every original texture link cleanly.
- **2 Calibrated AgX Presets Free**:
  1. **Battle-Worn Steel** — jagged fractal paint chips exposing brushed bare steel on convex ridges + dark oil in recesses
  2. **Heavy Corroded Rust** — deep burnt iron-oxide rust blooming from panel crevices with vertical rain streaks & micro-pitted bump
- **Live Viewport Controls**: Intensity (keyframeable!), Detail Scale, Micro Bump, Edge Wear, Cavity Rust, Rain Streaks, Seed & Mask Feather.

![Patina Presets Showcase](images/patina_showcase_grid_1280x720.png)

---

## Free Lite vs Patina Pro

| Feature | Patina Lite (Free) | [Patina Pro (\$14.25 w/ `PATINA25`)](https://polyforgeworks.gumroad.com/l/patina-pro/PATINA25) |
|---|---|---|
| UV-Seam-Safe EEVEE & Cycles Curvature Baker | Included | Included |
| Non-Destructive PBR Texture Preservation | Included | Included |
| Battle-Worn Steel & Heavy Corroded Rust | Included | Included |
| **8 AgX Presets** (+ Arctic Frost, Bronze Verdigris, Workshop Grime, Desert Sand, Scorched Ash, Mossy Relic) | — | Included |
| Full Per-Layer Custom Colors, Metallic & Roughness | — | Included |
| **Live Viewport Mask Inspector** (Final / Edge / Cavity / Top) | — | Included |
| **1-Click Bake PBR Maps (1K / 2K / 4K PNG)** for UE5 / Unity / Godot (metallic-safe + auto glTF UV tile support!) | — | Included |

One-time purchase — includes free compatibility updates for Blender 4.2–5.x+ and all future v1.x additions at no extra cost.

---

## Installation (Blender 4.2 – 5.3+)
1. Download **`polyforge_patina_lite-1.0.0.zip`** from the [Latest Release](https://github.com/PolyForgeWorks/Patina-Lite/releases/latest).
2. In Blender: `Edit > Preferences > Get Extensions` → click the top-right dropdown arrow → **`Install from Disk...`**.
3. Select the ZIP, open **3D Viewport > Sidebar (`N`) > Patina Lite**, select any mesh, and click **Apply Weathering**.

## Links & Support
- Interactive Before/After Showcase: [polyforgeworks.github.io](https://polyforgeworks.github.io)
- Patina Pro (25% OFF with code `PATINA25`): [polyforgeworks.gumroad.com/l/patina-pro/PATINA25](https://polyforgeworks.gumroad.com/l/patina-pro/PATINA25)
- Questions / Bug Reports: `codesummer369@gmail.com`
- License: `GPL-3.0-or-later`
