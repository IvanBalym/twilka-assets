# PROGRESS — итерация 1

> Archive of completed work. Don't read at session start; append new entries at the end, in English.
> Entries before 2026-12-20 are in Russian.

Объём итерации 1: окружение **P0** из `docs/ASSETS.md`, в порядке «Порядок сбора».
Персонажи, риги и анимации — вне скоупа (CLAUDE.md).
После каждого шага — коммит и push в `main`.

## Шаг 0. Инфраструктура стиля
- [x] `lib/style.py`: превью-сцена с полусферическим светом (небо/земля), туманом по глубине
      (композитор, FogExp как в игре, плотность приведена к игровой дистанции 22 м) и rim-светом
- [x] смоук-тест `previews/_style_test_*.png`
- [x] `.gitignore` для `__pycache__`

## Шаг 1. Текстуры земли P0 (CC0: Poly Haven / ambientCG → приведение к style.json)
Генератор: `tools/blender/tiling_textures.py` (бывш. ground_textures.py), результат `raw/ground/<id>/` (albedo, normal GL,
ORM с B = height, `<id>.json`, `LICENSE.txt`), тайл 4 м (1024 px при 256 px/м).
- [x] инструмент: скачивание (кэш в `cache/`) + нормализация albedo по style.json + ORM
- [x] `ground_mud_wet` ← Poly Haven brown_mud_02
- [x] `ground_pebbles` ← Poly Haven river_small_rocks
- [x] `ground_forest_floor` ← Poly Haven forest_leaves_04
- [x] `ground_moss` ← ambientCG Moss002
- [x] `ground_grass_short` ← ambientCG Grass004
- [x] `ground_dirt_path` ← Poly Haven dirt_floor
- [x] `ground_cobble` ← Poly Haven cobblestone_floor_001
- [x] `ground_crypt_tiles` ← Poly Haven monastery_stone_floor
- [x] `rock_cliff_01` ← Poly Haven rock_wall_02
- [x] `style_check.py textures raw/ground` без FAIL, превью `previews/ground_{neutral,enchanted_glade,forest_autumn}.png`

## Шаг 2. HDRI P0 (3 шт., 1–2K)
Генератор: `tools/blender/hdri.py`, результат `raw/hdri/` (2K .hdr + json с биомами), превью `previews/hdri.png`.
- [x] `hdri_night_overcast` ← Poly Haven kloppenheim_07
- [x] `hdri_dusk` ← Poly Haven kloppenheim_01
- [x] `hdri_forest_day` ← Poly Haven forest_slope

## Шаг 3. Общий экспорт и валидатор
- [x] `tools/blender/lib/export.py`: копии с применёнными модификаторами и трансформами, слияние в один меш
      на LOD, pivot в центр основания, `_LOD0`/`_LOD1` (свой LOD1 или Decimate до 40%), .glb Y-up,
      текстуры встроены, custom properties материалов → `extras`
- [x] `tools/validate.py` (без зависимостей): имя, трансформы, pivot, бюджет треугольников и LOD
      из `style.json → budgets`, пресеты/alpha/doubleSided/свечение материалов, размер текстур,
      наборы текстур земли и лицензии
- [x] `tools/blender/export_smoke.py`: экспорт двух тестовых ассетов в `cache/` + валидатор
- [x] `style.material`: односторонние материалы для всех пресетов, кроме двусторонних

## Шаг 4. Растительность P0
- [x] `veg_spruce` ×4 (S, M, L, XL) — `tools/blender/veg_spruce.py`: ярусы-юбки с рваным краем
      + карточки лап, полосы светотени по ярусам, свой LOD1
- [x] `veg_spruce_dead` ×2 (M, L со сломанной верхушкой)
- [x] `veg_bush` ×4 (S, M ×2, L) — `tools/blender/veg_bush.py`: клубы из ядра и карточек листьев
- [x] `veg_fern` ×3 (S, M, L) — `tools/blender/veg_fern.py`: розетка вай-арок
- [x] `veg_grass_clump` ×4 — `tools/blender/veg_grass.py`: обычный, высокий, «сухой», «заиндевевший»
      (цвет — tint биома, варианты отличаются формой)
- [x] `validate.py raw/veg` без ошибок, `style_check` атласа ok, превью `previews/veg_{neutral,enchanted_glade,forest_autumn}.png`
- [x] атлас карточек листвы `raw/veg/atlas/veg_foliage_atlas_albedo.png` (`tools/blender/veg_atlas.py`):
      лапа, клуб листьев, вайя, трава + сплошные образцы для ядер
- [x] общий превью-лист категории `tools/blender/preview_category.py` → `previews/veg_*.png`

## Шаг 5. Камни P0
- [x] `rock_boulder` ×6 (S×2, M×2, L×2) — `tools/blender/rocks.py` + `lib/rock.py`: срез icosphere
      плоскостями (крупные грани), плоский верх под мох, фаска рёбер
- [x] `rock_pebbles` ×4 — россыпи гранёных камешков. Своего атласа нет: все камни берут
      triplanar `rock_cliff_01` (`extras.triplanar`), base color — холодный множитель `stone_tint`
- [x] `rock_cliff_01` перенесён на ambientCG Rock014 (серый холодный вместо буро-зелёного)
- [x] `cliff_module` ×8 — `tools/blender/cliffs.py`: straight, high, low, ledge, end, corner_in,
      corner_out, scree. Клетка 4×4 м, pivot — центр клетки (`export(pivot="origin")`), профиль
      по высоте общий для всех модулей (стыки без щелей и без плоских «рамок»), triplanar rock_cliff_01
- [x] `validate.py raw` без ошибок, превью `previews/{rock,cliff}_{neutral,enchanted_glade,forest_autumn}.png`

## Шаг 6. Деревня P0 (реф `docs/refs/village_overview.jpg`)
- [x] реф сохранён, биом `village` переснят с рефа: сумерки, frame_target L 24/44, палитра кадра
- [x] список деревни в `docs/ASSETS.md` сверен с рефом: частокол, вышки, лавки, причалы,
      каменные мосты; замок — P1 (кроме закрытых ворот с решёткой)
- [x] тайлящиеся наборы построек `raw/tex/`: wood_planks, plaster, roof_slate, thatch, stone_wall,
      log_bark (`tiling_textures.py`, бывш. ground_textures.py); материал ссылается на набор через
      `extras.tiling`, UV модели в тайлах; превью `previews/tex_*.png`
- [x] общий модуль построек `lib/bld.py` (Builder: многоматериальные грани, планарные UV в тайлах,
      брус, плиты скатов; фахверковый дом `gable_house`) + пробный `bld_house_M_01`
      (`bld_houses.py`): 2004 / LOD1 506 треугольников, превью `previews/bld_*.png` (+ `village`)
