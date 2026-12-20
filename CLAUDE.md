# twilka-assets — assets for Blackwick

3D isometric ORPG (Vite + React Three Fiber). This repo holds only assets and the tools that generate them.
The game (github.com/IvanBalym/twilka, local `~/Projects/twilka`) does not read this repo directly: models are packed into
compact GLB by `twilka/tools/assets/build_assets.py`. New assets go to `raw/` in a format that script accepts.

## Session rules (token budget)

- Start: read `HANDOFF.md` and the current item in `TODO.md`. Nothing else up front.
- Big docs (`docs/WORLD_MAP.md`, `docs/BIOMES.md`, `docs/ASSETS.md`, …) — open only the section the step needs (grep/offset).
  `PROGRESS.md` is an archive: append to it, don't read it at start.
- One step per session. At the end: commit + push to `main`, update `HANDOFF.md` (state) and `TODO.md`.
- Keep command output short (`| tail`, `grep`), look at as few preview images as possible.
- **All documentation is written in English.** Older docs still in Russian get translated when a session edits them substantially.

## Which docs to read for what

- Spec (IDs, variant counts, budgets, priorities): `docs/ASSETS.md` — source of truth.
- Style: `docs/STYLE.md` (why) and `style/style.json` (numbers and colours). Read the relevant parts before any generation.
- World: `docs/WORLD_MAP.md` (regions, tiers, coordinate grid, assets per region), `docs/BIOMES.md` (look of each biome,
  reference prompts, assets present/missing). Read before work on biomes, new environment props and `style.json → biomes`.

## Main rule

Everything made in Blender is made by a re-runnable **Python script** in `tools/blender/`. No manual scene edits.
Seed is fixed; a rerun gives the same result.

Materials, foliage gradient and preview scene — **only via `tools/blender/lib/style.py`**.
Don't hardcode colours or roughness in generators: if a value is missing, add it to `style/style.json`.

## Running Blender

```bash
# $BLENDER is set in ~/.bashrc (Steam Blender on Steam Deck)
"$BLENDER" -b -P tools/blender/<script>.py -- <args>     # background mode for batch work
```

The `blender` MCP server (Blender with BlenderMCP addon) is only for interactive work: viewport screenshots, quick checks.
Generate and export in background mode.

## Technical requirements

- Format: glTF 2.0 `.glb`, Y-up, 1 unit = 1 m, pivot at base centre, transforms applied.
- Materials: PBR metal/rough. Textures `albedo`, `normal` (OpenGL), `orm` (R = AO, G = roughness, B = metal or height).
- Tiling textures 1024², PNG. No KTX2 here.
- Prop atlases: 1024² per group.
- Triangle budgets: tree 1.5–4k (crown from alpha-cutout cards), rock 200–1500, prop/ruin 60–1500 (small props may be
  very low), building 2–6k (small houses from 1k). Exact numbers: `style.json → budgets`.
- LOD: trees and buildings have `_LOD0` and `_LOD1` (≈40% triangles) in one `.glb`.
- Names: `category_type_size_variant`, e.g. `veg_spruce_L_02`, `rock_boulder_M_01`.
- Colour variants are a tint in the game shader, no separate models.

## Layout

```
packs/                   KayKit packs (CC0) — don't modify
sources/                 own sources (WC3-style spruce) — don't modify unless asked
tools/blender/           generators (one per asset family) + lib/ (shared code)
tools/blender/lib/export.py    shared exporter: apply transforms, pivot, LOD, glb
tools/blender/lib/style.py     materials by preset, foliage, preview scene
tools/validate.py        raw/ validator (plain python)
tools/style_check.py     albedo/VFX/frame checks against style.json
tools/world_export.py    export/world/: materials, catalog, sets, ground for the game
style/style.json         palettes, presets, biomes, factions
docs/                    ASSETS, STYLE, WORLD_MAP, BIOMES, CLIFFS, CAVES, VFX, WATER, DEFORM; refs/ (biome and map refs)
raw/<category>/          output: .glb, textures, LICENSE.txt
previews/<category>.png  contact sheet per category
HANDOFF.md / TODO.md     current state / work queue;  PROGRESS.md — done log (archive)
```

## Workflow for any asset

1. Generator in `tools/blender/`.
2. Export via `lib/export.py`.
3. `python tools/validate.py raw/<category>` — no errors.
4. `"$BLENDER" -b --python-exit-code 1 -P tools/style_check.py -- textures raw/<category>` — no FAIL.
5. Contact sheet in `previews/`: `style.preview_scene(biome)` + `style.frame_objects(...)`.
   Render `neutral` and two biomes with refs (`enchanted_glade`, `forest_autumn`) → `previews/<category>_<biome>.png`.
6. Log in `PROGRESS.md`, commit with a clear message, push to `main`.

## External resources

- Download CC0 only: Poly Haven (api.polyhaven.com), ambientCG.
- Put `LICENSE.txt` with the source link next to every downloaded set.
- Paid packs, Hunyuan/Meshy generation and characters — not without a request.

## Don't

- Characters: our own rig and clips only (`tools/blender/lib/rig.py`, `blackwick_humanoid_v1`); no third-party
  meshes, skeletons or animations (no KayKit, Mixamo). New characters only on request.
- Don't exceed budgets "just in case": a forest of hundreds of trees must fit a Telegram Mini App on a phone.
- Don't delete files in `raw/` you didn't create.
