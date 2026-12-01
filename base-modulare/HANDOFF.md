# Base Modulare: handoff

A full-screen grey-box test arena (Unity prototyping style) with a modular chibi survivor, in one file: `index.html`, no build step.
It reuses the Porto Cinerea rendering approach: Three.js r160 from jsDelivr via an import map, every mesh generated in code, an HDR RGBA16F target with MSAA 4×, the same 13-tap bloom chain and a final grade (Neutral tonemapper, no toe, so flat toon colours survive).

Run it with any static server (`npx serve .`) in a WebGL2 browser.

## Controls

WASD / arrows move relative to the camera, Shift runs, Space jumps (buffered, coyote time), drag orbits the camera, wheel or pinch zooms, M opens the character panel, F shows FPS.
Touch: left side is a move stick, right side drags the camera, buttons for jump and run toggle.

## Rendering

- `ToonLit` (`TOON_V` / `TOON_F`): two-band cel light, shadow tint, rim; flat-shaded parts take their normal from `dFdx/dFdy`; arena surfaces draw a procedural prototype grid (`uGrid`).
- Contact occlusion between body parts: four analytic sphere occluders (head, both hands, chest) in `GU.occ`, updated every frame by `updateOccluders()`; the head also casts a hard toon shadow on the body (`GU.headSh`, only on materials with `uBody`).
- `InvertedHull` outline: welded-normal copy of each part, pushed out in clip space by `GU.outW` px and pushed back along the view ray by `GU.bias` (3.5 cm) before the depth test, so the inner part of two interpenetrating meshes no longer shows a line through the outer one.

## Rig and modules

`makeRig()` builds named pivots: body, pelvis, chest, hipL/R → kneeL/R → footL/R, shL/R → handL/R, neck → head.
`SLOTS` lists the six slots; `BUILD[slot](variant)` returns `[pivotName, mesh]` pairs. Trousers are split at the knee with a fabric cylinder filling the joint.

## Locomotion (`updateLoco`) and animation (`animate`)

- Speed and heading are separate: acceleration/deceleration limits, a turn-rate limit that drops as speed rises, a quick pivot (with braking) on reversals over ~140°, speed reduced while the heading is still far from the input.
- Gait phase advances with distance travelled (cycle 0.9 m walking → 1.55 m running), so feet do not slide; idle → walk → run weights blend continuously.
- Knees bend in the swing phase, the stance leg sets pelvis height, the run adds a flight bob; lean from speed and acceleration, roll into turns, pelvis/chest counter-rotation, stabilised head that looks into turns.
- Air pose (tuck rising, reach falling) and a landing spring scaled by fall speed; every joint is eased toward its target.
- Collision: AABBs in `COLL` with step-up (0.42 m) and step-down snapping on stairs, smoothed visually (`visY`); in the air only a 6 cm step applies.

`window.__debug` exposes `LOCO`, `ANIM`, `CAM`, `keys`, `rig`, `frame(dt)`, `render()`, `playing`, which is how it was tested headless.