- [x] пробный дом согласован; доработки: скаты с прогибом и неровностью (`roof_grid`), конёк по
      прогибу, COLOR_0 — затенение у земли и под свесом, мох на крышах (`house_shade`)
- [x] дома: `bld_house_S_01`, `M_01`, `M_02`, `L_01`, `bld_tavern_L_01` (крыльцо, вывеска),
      сараи `bld_shed_S_01`, `M_01` (доски, камыш); бюджеты `bld_shed`, `bld_house_S` в style.json
- [x] `bld_town.py`: частокол ×4 (straight, corner, end, broken; клетка 4 м), ворота + створка
      (pivot — петля), башня (каменный низ, деревянный верх, шатёр, флаг), вышка на сваях,
      лавки ×2 (ткань tintable), каменный мост: пролёт + въезд (клетка 8 м), деревянный мост,
      причал: настил, сходни, сваи; забор ×3; ворота замка с решёткой (LOD0 3700 / LOD1 1500)
- [x] превью: биомный tint только для листвы (ткань красится в игре своим цветом)
- [x] сборная сцена из ассетов `tools/blender/preview_village.py` →
      `previews/village_scene_{village,neutral}.png` (площадь, лавки, дома, частокол, башни, ели)
- [x] пропы `props_village.py` (raw/prop, 14): факел на стене и на шесте, фонарь, бочки ×2,
      ящики ×2, мешки, телега, колодец, указатель, скамья, костёр (камни — triplanar), лодка;
      огонь — ядро fire_orange, языки пламени — VFX. Превью `previews/prop_*.png` (+ `village`)

## Шаг 7. Руины и склеп P0
- [x] `tools/blender/ruins.py`: `ruin_column` ×4 (целая, сломанная, пень, упавшая), `ruin_wall` ×3
      (поблочно: ступенчатый слом, арка окна, угол), `grave_stone` ×4 (скруглённое, кельтский крест,
      наклонённое с отколом, гробница), `prop_chest` ×2 (закрыт / открыт), `crypt_entrance_01`
      (портик, арка, решётка, жаровни spirit_cyan; LOD0 2783 / LOD1 845)
- [x] сверх P0 (есть на рефах): `ruin_shrine_01` (ступенчатый трон, руна spirit_cyan),
      `ruin_runestone` ×3 (spirit_cyan / void_green)
- [x] камень — скала rock_cliff_01 triplanar; мох и затенение — COLOR_0 (`bld.ruin_shade`)
- [x] исправлен экспорт COLOR_0: без слоя «по умолчанию» экспортёр писал белый COLOR_0, а цвет
      уходил в COLOR_1 (затенение домов и мох в игре не видны); части без цвета при слиянии
      давали чёрный COLOR_0. Все glb пересобраны, проверка: COLOR_1 нет, тёмного COLOR_0 нет
- [x] превью `previews/{ruin,grave,crypt}_*.png` (+ `crypt_approach` для склепа и надгробий)

## Шаг 8. Вода, декали, VFX, LUT (P0)
- [x] вода (`tools/blender/water.py`, всё кодом): `water_normal_01/02` (FFT, спектр Филлипса),
      `water_foam`, `water_ripple_flipbook`, `water_caustics`; сверх P0 — `waterfall_strip`,
      `waterfall_foam`, `water_splash_flipbook`, меши `water_waterfall_{S,M,L}_01` под модули обрыва
- [x] рецепт шейдера для игры — `docs/WATER.md`, числа — `raw/water/water.json`;
      превью `preview_water.py`: река с водопадом в 4 биомах + видео `previews/water_village.mp4`
- [x] декали (`decals.py`): `decal_puddle` ×3 (маска: мокрота / вода / глубина),
      `decal_leaves_scatter` ×3 (нейтральные под tint `vegetation_tints`), превью `previews/decal.png`
- [x] VFX P0 (`vfx.py`, белые/серые): rain_streak, rain_splash, fog_noise, smoke_soft (8×8),
      glow_dot, firefly, circle_cast, circle_target (по рефу), slash_arc ×2, impact_flash, spark,
      dissolve_noise; сверх P0 — `fx_rune_marker` (руны в круге с осеннего рефа). Превью `previews/fx.png`
- [x] LUT (`lut.py`, 33³ .cube): `storm_night`, `forest_green`, `forest_autumn` + `enchanted`, `crypt`,
      `village_dusk`. По кадру сцены и рефу биома (тон, сплит-тон, насыщенность; наклон кривой
      ограничен), без рефа — параметрически. До/после — `previews/lut_*.png`

---

# PROGRESS — итерация 2

Объём: **P1** окружения из `docs/ASSETS.md`, по биомам. Первым идёт `forest_autumn` (есть реф),
затем `forest`, потом замок и остаток VFX/декалей. Персонажи по-прежнему вне скоупа.

## Шаг 1. Текстуры земли P1
`tiling_textures.py`; правила albedo теперь общие с `style_check.albedo_rules`. Исключения в
`style.json → albedo.exceptions` сопоставляются по `match`/`skip_prefix`, у снега, инея и льда
свой коридор медианы. Новый пресет `sand_wet`. Режим `-- <id> --preview` перерисовывает только превью.
- [x] `rock_cliff_mossy` ← Poly Haven mossy_rock
- [x] `ground_leaves_autumn` ← Poly Haven dry_decay_leaves (цветной, без tint: правило `foliage_tintable` на `ground_*` не действует)
- [x] `ground_grass_dry` ← Poly Haven withered_grass
- [x] `ground_snow` ← ambientCG Snow014 (в шаге 3 заменил snow_02: у него повторялись тёмные завитки мусора)
- [x] `ground_ice_cracked` ← ambientCG Ice004 + маска `_cracks.png` (это и есть `ice_cracks_mask` из раздела воды)
- [x] `ground_frost` ← ambientCG Snow013
- [x] `ground_sand_shore` ← Poly Haven damp_beach_sand
- [x] validate / style_check без ошибок, превью `previews/ground_*.png` (4 колонки)

## Шаг 2. Следы и приминание (фундамент под деформацию от движения)
Рецепт для игры — `docs/DEFORM.md`, числа — `style.json → deformation` (копия в `raw/trail/trail.json`).
- [x] карта следов RGBA8 вокруг игрока: R вдавливание, G бортик, B примятость, A направление хода;
      тороидальная адресация, затухание без ping-pong (ReverseSubtract)
