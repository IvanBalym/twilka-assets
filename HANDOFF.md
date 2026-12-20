# Handoff

New session prompt: "Read HANDOFF.md, do step N from TODO.md". Session rules — `CLAUDE.md` → "Session rules".

## State (2026-12-20)

- **twilka-assets** (`main`, all pushed): done — iteration 1 (P0), 2 (P1 environment), 3 (our assets in the world
  instead of KayKit), 3b (9 Blackwick map biomes + LUTs, tar motif props, tier II models). Details: `PROGRESS.md`.
  Iteration 5 started (2026-12-20): first own-rig character `char_hero_miner_01` (miner with lantern + oil jar,
  pickaxe for the strike skill), 8 clips — waiting for the user's look at `previews/char_hero_miner_01_*.png`;
  the game does not load it yet (TODO → Iteration 5, [G] item). The user rejected its look: redone as a sculpted
  T-pose model `char_model_miner_01` (SDF → high poly → baked albedo + normal on a 7k low mesh), waiting for review.
- **twilka** (`~/Projects/twilka`): `main` has PR #6 and PR #7. Branch `world-tier1` (pushed): `7fb4411` catalog/sets/
  materials + `e533b9b` Gemini's region pass review + `46b4ed8` Tarwell (palisade ring, gate + towers, tavern, Old Bore
  in a NE outcrop; `place` got `solid`/`radius` overrides; palisade collision radius = reach) + `ae8c7d1`
  Pitchwood (derrick yard, loggers' camp, Tallymen post, Stillpond jetty; `place.float`) + `3aca20e`/`8984a50` Tiled export/import + `5c67d52` Lantern Hill (grave terraces, chapel ruins, grave walks). Branch `i18n-scaffold`
  (pushed): Gemini's i18next scaffold, not wired. `world-tier1` merged into `main` as PR #8 (2026-12-20). Branch `ossuary-floor1`
  (pushed, `b6dda66`): Ossuary floor I as a world instance (`world/instances/ossuary_1`, zones.json `dungeon` → `world`),
  multi-world builder (`--world <id>`, `build --all`), biome `catacomb`; `3abdcfb` stuck-hero + dungeon daylight fixes;
  `478d910` step 6a (ground decals, `"body": false` interactables, crypt_approach palette). `ossuary-floor1` merged as PR #9,
  `fixes-decals` (fixes + 6a) as PR #10. `cliffs-v2` (6b) and `textures-fx` (model textures, 6c) merged as PR #11, #12. Branch `ground-hud-i18n` (pushed,
  `0a40bcf`): step 6d — terrain height-blend, i18n (en/ru, `apps/client/src/i18n`), rendered form portraits; merged as PR #13.
  `ritual-ui-i18n` (interact button, Ritual tabs, 6e) merged as PR #14. Branch `frame-checks` (pushed): `tools/shots`
  (headless game frames, `--stats`, `--no-sight`, `--at`), biome light tuned to frame targets, hero sight
  (see-through circle, line-of-sight shadows, server hides mobs behind obstacles — `docs/SIGHT.md`), 6f descriptions,
  performance (per-instance culling, pool of 4 point lights) — PR to open.
- **World editor:** Tiled (flatpak, installed). `npm run world -- tiled` → `twilka/world/tiled/world.tmj`;
  `tiled-import [--dry]` patches recipes back (hash guard: re-export after editing recipes by hand).
  Before any world task: read the user's `notes` layer in `world.tmj` (tasks drawn on the map).
- **Next:** user opens the `frame-checks` PR and checks sight on the phone; then `TODO.md` step 9 (game tails) or the
  leftovers of 7/8 (forest canopy shading, geometry compression). The GitHub connector
  cannot open PRs (403) and `gh` is not installed: the user opens PRs. Start world steps with `tiled-import --dry` (user edits + notes).

## Pipeline

- Assets → game: `raw/` → `twilka/tools/assets/build_assets.py --env` → `env/<group>.glb` (LOD0 + `__lod1`), `ground/`, `fx/`,
  `modeltex/` (from `world_export.py -- modeltex`: detail maps for material `extras.tiling`/`triplanar`; the game
  multiplies baseColorFactor × 2 × texel, so a new tiling/triplanar set needs a `modeltex` re-export).
- World data: `tools/world_export.py -- materials|catalog|sets|ground|decals|modeltex` → `export/world/` → copy the `.jsonc` to
  `twilka/world/`; textures (ground, decal) go to the game via `build_assets.py --env`.
- World build (in twilka): `npm run world -- build|validate|stats` → `world/previews/REPORT.md`.
  Region recipes `world/regions/*.jsonc`, step types — `twilka/docs/WORLD_EDITOR.md`.
- FX: `fx_sim.py` → `vfx_cine.py`/`vfx_p1.py` → `raw/fx/effects/<id>.json` → `preview_fx.py -- <id>`.
  The game must replicate `lib/fx.py` and shader recipes from `docs/VFX.md`; distortion is a post effect.
