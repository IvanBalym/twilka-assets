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

Steps 1–4 and 3a are done and merged (PR #8); step 5 is on branch `ossuary-floor1`.

3a. **[G] Tiled** — done except: [ ] the user tries a real edit session (a rough edge or two is likely: ellipse
   rotation, object classes typed by hand). Workflow in `twilka/world/tiled/README.md`.
5. **[G] The Ossuary, floor I** — built and played by the user (walls read well; daylight and stuck-after-death fixed in
   `3abdcfb`). Merged as PR #9.
6. **[G] Shared for 2–5**, split into sub-steps (6a merged as PR #10):
   - **6b** done on branch `cliffs-v2` (PR to open: https://github.com/IvanBalym/twilka/compare/main...cliffs-v2):
     `cliff.modular` in the builder (Tarwell, Pitchwood, Lantern Hill I/II). [ ] User: check walls, ramps, the Old Bore
     and crypt openings in game. Follow-ups: [ ] Ossuary halls (union of level-0 holes) need contour extraction
     (marching squares + simplify) before they can go modular; [ ] Tarwell interior (−34…67, 9…72) is unreachable
     from the Lantern spawn on `main` too: look at the gate between `bld_tower_01` at (±4, 12).
   - **6c** done on branch `textures-fx` (stacked on `cliffs-v2`; PR after cliffs-v2:
     https://github.com/IvanBalym/twilka/compare/cliffs-v2...textures-fx): emissive decals, biome `decals` rules.
     Particles were already done (`BiomeParticles.tsx`). Same branch: **model textures fix** (`extras.tiling` /
     `extras.triplanar` were ignored by the game → flat colour). [ ] User: check in game: stone/planks/bark/cliffs
     show texture; brightness unchanged on average (detail maps, mean 0.5 × 2); ooze glows in the Ossuary.
   - **6d** ground height-blend per `preview_world_ground.py`; HUD art from PR #7; i18n scaffold (`i18n-scaffold`):
     wire up or drop.
   - [ ] User: forest spot where the hero got stuck — if it still happens after `3abdcfb`, drop a note in Tiled
     (`notes` layer) at the place.
   - Instances: rock tops count as walkable for the validator (85% "unreachable" in the Ossuary).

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