- [x] `tools/blender/trail.py` → `raw/trail/trail_stamps.png`: сапог, копыто, лапа, тело
- [x] поверхности: снег displace (0.10 м + бортик 2.5 см, дно → `ground_snow_trampled` ← ambientCG
      Snow006), иней / грязь / песок / тропа imprint, трава / мох / подстилка / листья press;
      блок `deform` в json каждого набора
- [x] растительность: атрибут `_BEND` (`veg.bend_weights`, экспорт `export_attributes`) у травы,
      папоротников и кустов; валидатор требует его у семейств из `deformation.bend.models`
- [x] трава у края тропы раздвигается (`push_curve`), в середине ложится по ходу и темнеет
- [x] материал приминаемой листвы без разворота нормали задней грани
      (`style.bend_foliage_material`: убрал тёмные «звёзды» папоротников и травы в превью);
      ели не трогаем
- [x] превью `tools/blender/preview_deform.py` → `previews/deform_{neutral,forest_autumn,enchanted_glade}.png`
      + `deform_closeup_forest_autumn.png`; перерисованы `previews/veg_*.png`

## Шаг 3. Осенний биом: модели
- [x] `frozen_shore.py`: `ice_chunk_{S,M,L}_01` (63–189 tris, верх — снег, бока — лёд),
      `snow_drift_{M,L}_01` (форма от ветра, юбка 12 см под землёй), `rock_shore_{S,M,L}_01` (мокрая полоса)
- [x] pivot «по уровню воды» для льдин и прибрежных камней: `budgets.*.waterline` = сколько модели
      может быть под водой; валидатор это проверяет; игра ставит модель на высоту воды/льда
- [x] `veg_reeds.py`: `veg_reeds_{M,L}_01` — карточки «grass» + рогоз, `_BEND` по всей модели
      (валидатор проверяет диапазон `_BEND` по мешу целиком, а не по примитиву)
- [x] `veg_deadwood.py`: `veg_log_{M,L}_01` (у L выворотень), `veg_stump_{S,M}_01` (спил / слом),
      `veg_branches_0{1,2,3}`; мох и затенение у земли — `bld.deadwood_shade`
- [x] `veg_mushroom.py`: `veg_mushroom_01` (семейка), `veg_mushroom_02` (россыпь)
- [x] превью категорий `ice`, `snow`, `rock`, `veg` + `veg_shore_*` (`preview_category.py --only ... --out ...`)
- [x] сцена берега `preview_frozen_shore.py` → `previews/shore_scene_{forest_autumn,neutral,enchanted_glade}.png`
- [x] validate / style_check без ошибок; генераторы детерминированы (md5 трёх запусков;
      для составных камней — `rock.canonical_order`)

## Шаг 4. Зелёный лес P1
- [x] второй атлас `raw/veg/atlas/veg_flora_atlas_albedo.png` (`veg_atlas.py`, `veg.FLORA`): дубовые листья,
      клевер, стебли, 4 головки цветов; лепестки белые, цвет цветка — `color_mul` материала
      (glTF baseColorFactor, `albedo_colors.flower_*`); первый атлас побайтно не изменился
- [x] `veg_oak.py`: `veg_oak_M_01`, `veg_oak_L_01`, `veg_oak_L_02` (2.1–3.5k tris, LOD1 ≈ 0.42) —
      ствол с контрфорсами, сучья к клубам кроны; вынос кроны рассчитан под наклон камеры 58°,
      чтобы основание ствола выглядывало
- [x] `veg_flowers.py`: `veg_flower_01..06` (06 светится spirit_cyan), `veg_groundcover_01/02`
      (клевер, мелкие листья) с `_BEND`; `veg_lilypad_01/02` (pivot — поверхность воды)
- [x] `veg_roots.py`: `veg_roots_01..03` — цепочки брёвен, полузарыты, мох `deadwood_shade`
- [x] `rock_terrace.py`: `rock_terrace_block_01..04` (`rock.block_bmesh`: блок, ряд, угол, ступени)
- [x] превью `veg_*`, `rock_*`, `veg_forest_*`; сцена `preview_green_forest.py` →
      `previews/forest_scene_{enchanted_glade,forest,neutral}.png` + `forest_closeup_enchanted_glade.png`
- [x] validate / style_check без ошибок; генераторы детерминированы (md5 двух запусков)

## Шаг 5. Замок на возвышении P1
`bld_castle.py`, масштаб — по надвратной башне `bld_castle_gate_01` (итерация 1).
- [x] `bld_castle_wall_{straight,corner,end,broken}_01` — модули сетки 8 м (`budgets.bld_castle_wall.modular`,
      pivot — точка сетки, снаружи −Y): боевой ход 7 м, толщина 2.4 м, откос цоколя, зубцы, бойницы;
      пролом с обломками (80–640 tris, без LOD: модулей много, они дешёвые)
- [x] `bld_castle_tower_round_01` (682 / LOD1 208), `bld_castle_tower_square_01` (1614 / 630) — машикули, зубцы
- [x] `bld_castle_keep_01` (1971 / 530): корпус 11×9×14 м, угловые башенки с шатрами, кровля за парапетом,
      вход по ступеням, знамя (ткань — tint)
- [x] превью `previews/castle_*.png`; сцена `preview_castle.py` → `previews/castle_scene_{neutral,forest_autumn,village}.png`
      (ограда 32×32 м на холме — образец расстановки и поворотов модулей)
- [x] validate / style_check без ошибок; генератор детерминирован

## Шаг 6. VFX и декали P1
- [x] пайплайн AAA-эффектов (docs/VFX.md): объёмная симуляция `fx_sim.py` + `lib/fluid.py` → pack-флипбуки
      (взрыв, огненный клуб, дым, клочья тени), слои `vfx_cine.py`, `lib/fx.py`, `preview_fx.py`
      (листы ключевых кадров, bloom; `--mp4` — ролик), проверка эффектов в validate.py
- [x] эталон `fx_fireball` (одобрен), листы в neutral / enchanted_glade / forest_autumn, ролики `previews/fx/*.mp4`
- [x] текстуры P1 (`vfx_p1.py`): fx_lightning, fx_electric_arc, fx_snowflake, fx_leaf_falling, fx_godray,
      fx_circle_portal, fx_vortex, fx_beam + fx_beam_core, fx_ghost_trail, fx_ooze_drip; fx_shadow_wisp_pack (`fx_sim.py`)
- [x] эффекты: fx_lightning_strike, fx_arcane_beam, fx_electric_arc_burst, fx_portal, fx_void_vortex,
      fx_snowfall, fx_leaves_falling, fx_godrays, fx_wraith, fx_ooze_drip — листы `previews/fx/<id>_*.png`
- [x] декали (`decals.py`): decal_scorch_01, decal_cracks_01/02, decal_roots_01/02, decal_blood_ooze_01/02;
      листы `previews/fx.png`, `previews/decal.png`

