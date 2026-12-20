# Handoff

New session prompt: "Read HANDOFF.md, do step N from TODO.md". Session rules — `CLAUDE.md` → "Session rules".

## State (2026-12-20)

- **twilka-assets** (`main`, all pushed): done — iteration 1 (P0), 2 (P1 environment), 3 (our assets in the world
  instead of KayKit), 3b (9 Blackwick map biomes + LUTs, tar motif props, tier II models). Details: `PROGRESS.md`.
- **twilka** (`~/Projects/twilka`): `main` has PR #6 (environment on our models) and PR #7 (ritual UI / HUD).
  Local branch `world-tier1` (not pushed): commit `7fb4411` (catalog/sets/materials incl. tier II and tar) plus
  **uncommitted Gemini work** from 2026-12-20 — regions `tarwell`, `pitchwood`, `lantern_hill` rebuilt with our models
  (`place`, `scatter`, `spawn`), i18n scaffold (`i18next` deps, `apps/client/src/i18n/`, not wired into the app).
  `npm run world -- validate` passes with 2 old warnings. Review list — `TODO.md` step 1.
- **Next:** `TODO.md` → "Now", step 1.

## Pipeline

- Assets → game: `raw/` → `twilka/tools/assets/build_assets.py --env` → `env/<group>.glb` (LOD0 + `__lod1`), `ground/`, `fx/`.
- World data: `tools/world_export.py -- materials|catalog|sets|ground` → `export/world/` → copy to `twilka/world/`.
- World build (in twilka): `npm run world -- build|validate|stats` → `world/previews/REPORT.md`.
  Region recipes `world/regions/*.jsonc`, step types — `twilka/docs/WORLD_EDITOR.md`.
- FX: `fx_sim.py` → `vfx_cine.py`/`vfx_p1.py` → `raw/fx/effects/<id>.json` → `preview_fx.py -- <id>`.
  The game must replicate `lib/fx.py` and shader recipes from `docs/VFX.md`; distortion is a post effect.
- Checks: `tools/validate.py raw`; `style_check.py -- textures|frame shot.png --biome X|ref <jpg>`.

## Gotchas

- Biome keys = game ids: `forest`, `cursed_forest` (Pitchwood), `forest_autumn`, `village`, `meadow`, `lakeside`,
  `crypt_approach` + map biomes `quarry, city, undercity, ash_heath, seep_marsh, salt_coast, tar_lake, glacier, catacomb`.
  A shared LUT is built by the first biome that uses it; `COLOR_ONLY` in `lut.py` = no tone curve.
- Cliffs v2 (`cliffs_v2.py`): modules on the 3.5 m world step (M 3.5 m / L 7 m), layout via `layout()` in
  `preview_cliffs.py`, rules in `docs/CLIFFS.md`. Old `cliff_module_*` are deprecated.
- Pipes and rails (`props_tar.py`): pivot at cell centre, ends at ±1.75 m — place on the 3.5 m grid, 90° turns only.
- Half-buried / frozen / floating models: `waterline` in the budget, pivot `"origin"` + `recenter`.
- Flat puddles: use `flat_up`, not `poly_dir` (a concave puddle flips its face).
- Preview scenes: set `rotation_mode = "XYZ"` before rotating imported glb (importer uses quaternions).
- New generators: call `rock.canonical_order(bm)` after `chunk_bmesh`, otherwise face order drifts between runs.
- Bendable vegetation (reeds, flowers, clover) needs `veg.bend_weights`, otherwise validate fails.
- Two foliage atlases (`veg_foliage_atlas`, `veg_flora_atlas`) = two leaf materials in game. Flowers: white petals ×
  baseColorFactor, biome tint does not apply.
- Castle walls: 8 m module, outside −Y (+90° → +X, 180° → +Y); towers on grid points over joints.
- Check small-prop scale on a ~12 m close-up (game camera width), not on contact sheets.
- Lake ice: `ground_ice_cracked` tiled ~10 m + `ground_frost` patches by noise.
- Live Blender (MCP) crashed during a scene build once — restart it before interactive checks.
