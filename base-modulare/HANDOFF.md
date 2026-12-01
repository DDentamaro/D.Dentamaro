# Base Modulare: handoff

A Unity-style editor mock-up (Hierarchy, Scene/Game, Inspector, Project, Console) around a modular chibi survivor, in one file: `index.html`, no build step.
It reuses the Porto Cinerea rendering approach: Three.js r160 from jsDelivr via an import map, every mesh and texture generated in code, an HDR RGBA16F target with MSAA 4×, the same 13-tap bloom chain and a final grade pass.

Run it with any static server (`npx serve .`) in a WebGL2 browser.

## What is new compared with Porto Cinerea

- `ToonLit` (`TOON_V` / `TOON_F`): two-band cel light with a soft terminator, shadow tint, a small specular band, rim light; flat-shaded parts take their normal from `dFdx/dFdy` and get a per-facet brightness jitter.
- `InvertedHull` (`OUT_V` / `OUT_F`): each part gets a child mesh with welded normals (`hullOf`, cached per geometry), pushed out in clip space by `GU.outW` pixels and drawn back faces only. One outline material per slot, so selection turns a slot orange.
- Final grade adds a Neutral tonemapper (default; highlight shoulder only, no toe, so flat toon colours survive) next to ACES.
- Thumbnails (`snapshot`) render with the same renderer, materials and final pass into a 176² target and read the pixels back.

## Modules

`SLOTS` lists the six slots (Testa, Capelli, Torso, Mani, Gambe, Calzature), their variants and colour roles; `BUILD[slot](variant)` returns `[pivotName, mesh]` pairs attached to the rig from `makeRig()` (pivots: body, pelvis, chest, hipL/R, footL/R, shL/R, handL/R, neck, head).
Hair is one displaced icosphere per style (`hairGeo`), so it keeps a single outline. Colours live in `cfg` (saved in localStorage) and are pushed to materials by role without rebuilding.

## Views and controls

Foglio (three clones side by side, orthographic), Fronte, Profilo, Retro, 3/4; Persp/Iso toggle; drag to orbit, Shift or middle drag to pan, wheel to zoom, F to frame, click to select.
Play (Ctrl+P): WASD or arrows, Shift to run, Space to jump; touch drag acts as a stick. Procedural idle/walk/run in `pose()`.

`window.__debug` exposes `scene`, `hero`, `setView`, `select`, `togglePlay`, `keys`, `changeVariant`, `loadConfig`, `GU`, `FX`.