## Шаг 7. Добыча жижи и закрытие итерации 2
- [x] `prop_oil_rig` ×3 (`props_oil.py`): буровая вышка над скважиной (977 tris), насос-качалка (575),
      хранилище — бак, бочки, труба на козлах (1085). Жижа — пресет `ooze` (style.json), в устье
      свечение ooze_violet (`glow_ooze`); бюджет `prop_oil_rig` 400–2500. Превью `previews/prop_oil_rig_*.png`
- [x] P1 окружения из docs/ASSETS.md закрыт; осталось P2 и персонажи (вне скоупа)

---

Дальше: итерация 3 — P2 окружения, итерация 4 — персонажи и мобы. Подробная очередь — `TODO.md`.

## Итерация 3 — наши ассеты в мире (план — `TODO.md`)

### Шаг 0. Биомы: одни имена с игрой (2026-12-19)
Ключи `style.json → biomes` = id биомов игры (`twilka/world/biomes.jsonc`), облик — по регионам
`docs/WORLD_MAP.md` и рефам пользователя `docs/refs/biomes/`.

| Биом | Регион карты | Было | Реф | LUT |
|---|---|---|---|---|
| `village` | Tarwell | `village` | village_overview | `village_dusk` |
| `meadow` | Highcroft Vale днём, луг у деревни | новый | biomes/highcroft_day | **`highcroft_noon`**, новый |
| `forest` | Hornwood, ельник у деревни | `deep_forest` | deep_forest | `forest_green` |
| `cursed_forest` | Pitchwood (ночь, ливень) | `storm_forest` | **biomes/pitchwood_night** (был без рефа) | `storm_night`, теперь по рефу |
| `lakeside` | Stillpond в Pitchwood (вечер) | новый | biomes/pitchwood_dusk | **`pitch_dusk`**, новый |
| `crypt_approach` | Lantern Hill | — | — | `crypt` |
| `enchanted_glade` | Glimmerfall (в игре пока нет) | — | enchanted_glade | `enchanted` |
| `forest_autumn` | Rimewater (в игре пока нет) | `autumn_frost` | autumn_frost | `frost` (был `autumn_frost`) |

- [x] переименование по всему репо (код, `raw/*.json`, доки, имена превью); файлы рефов не трогал
- [x] `style_check.py -- ref <картинка>` — снимает с рефа `frame_target` и `frame_palette`
- [x] `cursed_forest`: реф, палитра, свет ярче (солнце 0.35 → 0.5), акцент `ooze_violet`; `meadow`, `lakeside` — новые
- [x] HDRI: `meadow` → `hdri_forest_day`, `lakeside` → `hdri_dusk`; `water.json → biomes` из style.json
- [x] LUT: `lut.py` — Pitchwood по рефу, `highcroft_noon`, `pitch_dusk`; остальные .cube не изменились
      (листы `previews/lut_*.png`: кадр | с LUT | реф)
- [x] `style_smoke.py` — все биомы, общий лист `previews/_style_test_all.png`
- [x] validate — 0 ошибок

### Шаг 1. Земля: материалы мира на наших текстурах (2026-12-19)
- [x] новые наборы (`tiling_textures.py`): `ground_dirt_road` (Poly Haven dry_mud_field_001 — утоптанный грунт,
      без колеи: текстура кладётся по миру), `ground_gravel` (rocky_trail — щебень карьера и склепа)
- [x] `TUNE` в `tiling_textures.py` — доводка albedo набора: дорога светлее травы (L 50), тропа `ground_dirt_path`
      не рыжая (L 45, насыщенность × 0.6); иначе дорога в тёмных биомах сливалась с травой
- [x] `tools/world_export.py -- materials` → `export/world/materials.jsonc`: 13 материалов игры + `snow`, `frost`,
      `ice`, `cobble`; формат игры (`texture`, `procedural` как запасной вид с цветами с нашего albedo, scale = 1/tile_m)
      + `tint`, `blend: height`, `walk.footstep`. `grass_dark` = трава × tint, `rock_dark` = скала × tint
      (отдельный набор не нужен), `leaves` (хвоя) = `ground_forest_floor`
- [x] `preview_world_ground.py` — земля 6 биомов игры по правилам `biomes.jsonc` (доли, тропа, площадь, берег),
      смешивание по height (рецепт для шейдера игры — в docstring) → `previews/world_ground*.png`
- [x] тёплый цвет обрыва — не делаем: по STYLE.md камни серые и холодные, тон даёт свет биома
- [x] validate / style_check без ошибок

### Шаг 2. Декор: замена моделей KayKit (2026-12-19)
| KayKit (`world/catalog.jsonc`) | Наше |
|---|---|
| `spruce` (OBJ) | `veg_spruce_S/M/L/XL_01` |
| Tree_1/2/4_A | **`veg_oak_S_01`** (новый, молодой), `veg_oak_M_01`, `veg_oak_L_01/02` |
| Tree_Bare_1/2_A | **`veg_tree_dead_M/L_01`** (новые), `veg_spruce_dead_M/L_01` |
| Bush_1_A, Bush_2_C (цветущие) | **`veg_bush_flower_01/02`** (новые) |
| Bush_2_A, Bush_4_A | `veg_bush_S/M/L` |
| Grass_1/2_A | `veg_grass_clump_01..04` |
| Rock_1_A / 2_B / 3_C | `rock_boulder_S/M/L`, `rock_pebbles_*` |
| rubble_large | **`ruin_rubble_01/02`** (новые) |
| pillar | `ruin_column_01..04` |
| barrel_large / small, crates_stacked | `prop_barrel_01/02`, `prop_crate_01/02` |
| banner_red | **`prop_banner_01/02`** (новые) |
| candle_lit | **`prop_candles_01/02`** (новые) |
| интерактивы: костёр, торговец, сундук, склеп, алтарь | `prop_campfire_01`, `bld_market_stall_01`, `prop_chest_01`, `crypt_entrance_01`, **`ruin_altar_01`** (новый) |

- [x] `veg_oak.py`: `veg_oak_S_01` (1744 / LOD1 770); фильтр `-- имя`
- [x] `veg_tree_dead.py` (новый): дерево сучьев из seed, LOD0 и LOD1 из одной формы; M 1226 / 488, L 1580 / 596;
      бюджет `veg_tree_dead` 800–3000 (без листвы дешевле живого)
- [x] `veg_bush.py`: `veg_bush_flower_01/02` — клубы + головки лепестков (белые, фиолетовые), с `_BEND`
- [x] `props_village.py`: `prop_banner_01/02` (ткань — материал `banner`, tint фракции), `prop_candles_01/02`
      (воск — новый пресет `wax`, пламя — `fire_orange`)
