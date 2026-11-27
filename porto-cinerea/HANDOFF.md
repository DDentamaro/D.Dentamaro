# Porto Cinerea — handoff for a coding agent

A first/third-person exploration prototype in a single file: `index.html` (about 2,000 lines, no build step).
A rainy fantasy harbour at sunset (or a sunny day), rendered with Three.js and a hand-written HDR pipeline.
The player is a capsule with an action/survival controller and an adjustable chase camera.

## Run it

Serve the folder from any static server, then open it in a desktop browser with WebGL2:

```bash
npx serve .
```

- Three.js r160 loads from jsDelivr through an import map (`three` → `https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js`). There are no other dependencies and no assets: every texture, mesh and sound-free effect is generated in code at load time.
- `#giorno` in the URL switches to the sunny-day setting (the page reloads on hash change). No hash means sunset with rain.
- The page was built to run as a claude.ai artifact, where the CSP blocks every host except a few CDNs and blocks `fetch` of `data:` URIs. Keep that in mind if the game goes back into an artifact: assets must be inlined or published beside the page and fetched by relative URL.

## Controls

| Input | Action |
|---|---|
| W A S D | move (relative to the camera) |
| Shift | sprint (drains stamina) |
| Space | jump (buffered, with coyote time); can land on crates and barrels |
| C / Ctrl | crouch toggle |
| Q | dodge burst |
| Right mouse (hold) | aim: tight over-the-shoulder camera, strafing |
| Mouse wheel | camera distance (third person) |
| T / G | camera height |
| H | swap shoulder |
| P | cycle camera preset (Azione, Esplorazione, Classica) |
| V | first / third person |
| F | FPS counter |
| Esc | pause |

Touch: the left half of the screen is a move stick, the right half looks; there are on-screen buttons for jump, dodge, view and camera preset.

## File map (line numbers in `index.html`)

| Lines | Section | What lives there |
|---|---|---|
| 1–150 | HTML + CSS | overlay menu (quality, view, camera sliders), HUD (compass, stamina, toast, touch buttons) |
| 155 | Quality presets | `PRESETS` (render scale, MSAA, shadow map size, reflection scale, rain count); `DAY` and `SUN` direction |
| 173 | Shared GLSL | value noise, fbm, and `atmo(dir)`: the clear-air colour used by both sky and fog |
| 206 | Fog override | replaces Three's fog chunks with exponential height fog tinted by `atmo` |
| 237 | Utilities | seeded RNG, tileable noise, PBR texture builder (albedo, normal from height, ORM data) |
| 299 | Procedural textures | cobbles, ashlar, planks, crates, barrels, slate, cloth; canvas banners, flags, windows |
| 491 | Renderer + scene | renderer flags, sky shader (`skyMat`, line 511), sun, hemisphere and lightning lights |
| 598 | Geometry batching | `put` / `box` / `cyl` collect static geometry per material and merge it in 40 m chunks; `colliders` |
| 657 | `wetify` | `onBeforeCompile` patch that makes surfaces darker and glossier when wet |
| 677 | `reflective` | ground and water shader: puddles, rain ripples, planar reflection sampling |
| 743 | Materials | `buildMaterials()` → `MATS` |
| 793 | Animated meshes | fires (shader flames + flickering lights), cloth banners, instanced lit windows |
| 869 | World building | lanterns, braziers, buildings with arcades, cranes, ships, fortress, cargo, NPC silhouettes; `buildWorld()` at line 1105; `walkable` rectangles |
| 1257 | Rain + embers | GPU-animated instanced rain streaks and ember points |
| 1321 | First-person staff | view-model scene drawn after a depth clear |
| 1387 | Post-processing | HDR targets, bloom down/up chain, light shafts from sky pixels, final grade (`matFinal`, line 1445): ACES, split toning, vignette, grain, dither; `setupTargets()` at 1481 |
| 1524 | Third-person hero | `buildHero()`: capsule, visor, staff, crystal |
| 1548 | Camera rig | `CAM_PRESETS`, `CAM` (saved in localStorage), `camBlocked()` collision probe, `setView()` |
| 1579 | Character controller | `CTRL` constants (line 1586), input handlers, `blockedAt` / `groundAt`, `updatePlayer()` at line 1687 |
| 1753 | HUD compass | |
| 1774 | Frame | `frame(dt)`: hero orientation, orbit camera, shadow-frustum snapping, flicker, lightning, HUD; `render()` at line 1877 |
| 1913 | Boot | quality and UI wiring, `boot()` at line 1964, `window.__debug` at line 1993 |

## How a frame is rendered (`render()`)

1. Shadow map once per frame (`shadowMap.autoUpdate = false`, `needsUpdate = true`).
2. Mirrored camera with an oblique near plane renders the scene into `RT.refl` (ground, water and rain hidden). The ground and water shaders sample it for puddles.
3. Main HDR pass into `RT.scene` (MSAA per preset). The sky writes alpha 0, geometry alpha 1, so later passes can tell sky from geometry.
4. View model (first-person staff) after a depth clear.
5. Bloom: six-level 13-tap downsample (Karis average on the first level), tent upsample.
6. Light shafts: radial blur toward the sun, fed only by sky pixels.
7. Final grade to screen: exposure, ACES, split tone, vignette, chromatic aberration, grain, dither, sRGB.

## Tunables worth knowing

- `CTRL`: walk 3.1, run 6.6, crouch 1.5, aim 2.3 m/s; accel/decel rates; jump 5.4 m/s with gravity 17; step height 0.4 m; dodge 10.5 m/s for 0.34 s.
- Stamina (inside `updatePlayer`): sprint −20/s, jump −10, dodge −20, regen 18/s (28 crouched) after 0.9 s; exhausted below 0, recovers at 30.
- `CAM`: distance, height, shoulder, FOV, mouse sensitivity, lag, strafe, side. Presets in `CAM_PRESETS`.
- `PRESETS`: `low` / `med` / `high`. Touch devices default to `low`.
- Exposure: `matFinal.uniforms.uExposure` (1.5 at sunset, 1.0 by day). In the day setting the sun intensity is 11 because Three's physically based lights need about π× more than you would expect.

## Debug hooks

`window.__debug` exposes `player`, `CAM`, `rig`, `keys`, `scene`, `fires`, `lanterns`, `wavers`, `setView(1|3)`, `setQuality('low'|'med'|'high')`, `frame(dt)`, `matFinal`, and a `playing` getter/setter.
Driving `keys` and calling `frame(1/30)` in a loop steps the game deterministically, which is how it was tested headless with Playwright.

## Known limitations

- Hero orientation lerps toward the velocity vector, so sharp turns slide sideways. A steering model with separate speed and heading (turn-rate limit, pivot on reversal) was prototyped separately and is not in this file.
- Collision is 2D axis-aligned boxes in `colliders` plus `walkable` rectangles; height comes from each collider's `h` (top), with `noStand` for things you cannot climb.
- The camera hides nothing when it is pushed into a wall. Its probe is `camBlocked()`, which steps along the boom.
- The grass, the rain and the planar reflection all scale with resolution. On weak GPUs the reflection pass (a second full scene render at 35–50% resolution) is the first thing to drop.
- FPS has never been measured on real GPU hardware: all testing used software rendering (SwiftShader).
- Window glows, ship sails and the fortress are simple primitives seen at distance.
