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
   - **6b**, **6c** + model textures: merged (PR #11, #12).
   - **6d** merged (PR #13). [ ] User: check in game: ground borders, EN/RU switch, portraits in the HUD.
   - **6e** merged (PR #14).
   - **6f** done on branch `frame-checks`: descriptions by id (`locales/desc.ru.json`, `cdesc`), item cards, statuses.
   - **Sight** done on `frame-checks` (`twilka/docs/SIGHT.md`): see-through circle, line-of-sight shadows, mobs behind
     obstacles not sent by the server. [ ] User: check on the phone (circle size, shadow strength 50%, mobs popping in).
   - [ ] User: forest spot where the hero got stuck — if it still happens after `3abdcfb`, drop a note in Tiled
     (`notes` layer) at the place.
   - Instances: rock tops count as walkable for the validator (85% "unreachable" in the Ossuary).

## Next

7. ~~Checks~~ done (2026-12-20, see PROGRESS). Left: glacier `frame_target` needs a glacier region in the game;
   forest frame median 9 vs 20 — the spruce canopy fills the frame (dark lower tiers): try
   `foliage_shading.vertex_gradient_bottom` 0.45 → 0.6 for `veg_spruce_*` only, recheck cursed_forest/lakeside.
8. **[G] Performance:** runtime part done on `frame-checks` (`tools/shots --stats`: tris 99–213k, calls 50–90,
   point lights 4 at all shot points). Left: env geometry ≈ 10 MB → meshopt/quantization in `build_assets.py`
   (needs gltfpack or gltf-transform; ask before adding the dependency); materials per chunk (~170 materials in
   the scene: merge by atlas when the two foliage atlases land, step 9).
9. **[G] Game tails:** `ash` ground emissive by `embers` mask + `glow_ember` (fire_orange, pulse); tintable cloth/flags
   (faction colour); time of day for particles; remove KayKit environment from `props.glb`; two foliage atlases;
   The Hulk entrance (with the tanker model).
10. **[G] Deferred systems:** water shader (`docs/WATER.md`, depth buffer, phone check), deformation (`docs/DEFORM.md`
    checklist), particle system + FX shaders (`docs/VFX.md`, bloom threshold 1.0 at ½ res), air distortion post effect,
    lake ice, `lakeside` shallow splashes.
11. **[G] Tiers II–IV** as regions enter the game: models exist (B2, B3), need region recipes; map biomes into
    `twilka/world/biomes.jsonc` + LUTs in the builder.

## Asset fixes [A]
- [ ] Barrel stack reads as mush from above — variant "pyramid along the camera" if it bothers in game.
- [ ] `fx_shadow_wisp_pack` v2 (thin ribbons) is much fainter than v1 — check in game; raise `rho` 0.45 → 0.6 if lost.
- [ ] `bld_satyr_hollow_01` reads best with `veg_oak_L_02` at trunk point (−0.7, 2.6).
- [ ] Scorch preview darker/browner than the ref — check in game.
- [ ] Chimney smoke preview with a house in frame; M↔L cliff transition and grassy edge cap — if needed in game.
- [ ] Open question: mushroom grove biome (`mushroom_grove_*` refs) — no region on the map.
- [ ] Waiting for user feedback on iteration 2 step 6 effects.

## Iteration 5 — characters (started 2026-12-20, own rig)
- [x] **[A]** `char_hero_miner_01` + items (lantern, oil jar, pickaxe): `char_miner.py`, 8 clips. See PROGRESS.
- [x] User rejected the look of `char_hero_miner_01` (ellipsoid blobs, flat colours). Redone as a sculpt:
  `char_model_miner_01` (T-pose, static) — `char_model_miner.py`, see PROGRESS.
- [ ] User: review `previews/char_model_miner_01.png`. When approved: rig it (T-pose rest, `lib/rig.py` needs a
  T-pose bone table), re-key the 8 clips for the new proportions, replace `char_hero_miner_01`, delete the old one.
- [ ] **[G]** Load characters with their own clips: `CharacterModel` takes animations from the character glb when it
  has them (not `anims/rig_medium.glb`), scale 1.0 (model is 1.88 m; KayKit used 0.85), held items from
  `<id>.json → held` (swap jar → pickaxe for `attack_pickaxe`, hide the jar at `throw.release`, spawn the projectile
  there), hit frame from `events.hit`. `build_assets.py` must copy `raw/char/*.glb|json` as they are.
- [ ] **[A]** More clips when needed: `cast_*`, `gather` (pickaxe loop), `interact`, `dodge`, `stun_loop`, `spawn`.

## Later (needs the user's go-ahead)
- **Iteration 4 — P2 environment** (`docs/ASSETS.md`): `ground_clover`, `ground_glow_moss` (+emissive),
  `veg_enchanted_tree` ×2, `veg_mushroom_glow` ×3, `veg_vines_hanging` ×2, `fx_dust_mote` 64²;
  mark `water_caustics` as done in ASSETS.md.
- **Tiers III–IV, city, undercity, The Hulk, `ground_tar_crust`** — list in BIOMES.md → "Later".
- **Iteration 5, rest — characters and mobs** (separate "yes"; own rig, see above): P0 `hero_human_m/f`,
  hero wardrobe, `weapon_*` 6–10, `entity_form_01`, `mob_skeleton_minion`, `mob_skeleton_mage`, `boss_satyr`;
  P1 `mob_wraith`, `mob_beast`, `mob_dark_knight`, `mob_horned_brute`, `spirit_wisp`, 5 village NPCs; P2 `mob_imp`;
  ~26 humanoid clips, in-place, 30 fps, hit frame marked.
- Seasonal biome variants, swimming.