- [x] `ruins.py`: `ruin_rubble_01/02` (куча блоков по куполу + осколки), `ruin_altar_01` (гладь — материал `mirror`,
      руны `spirit_cyan`)
- [x] style.json: пресет `wax`, цвета `banner_cloth`, `candle_wax`, `mirror_dark`, бюджет `veg_tree_dead`
- [x] превью `previews/{veg,prop,ruin}_*.png`; validate (0 ошибок, warn только старые), style_check 0;
      повторная сборка побайтно совпадает

### Шаг 3. Каталог и наборы декора (2026-12-19)
- [x] `tools/world_export.py -- catalog` → `export/world/catalog.jsonc`: 146 моделей (все glb, кроме утёсов — шаг 4),
      формат `CatalogEntry` игры + `file`, `height`, `lod1`. Радиус: у деревьев — ствол с комлем без карточек листвы
      (у живых елей не меньше 0.3 кроны, лапы до земли), у остального 0.75 габарита, у построек — круг равной площади.
- [x] `tools/world_export.py -- sets` → `export/world/sets.jsonc`: 22 набора. 11 с id игры (биомы игры ссылаются на них
      без правок) + новые `forest_floor`, `deadwood`, `cursed_undergrowth`, `meadow_flowers`, `glade_glow`,
      `shore_reeds`, `shore_rocks`, `lilypads`, `graveyard`, `ancient_ruins`, `frost_scatter`.
      Нефтяные вышки и вход в склеп — ориентиры для `place`, не наборы.
- [x] `tools/blender/preview_world_decor.py`: биомы игры с их слоями декора на наших моделях поверх земли шага 1 →
      `previews/world_decor_<биом>.png`, `world_decor.png`. Треугольники на чанк 32×32 м:

| биом | треугольников на чанк |
|---|---|
| meadow | ≈38 тыс. |
| village (без построек) | ≈7 тыс. |
| forest | ≈236 тыс. |
| cursed_forest | ≈203 тыс. |
| crypt_approach | ≈76 тыс. |
| lakeside | ≈100 тыс. |

### Шаг 4. Утёсы-конструктор v2 (2026-12-19)
- [x] `tools/blender/cliffs_v2.py`: 27 модулей `cliff_*` под шаг 3.5 м (M 3.5 м, L 7 м): прямые ×3, углы 90° и 45°
      наружу/внутрь, контрфорс `joint`, торцы `end` (две стороны), боковины пандуса (M 7 м, L 12 м, две стороны),
      полка `ledge_L`, осыпь. Общий профиль по высоте + перекрытие 0.3 м — стыки без шва.
      M — 340 треугольников, L — ~620, боковина L — 938.
- [x] `tools/blender/preview_cliffs.py`: `layout()` — эталон раскладки по контуру; кольцо плато с изломами 90°/45°/±20°,
      карманом и пандусом → `previews/cliff_ring_*.png`, крупно пандус `cliff_ramp_*.png`; контакт-лист `cliff_v2_*.png`
- [x] `docs/CLIFFS.md`: оси, полоса модуля, требования к рельефу игры, правила раскладки
- [x] style.json: бюджеты `cliff_ramp_side` (modular 6.5) и `cliff_joint`; каталог мира — 173 модели (+ утёсы v2)
- [x] старые `cliff_module_*` не удалены, помечены устаревшими в ASSETS.md

### Шаг 5. Входы в данжи (2026-12-19)
- [x] `tools/blender/caves.py`: 9 входов, у каждого данжа свой стиль (docs/CAVES.md): Hollow of Horns (рога, черепа,
      тотемы), Old Bore (крепь, обсадная труба, жижа), Sunken Registry (портал часовни во льду, печати),
      Smugglers' Sluice (кирпичный водосброс, решётка, шлюз), Root Vault (эльфийская арка, корни, руны),
      Deepbore (железный портал Компании, клеть, копёр), The Still (кирпичный цех, медный куб), Undercroft
      (притвор подвалов, герб Vey), логово-грот. The Ossuary — crypt_entrance_01. The Hulk — с моделью танкера.
- [x] входы в утёс — лицо cliffs_v2 с проёмом (`wall(hole=…)`, модули утёсов побайтно не изменились), тоннель 4 м
      с темнотой по COLOR_0 и тёмным «фартуком» у порога: с камеры 58° проём сжат, вход читается по пятну
- [x] `raw/cave/cave_entrances.json` — точка интерактива, радиус, данж, регион, высота утёса
- [x] style.json: цвета bone_tint, cave_void, seal_wax, бюджет cave_entrance; bld: ключи bone, void, seal, ice
- [x] превью `previews/cave_*.png` (лист 3×3: вход между cliff_wall с плато); validate 0, style_check 0, повтор побайтно;
      каталог мира — 182 модели

### Шаг 6. Частицы биомов (2026-12-19)
- [x] `tools/blender/vfx_biome.py`: `fx_butterfly` (4 вида × 4 кадра взмаха, серый под tint), `fx_dragonfly`
      (2×2, полупрозрачные крылья)
- [x] `lib/fx.py`: рой (`swarm`: тучи с блуждающим центром, drift / flutter / dart), мигание `blink`, окраски
      `colors`, взмах `flap`, `face: velocity`, `soft_edge`, цвет `biome:<ключ>`; старые эффекты не изменились
      (пики совпадают)
- [x] 6 эффектов `raw/fx/effects/biome_*` под типы biomes.jsonc: fireflies, butterflies, dragonflies, ground_fog,
      embers, chimney_smoke; блок `ambient` (время суток, где держать объём, биомы)
- [x] style.json: цвета butterfly_cream/yellow/blue/rust, dragonfly_teal, дым `chimney`
- [x] превью `previews/fx/biome_*_{game,cine}_<биом>.png`; validate проверяет swarm и ambient; style_check 0

### Шаг 7. Подключение в игре (2026-12-19, twilka ветка `assets-v3-environment`)
- [x] `tools/world_export.py -- ground`: albedo земли 256² × tint для игры → export/world/ground/
- [x] каталог: варианты `<id>_far` (ели сразу в LOD1), набор `spruce_wall_far`; spruce_deep на них
- [x] туман `biome_ground_fog` крупнее и прозрачнее (в игре клубы 5–7 м читались пятнами)
- [x] в twilka: сборка env/ground/fx, клиент рисует наши модели (цвет вершин, tint листвы по биому, LOD1),
      настоящие текстуры земли, частицы биомов; мир собран, проверки — в TODO шага 7


## Итерация 3б — мир Blackwick

