# TODO

Only open items. When an item is done, move it to `PROGRESS.md` (append, English).
Repo tags: **[A]** twilka-assets, **[G]** twilka (game; work on a branch + PR).

## User decisions (2026-12-19/20)
- No KayKit in the environment: all world decor and ground materials are ours. KayKit characters/weapons stay until iteration 5.
- Cliffs on the 3.5 m world step; every dungeon has its own entrance; each map region has its own biome.
- Biome particles: fireflies, butterflies, dragonflies — sprites only, flying in swarms.
- Catalog and sets (`catalog.jsonc`, `sets.jsonc`) for our models are authored here.
- Tree budget (2×2 window over 250k tris) — ignored for now, revisit in step 4.
- New biome = a `style.json` entry + LUT, not new models. Refs are made by the user (Nano Banana, prompts in BIOMES.md).
- Documentation is in English (2026-12-20).

## Now — iteration 3c: starting area in the game

Work on twilka branch `world-tier1` (pushed). Steps 1 (Gemini review), 2 (Tarwell) and 3 (Pitchwood) are done.

3a. **[G] Map editor via Tiled** (user choice 2026-12-20, option D; ~2 sessions). Tiled = the user's visual view and
   a guide for Claude; recipes stay the source of truth.
   - [ ] User installs Tiled (`flatpak install flathub org.mapeditor.Tiled`).
   - [ ] Export `npm run world -- tiled`: `world/tiled/world.tmj` — image layer `previews/full.png` (scaled to metres),
         one object group per region: region shape, cliffs, ramps, paths, water, clearings (polygons/ellipses),
         `place`/`spawn`/`light`/`interactable`/`player_spawn` as points with properties (model, rot, level…);
         map grid 3.5 m; object ids = recipe step index so edits map back.
   - [ ] Import `npm run world -- tiled-import`: diff vs recipes → patch the `.jsonc` keeping comments (or write
         `edits.json` for placements), run `validate`, print a summary of changes.
   - [ ] Notes and annotations: a "notes" object layer the user draws in (text/points) → Claude reads it as tasks.
4. **[G] Lantern Hill** — grave terraces with lanterns, chapel ruins, Ossuary entrance in the cliff contour
   (+ `flatten` behind it: x ±2.5, y 0…4 m; interactable from `raw/cave/cave_entrances.json`).
5. **[G] The Ossuary, floor I** — built by the world builder as a small separate world instance (cliff walls, our models,
   light, particles), replacing the old room from `zones.json`.
6. **[G] Shared for 2–5:** cliff walls from v2 modules via `layout()` instead of the procedural strip (`jag` 0, terrain step
   +0.6…+1.8 m behind the contour); biome particles (`swarm`, `blink`, `flap`, `face`, `soft_edge` per `lib/fx.py`);
   decals (tar, cracks, roots, leaves); HUD art from PR #7; ground height-blend per `preview_world_ground.py`;
   `crypt_approach` has 9 ground materials (chunk limit 8) — drop `leaves` or `rock_dark`;
   `spawns_from_biome` in Lantern Hill places 1 of 3 (graves and plateau eat the room).
   Tarwell leftovers: `decal_tar_stain_01..03` around the derrick and the Old Bore mouth (needs a decal step);
   Old Bore interactable at (42, 15.2) r 2.5 once the dungeon exists; 15% unreachable walkable area outside the ring
   (east strip, south of the wall, outcrop top) — fill with forest or open a south gate for Satyr Row.
   Pitchwood leftovers: Likho's hut (night lair, needs a model); ravines with streams; a biome spawn sits ~7 m from
   the loggers' campfire (spawns only keep 4 m from interactables) — check in game.
   - [ ] i18n scaffold sits on twilka branch `i18n-scaffold` (not wired): wire up or drop.

## Next

7. **Checks** (mostly running scripts): `validate.py raw`, `style_check.py textures` on all categories,
   `style_check.py frame` on game screenshots (village median L 40 vs target 24) → tune light/LUT,
   byte-for-byte rerun of generators. Glacier `frame_target` on a snow frame.
8. **[G] Performance:** 2×2 window 658k tris (limit 250k) → LOD1 beyond 25 m / impostors / sparser `spruce_deep`;
   draw calls ≤ 120, point lights ≤ 4, materials per chunk ≤ 8; env geometry ≈ 11.5 MB → meshopt or quantization.
9. **[G] Game tails:** `ash` ground emissive by `embers` mask + `glow_ember` (fire_orange, pulse); tintable cloth/flags
   (faction colour); time of day for particles; remove KayKit environment from `props.glb`; two foliage atlases;
   The Hulk entrance (with the tanker model).
10. **[G] Deferred systems:** water shader (`docs/WATER.md`, depth buffer, phone check), deformation (`docs/DEFORM.md`
    checklist), particle system + FX shaders (`docs/VFX.md`, bloom threshold 1.0 at ½ res), air distortion post effect,
    lake ice, `lakeside` shallow splashes.
11. **[G] Tiers II–IV** as regions enter the game: models exist (B2, B3), need region recipes; map biomes into
    `twilka/world/biomes.jsonc` + LUTs in the builder.

## Asset fixes [A]
- [ ] `props_oil.py`: big puddle under `prop_oil_rig_02` faces down → `flat_up` like `props_tar.py` (rebuilds glb).
- [ ] Old preview scenes (`preview_green_forest.py` etc.): `rotation_euler` on imported glb is ignored → `rotation_mode`.
- [ ] Barrel stack reads as mush from above — variant "pyramid along the camera" if it bothers in game.
- [ ] `fx_ooze_drip` too small/dark; `fx_shadow_wisp_pack` is billowing smoke instead of thin ribbons.
- [ ] Below min budget (warn): `bld_house_M_02` 1539/2000, `prop_bench_01` 144, `ruin_column_04` 182, some torches,
      runes, gravestones — add detail or lower the threshold for small props.
- [ ] `bld_satyr_hollow_01` reads best with `veg_oak_L_02` at trunk point (−0.7, 2.6).
- [ ] Scorch preview darker/browner than the ref — check in game.
- [ ] Chimney smoke preview with a house in frame; M↔L cliff transition and grassy edge cap — if needed in game.
- [ ] Open question: mushroom grove biome (`mushroom_grove_*` refs) — no region on the map.
- [ ] Waiting for user feedback on iteration 2 step 6 effects.

## Later (needs the user's go-ahead)
- **Iteration 4 — P2 environment** (`docs/ASSETS.md`): `ground_clover`, `ground_glow_moss` (+emissive),
  `veg_enchanted_tree` ×2, `veg_mushroom_glow` ×3, `veg_vines_hanging` ×2, `fx_dust_mote` 64²;
  mark `water_caustics` as done in ASSETS.md.
- **Tiers III–IV, city, undercity, The Hulk, `ground_tar_crust`** — list in BIOMES.md → "Later".
- **Iteration 5 — characters and mobs** (separate "yes"): rig choice (KayKit `rig_medium` vs Mixamo); P0 `hero_human_m/f`,
  hero wardrobe, `weapon_*` 6–10, `entity_form_01`, `mob_skeleton_minion`, `mob_skeleton_mage`, `boss_satyr`;
  P1 `mob_wraith`, `mob_beast`, `mob_dark_knight`, `mob_horned_brute`, `spirit_wisp`, 5 village NPCs; P2 `mob_imp`;
  ~26 humanoid clips, in-place, 30 fps, hit frame marked.
- Seasonal biome variants, swimming.