- Checks: `tools/validate.py raw`; `style_check.py -- textures|frame shot.png --biome X|ref <jpg>`.

- Characters: `char_<who>.py` builds body (ellipsoid union → voxel remesh → decimate), gear, rig and clips via
  `lib/rig.py` → `raw/char/<id>.glb` + `<id>.json`; items `raw/char/item_*.glb` (grip at origin).
  Sculpted models: `char_model_<who>.py` (SDF parts in `lib/sdf.py` → OpenVDB → mesh → decimate → Cycles bake
  of a painted emission shader + normals, ~2 min); `--quick` = high-poly flat colours in ~40 s for shape work.
  Preview: `preview_char.py -- <id> [--view game|three|side|front] [--biome X] [--tiles clip:frame,...]`.

## Gotchas

- Game frames: `twilka/tools/shots` (README there). Server with `DEV_TELEPORT=1`; after `npm run world -- build`
  restart BOTH dev servers (the server keeps the old world in memory; Vite loses the recreated `public/world` files
  and serves index.html for chunks → empty frames). Lighting checks with `--no-sight`.
- The Edge west of Tarwell is solid spruce fill (walkable only on its east border) — by design, not a nav bug.

- Biome keys = game ids: `forest`, `cursed_forest` (Pitchwood), `forest_autumn`, `village`, `meadow`, `lakeside`,
  `crypt_approach` + map biomes `quarry, city, undercity, ash_heath, seep_marsh, salt_coast, tar_lake, glacier, catacomb`.
  A shared LUT is built by the first biome that uses it; `COLOR_ONLY` in `lut.py` = no tone curve.
- Cliffs v2 (`cliffs_v2.py`): modules on the 3.5 m world step (M 3.5 m / L 7 m), layout via `layout()` in
  `preview_cliffs.py`, rules in `docs/CLIFFS.md`. Old `cliff_module_*` are deprecated. In the game: `cliff.modular`
  (polygon/rect only) → `twilka/packages/world/src/cliffs.ts` (TS port of `layout()`); ramps crossing the contour get a
  notch; `openings` for entrances; keep edges ≥ 8 m and ramps ≥ 4 m from vertices. Doodads have `sx` (X stretch).
- Pipes and rails (`props_tar.py`): pivot at cell centre, ends at ±1.75 m — place on the 3.5 m grid, 90° turns only.
- Half-buried / frozen / floating models: `waterline` in the budget, pivot `"origin"` + `recenter`.
- Flat puddles: use `flat_up`, not `poly_dir` (a concave puddle flips its face).
- Character poses (`lib/rig.py`): aims are in the chest frame, so a leaning torso tilts them — compensate in the
  aim (pickaxe impact). glTF keeps Blender bone axes: a handslot is identity in glTF only if it points +Z with its
  Z axis on −Y. Join + `rock.canonical_order` before export, or the voxel remesh order makes the glb drift.
- Preview scenes: set `rotation_mode = "XYZ"` before rotating imported glb (importer uses quaternions).
- New generators: call `rock.canonical_order(bm)` after `chunk_bmesh`, otherwise face order drifts between runs.
- Bendable vegetation (reeds, flowers, clover) needs `veg.bend_weights`, otherwise validate fails.
- Two foliage atlases (`veg_foliage_atlas`, `veg_flora_atlas`) = two leaf materials in game. Flowers: white petals ×
  baseColorFactor, biome tint does not apply.
- Castle walls: 8 m module, outside −Y (+90° → +X, 180° → +Y); towers on grid points over joints.
- Check small-prop scale on a ~12 m close-up (game camera width), not on contact sheets.
- Lake ice: `ground_ice_cracked` tiled ~10 m + `ground_frost` patches by noise.
- Palisade in recipes: 4 m grid, pivot on the grid point, outside +Z at rot 0 (N wall 180, E 90, W −90); corner arms
  at rot 0 go W and N. Collision is one circle per model — use `place.radius`/`solid` for gates and towers.
- World recipes: `place.rot` is in **degrees** (`bake.ts`); fronts face +Z (south) at 0. Blackwick grid (0, 0) = centre of F13.
- `place.float`: pivot on the water surface (sunk derrick); otherwise models sit on the terrain under the water.
- Dungeon floors = world instances: `world/instances/<id>/`, every `npm run world` command takes `--world <id>`;
  rock-cut halls = cliff level 1 `"all"` + level-0 shapes (last matching cliff step wins).
- Live Blender (MCP) crashed during a scene build once — restart it before interactive checks.
- HUD portraits: `tools/blender/portraits.py` (KayKit model + Idle_A, 128² RGBA) → `raw/ui/portraits` →
  `build_assets.py --env` → `ui/portraits/`. A form with a new character model needs an entry in `MODELS`.
- i18n (game): UI strings only in `apps/client/src/i18n/locales/{en,ru}.json`; recipes keep English names/actions
  (client localises by interactable id / action slug); server toasts send `key` + `params` with English fallback text.