### Шаг Б1. Биомы карты (2026-12-20)
- [x] style.json → biomes: `quarry` (The Shelves), `city` (столица), `undercity` (Underways), `ash_heath` (The Scorch),
      `seep_marsh` (Sumpmire), `salt_coast` (Drowned Coast), `tar_lake` (Pitch Lake, Mothercut), `glacier` (Greyteeth),
      `catacomb` (Deep Archive); `frame_target` и палитра сняты с рефов `docs/refs/biomes/` (`style_check.py -- ref`)
- [x] LUT: `city_smog`, `scorch`, `marsh`, `tar_lake`, `quarry_dust`, `salt_fog`, `glacier`; `undercity` и `catacomb` → `crypt`;
      старые LUT побайтно не изменились
- [x] lut.py: общий LUT строит первый биом; `COLOR_ONLY` (glacier) — только цвет рефа, без тоновой кривой
- [x] HDRI отражений и цвета воды (`water.json`, `water.py -- --meta`) для новых биомов
- [x] превью `previews/biomes_world.png` (`preview_biomes_world.py`: сцена с LUT | реф), `previews/lut_*.png`

### Шаг Б2. Мотив смолы и ярус I (2026-12-20)
- [x] `tools/blender/props_tar.py`: трубы-модули шага 3.5 м (`prop_pipe_straight/elbow/tee/valve/burst/support_01`,
      pivot — центр клетки, концы на ±1.75 м, ось на 0.43 м), вышки `prop_derrick_01` (ворот, бадья, фонари),
      `_broken_01` (верх рухнул рядом, котёл), `_sunk_01` (по пояс в болоте, pivot на воде), смоляные карманы
      `prop_seep_pocket_S/L_01`, `prop_grave_lantern_01`, `prop_barrel_stack_01`, `prop_crane_01`, `prop_minecart_01`,
      рельсы `prop_rail_straight/curve_01` (колея 0.62 м, поворот R 5.25 м)
- [x] style.json: бюджеты prop_pipe / prop_rail (modular), prop_derrick, prop_derrick_sunk (waterline), prop_crane,
      prop_seep_pocket; цвет `tar_crust`; исключение albedo `tar_stain`; bld.py: материал `crust`, свечение
      `glow_ooze_dim` (отлив на глади, 0.5)
- [x] `decal_tar_stain_0{1,2,3}` (пятно, потёки по стене, капли) в `decals.py`; старые декали побайтно не изменились
- [x] каталог мира +17 моделей, наборы oil_field, tar_seeps, derrick_ruins, quarry_works, lantern_graves
- [x] превью `previews/prop_tar_*.png`, сцены `previews/world_{tarwell,pitchwood}_*.png` и `_vs_ref.png`
- [x] `lib/lut_io.py` — LUT на кадре и листы «кадр | реф» (preview_biomes_world.py переведён, лист не изменился)

### Шаг Б3. Ярус II (2026-12-20)
- [x] `tools/blender/tier2.py` (13 моделей, LOD1 своей сборкой у построек, колокольни и деревьев):
      Hornwood — `bld_satyr_hollow_01` (землянка-холм в дёрне под обломанным дубом, круглая дверь и окна, корни),
      `_02` (дом в дупле, соломенная шапка), `bld_tent_01` (навес с фестоном), `_02` (двускатная), `prop_trophy_rack_01`,
      `prop_chalice_01`; Rimewater — `prop_husk_shell_01/02` (пустой панцирь 2.9 м; полузарытый с проломом),
      `prop_bell_spire_01` (колокольня во льду, pivot на льду, низ −2.4 м), `bld_chapel_S_01`; Scorch —
      `veg_tree_charred_M/L_01`, `bld_still_ruin_01` (котёл с рваной дырой, трубы, обгорелый каркас, стены, вышка)
- [x] `ground_ash` (Poly Haven burned_ground_01, CC0) + маска углей `embers` в tiling_textures.py
- [x] style.json: бюджеты bld_satyr_hollow, bld_tent, bld_chapel, bld_still_ruin, prop_bell_spire и prop_husk_shell
      (waterline), veg_tree_charred; цвета turf_tint, bark_charred, chitin_tint, bell_bronze, rust_tint; исключение
      albedo `ground_ash`; bld.py: материалы turf, char, chitin, bronze, rust, свечение glow_ember
- [x] каталог +13 моделей, наборы charred_forest, shellyard, hunter_camp, материал земли `ash`
- [x] превью `previews/{bld_tier2,prop_tier2,veg_charred}_*.png`, сцены `world_{hornwood,rimewater,scorch}_*.png`
- [x] validate.py raw — 0 ошибок; style_check ground_ash — ok; повторный запуск tier2.py даёт те же glb

## 2026-12-20 — Iteration 3c, step 1: Gemini review (twilka `world-tier1`, `e533b9b`)

- Gemini wrote `rot` in radians; the builder reads degrees, so every placement was ~0°. Converted.
- Tarwell: Old Number One well yard at its map point (35, 20); region is a polygon over plaza + yard; pipeline on the
  3.5 m grid with 90° turns (3 straight → elbow 180° → 2 straight 90° → valve).
- Lantern Hill: `crypt_entrance_01` set into the tier II south contour, tier-I notch behind it (`flatten` −3.5), tier II
  ramp moved west, main road ends at the door; entrance lights `spirit_cyan` #78d9e4 instead of #00ffff.
- Pitchwood: relief hills and seep glades restored. Comments in recipes and `world.jsonc` translated to English.
- i18n scaffold parked on twilka branch `i18n-scaffold`. Known warning: Lantern Hill biome spawns 1 of 3.

## Iteration 3c step 2 — Tarwell (2026-12-20)

twilka `world-tier1` `46b4ed8`:
- Tarwell recipe: 4 m palisade ring (x −24…52, z 12…64, 54 pieces ≈ 16k tris) with the north gate on the main road
  between two `bld_tower_01` (leaves open inward, torches, light); a +3.5 m outcrop (x 25…66, z −4…14, jag 0) closes the
  NE side with `cave_entrance_oldbore_01` at (42, 14) facing the well yard, notch `flatten` −3.5 behind it, mine track
  (3 × `prop_rail_straight_01`) + `prop_minecart_01`. Tavern `bld_tavern_L_01` west of the plaza, house rows north and
  south, well, sheds; terrace `flatten` over the ring (cuts the edge hill at 40, 50). Altar moved to (−6, 50).
- Old Bore has no interactable (no dungeon in the game). `decal_tar_stain_*` not placed: the builder has no decal step.
- Builder: `place` takes `solid` and `radius` overrides (gate frame walk-through; gate towers r 2.3 → ~2.5 m lane).
- `world_export.py`: radius rule `reach` for `bld_palisade`/`bld_fence` (catalog radius 1.45 left 0.2 m gaps between
  modules in the walk grid). Edge skeleton moved outside the walls (8, 7).
- New warning: 15% of walkable area unreachable (ground outside the ring east/south and the outcrop top).

## Iteration 3c step 3 — Pitchwood (2026-12-20)

twilka `world-tier1` `ae8c7d1`:
- Company derrick yard at (19, −42) west of the east trail: `prop_derrick_01`, `prop_oil_rig_03`, barrels, pipe stub
  (straight → support → burst) leaking into a seep pocket; a second derrick on the ridge hill (44, −70) as a silhouette.
  `prop_seep_pocket_L_01` in both seep glades.
- Loggers' camp at (−32, −48) by the west trail: campfire checkpoint `p_loggers_fire` + light, two tents, shed, log pile,
  cart, crate, sack, stumps.
- Tallymen post at the main road fork (−22, −8): tent, trophy rack, banner, signpost.
- Stillpond: `prop_derrick_sunk_01` in the shallows (−52, −26), jetty (deck + piles) on the east shore, beached boat,
  reeds. Builder: `place.float` puts the pivot on the water surface.
- Not done: Likho's hut (no model), ravines with streams (water shader deferred).

## Iteration 3c step 3a (part 1) — Tiled export (2026-12-20)

twilka `world-tier1` `3aca20e`: `npm run world -- tiled [--ppm 8]` → `world/tiled/world.tmj` + `full.png` (image layer).
8 px/m, 3.5 m grid; group per recipe with `terrain` (region, cliff, flatten, water, path, ramp, hill, clearing, scatter
areas) and `objects` (points) sublayers; step fields as properties, `step` = recipe index, id = (group+1)·1000 + step;
`notes` layer kept across re-exports. Verified with Tiled 1.12.2 headless (`--export-map`, `tmxrasterizer`).

## Iteration 3c step 3a (part 2) — Tiled import (2026-12-20)

twilka `world-tier1` `8984a50`: `npm run world -- tiled-import [--dry] [--force]` — matches objects by id
((group+1)·1000 + step), patches only changed steps in the `.jsonc` (span-aware parser, comments kept), handles moves,
reshapes, property edits, deletions (incl. the tail comma), additions by object class, drags between region groups;
recipe hash guard; runs checks, re-exports the map, prints `notes`. Tested on a map saved by Tiled 1.12.2.

## Iteration 3c step 4 — Lantern Hill (2026-12-20)

twilka `world-tier1` `5c67d52`: three shallow terraces each side of the road (`flatten` 0 / +0.7 / +1.4 m) with broken
`ruin_wall_03` retaining walls; 79 graves in south-facing rows + 23 `prop_grave_lantern_01` (seeded script, placed one
by one), two fire_orange glow lights; chapel ruins on the tier II summit (column portal, nave walls, shrine + candles,
rubble, `prop_bell_spire_01`); grave walks (dirt) on the lower terrace, the west one up the tier II ramp to the chapel.
Biome spawns 3/3 (they need a path within 2.5 m). The Ossuary entrance and its notch were already in place.
PR `world-tier1` → `main` not opened: GitHub connector 403.

## Iteration 3c step 5 — The Ossuary, floor I (2026-12-20)

twilka branch `ossuary-floor1` `b6dda66`: the dungeon zone is now built by the world builder as an instance
`world/instances/ossuary_1` (64 × 96 m, 6 chunks): halls carved into 3.5 m rock — entrance (exit portal → Lantern Hill
`crypt_return`, checkpoint altar), torch corridor, column gallery with sarcophagi and an east niche, bend, round hall of
the Bone Lord (shrine, candles, spirit_cyan lights, camera region); legacy spawns kept (no respawn, boss L10).
New game biome `catacomb` (style.json values: sky #0b0a10, fog #120e18 14–34 m). Builder: `--world <id>`, `build --all`
(npm run build), index `defaultBiome`. Server `OpenWorld` per zone (`zones.json` → `world`), client `worldClient.init(id)`.
Verified: server smoke test (spawns, portal target, path entrance → boss), vite serves `/worlds/ossuary_1`.
Not yet played in the running game.

## Iteration 3c step 5 fixes + step 6a — decals (2026-12-20)

twilka `ossuary-floor1`:
- `3abdcfb`: hero stuck after death (Ossuary checkpoint was inside the altar) — `NavGrid.nearestWalkable`, server
  `nearestFree` for join/respawn/checkpoints, `NavGrid.move` lets a unit slide out of an obstacle (not deeper); dungeon
  daylight — biome ambience `sunColor` + `hemi` drive key and bounce lights, catacomb uses style.json lighting.
- `478d910` step 6a: `world_export.py -- decals` (13 decals, 256² RGBA alpha-weighted, `decals.jsonc`), copied by
  `build_assets.py --env`; recipe steps `decal`/`decals`; client `Decals.tsx` (per-chunk merged terrain-following meshes,
  vegetation tint for leaves). Placed tar stains, roots, leaves, cracks, ooze (74 in the world, 15 in the Ossuary).
  Interactables `"body": false`; crypt_approach own ground list + Lantern Hill region past the world edge (≤ 7 materials
  per chunk there).

- twilka `0adb4ab` (branch `cliffs-v2`) step 6b: modular v2 cliffs in the world builder. `packages/world/src/cliffs.ts`
  ports `layout()` (corners/joints/walls stretched along X, ramp sides, scree on ~⅓ of walls); contour gets ramp notches
  (ramp cut to its outer part: 2 m flat, then linear), entrance `openings` (8 m) and open edges on world bounds. Terrain
  step +0.6…+1.8 m behind the contour; nav blocked within ~1 m of the wall line; decor keeps off. Doodad `sx` in shared
  type and client instancing. Switched: Tarwell outcrop (Old Bore opening), Pitchwood outcrop, Lantern Hill I/II
  (crypt opening); 98 walls, 16 corners/joints, 4 ramp sides, 42 scree. Lantern polygons simplified at ramps, tier II
  widened 2 m west, `grave_walk_west_lower` keeps the west of tier I reachable. Checked numerically: every wall faces
  out with a 3.5 m drop, ramps walkable.

- Model textures fix (twilka `e8ac63c`, branch `textures-fx`): the game ignored material `extras.tiling` /
  `extras.triplanar`, so ~340 materials (stone, planks, bark, slate, cliffs, ice, snow) were flat colour.
  `world_export.py -- modeltex` → 11 detail maps 256² (linear albedo / per-channel mean × 0.5) + `modeltex.jsonc`
  (tile_m); `build_assets.py --env` keeps UVs on tiling materials, copies `modeltex/`, writes `tile_m` into extras;
  client `toLambert`: tiling → UV map ×2, triplanar → world-space shader patch (instancing-aware). Average colour =
  baseColorFactor, as in the approved Blender previews.
- twilka `16afec9` step 6c: `decals.jsonc` emissive (scorch fire_orange 0.6, ooze_01 ooze_violet 1.5, ooze_02 3.0;
  grey masks `<id>_emissive.png`), client emissiveMap; biome `decals` rules (forest leaves + roots, cursed_forest tar,
  crypt_approach leaves + cracks, catacomb cracks + ooze on hall floors): 86 in the world, 15 in the Ossuary; recipe
  scatters they replace removed. Particle behaviours were already in `BiomeParticles.tsx`.

- Step 6d (twilka branch `ground-hud-i18n`): `2682c89` (assets) terrain height-blend — `world_export.py -- ground` writes
  `<id>_h.png` (ORM.B); client packs it into the ground array alpha, splat shader a = w + 0.6·h,
  w' = max(a − max(a) + 0.25, 0). `09a6be3` i18n: scaffold merged, en/ru locales by area, Telegram language_code
  detection, EN/RU switch on the start screen, interactable names/actions English in recipes + localised by id/slug,
  `ToastMsg.key/params` for server toasts. `0a40bcf` + assets `efaa609`: rendered form portraits
  (`tools/blender/portraits.py`, 5 KayKit models, Idle_A, warm key/cold rim, `previews/ui_portraits.png`), HUD uses
  them over the form gradient with the SVG bust as fallback. Left for 6e: Ritual window strings, shared reasons,
  content names.

## 2026-12-20 — UI fixes + step 6e (twilka branch `ritual-ui-i18n`)

- Interact button: 52 px square stone button (object icon, pulsing gold rim, glint) with a ≤2-line action caption
  under it, right-aligned; object name moved to aria-label/title. About a third of the old card.
- Ritual window: form tabs wrap two per row with ellipsis (was a hidden horizontal scroll); pool filter chips wrap,
  empty groups hidden. Checked with headless Chrome (puppeteer-core + Chrome flatpak) at 360/390 px, en/ru, 4 forms.
- i18n 6e: `ritual.*` (~130 keys, ru plurals), `reason.*` templates for every `res.reason` in shared/server with
  `reasonText()` matching (params captured, names translated), `cn()` content names by English name
  (`locales/content.ru.json`, 190 names). Descriptions stay English → 6f.

## 2026-12-20 — Step 7 checks, sight, 6f, step 8 runtime, asset fixes (twilka branch `frame-checks`)

- Checks: `validate.py raw` 0 errors (small-prop warnings gone after the budget change below); `style_check.py
  textures raw` 156 png, 0 errors. Frames from the game (`twilka/tools/shots`, headless Chrome): village median L*
  45 → 24.5, cursed_forest 37 → 18, crypt_approach 35 → 21 by `biomes.jsonc` ambience; lakeside already in range;
  forest 9 vs 20 (canopy, logged in TODO 7).
- Rerun of all 55 generators: 52 exit 0 (fx_sim > 4 min timeout; preview_category/sheet need args). Byte diffs:
  rocks — same triangles in another order (exporter); portraits — pixel-identical, PNG bytes differ; `trail.json`
  gained the missing `ground_dirt_road` entry (kept). Everything else byte-identical.
- Asset fixes: `bld.poly_dir` uses Newell's normal (concave first corner flipped faces): 10–13 triangles fixed in
  `prop_oil_rig_02` (puddle), `bld_still_ruin_01`, `cave_entrance_sluice_01`, `cave_entrance_undercroft_01`;
  `rotation_mode` in old preview scenes (castle, green forest, frozen shore, fx) and their previews re-rendered;
  budgets: prop/ruin floor 60, cliff 150, `bld_house_M` 1200 (CLAUDE.md, ASSETS.md); `fx_ooze_drip` bigger and
  lighter; `fx_shadow_wisp_pack` thinner source, less turbulence.
- Game (twilka): see-through circle + line-of-sight shadows + server-side mob visibility (`docs/SIGHT.md`); 6f
  descriptions; per-instance frustum culling and a pool of 4 point lights (tris 338–647k → 99–213k, calls ≤ 90).

## Iteration 5 — first character, own rig (2026-12-20)
- `tools/blender/lib/rig.py`: our humanoid rig `blackwick_humanoid_v1` (no third-party skeleton): bone table →
  armature, distance skinning (thickness-scaled, side/head limits), poses in armature space (`e`, `aim`, `w`,
  `pt`, `loc`), clip keying, `export_character` (skinned glb with every action + `<id>.json`).
- `tools/blender/char_miner.py` → `raw/char/char_hero_miner_01.glb` (6068 tris, WC3-like proportions: big chest,
  shoulders, forearms and fists, short legs in heavy boots, beard, leather cap, open vest, rolled sleeves, hero
  accent on the neckerchief only, grime in COLOR_0) + `item_lantern_01` (spirit_cyan glow), `item_oil_jar_01`
  (tar drips, rope), `item_pickaxe_01`. Clips (30 fps, in place): idle, walk, run, attack_lantern (hit 11),
  attack_pickaxe (hit 16), throw (release 13), hit, death. Byte-stable reruns.
- `tools/blender/preview_char.py`: clip contact sheets from the exported glb with items on the handslots →
  `previews/char_hero_miner_01_{neutral,enchanted_glade,forest_autumn,three}.png`.
- `validate.py`: skinned characters (`budgets.char.skinned`: joints may carry transforms, skin + handslots, clips
  in glb = json, events in range) and held items (`budgets.item.pivot = grip`). Budgets `char`, `item` in style.json.
- Look rejected by the user → `tools/blender/char_model_miner.py` + `lib/sdf.py`: the miner as an SDF sculpt in
  T-pose (15 parts: head with brows/nose/eye sockets/ears, beard with strands, cap with brim, shirt with folds,
  rolled sleeves and laced V, open vest over the shoulders, bare forearms, five-finger hands, wrist wraps, baggy
  trousers bunched over heavy boots with soles and heels, belt with buckle and pouches, layered shoulder pad with
  rivets, neckerchief). Meshed at 2–5 mm through OpenVDB, decimated to 6987 tris (symmetric), smart-UV, Cycles
  bake high → low: painted albedo (base × noise × AO × top light × cavity/edge wear × dirt) and OpenGL normal,
  1024². `raw/char/char_model_miner_01.glb`, `previews/char_model_miner_01.png`. Budget `char_model` in style.json.
