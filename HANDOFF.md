# Передача между сессиями

Новая сессия: «git pull, прочитай CLAUDE.md, HANDOFF.md и PROGRESS.md, продолжаем».
Правило: после каждого шага — коммит и push в main.

## Состояние на 2026-12-19
Итерация 2 (P1) начата, план — в конце PROGRESS.md. Готовы шаг 1 (текстуры земли P1, 7 наборов +
маска трещин льда), шаг 2 (следы и приминание, `docs/DEFORM.md`), шаг 3 (модели осеннего биома,
сцена берега `previews/shore_scene_*.png`) и шаг 4 (зелёный лес: дубы, цветы, клевер, кувшинки,
корни, блоки уступов; сцена `previews/forest_scene_*.png`) и шаг 5 (замок: стены-модули 8 м,
башни, донжон; сцена `previews/castle_scene_*.png`) и шаг 6 (VFX и декали P1 — AAA-пайплайн,
`docs/VFX.md`: фаербол-эталон одобрен, остальные эффекты по нему; листы `previews/fx/*.png`).
**Мир Blackwick (2026-12-19):** карта и регионы — `docs/WORLD_MAP.md`, облик биомов и минимум
новых ассетов — `docs/BIOMES.md`, задачи — раздел «Итерация 3б» в `TODO.md`. Главная дыра визуала —
мотив смолы (трубы, вышки, смоляные карманы): без него мир выглядит обычным фэнтези.
**Очередь работ — `TODO.md`** (план от 2026-12-19): итерация 3 = наши ассеты в мире вместо KayKit
(биомы под имена игры, 17 материалов земли, замена декора, каталог и наборы, утёсы 3.5 м, входы в пещеры,
тучки бабочек/стрекоз/светлячков, подключение в twilka), итерация 4 = P2 окружения, 5 = персонажи.
Итерация 3, шаг 0 сделан: ключи биомов = id игры (`deep_forest`→`forest`, `storm_forest`→`cursed_forest`
(Pitchwood), `autumn_frost`→`forest_autumn`, LUT `autumn_frost`→`frost`), новые `meadow` и `lakeside`.
Рефы мира — `docs/refs/biomes/`, замер рефа — `style_check.py -- ref <jpg>`.
Шаг 1 сделан: `export/world/materials.jsonc` (`tools/world_export.py -- materials`, перезапуск после правок raw/ground),
превью `preview_world_ground.py` (рецепт height-blend для шейдера игры).
Шаг 2 сделан: замены KayKit — таблица в PROGRESS.md; новые veg_oak_S_01, veg_tree_dead_M/L_01 (`veg_tree_dead.py`),
veg_bush_flower_01/02, prop_banner_01/02, prop_candles_01/02, ruin_rubble_01/02, ruin_altar_01.
Шаг 3 сделан: `world_export.py -- catalog|sets` → export/world/catalog.jsonc (146) и sets.jsonc (22, id игры + новые);
превью `preview_world_decor.py` (нужен кэш preview_world_ground.py). Ельник ≈236 тыс. tris на чанк.
Шаг 4 сделан: утёсы v2 `cliffs_v2.py` (27 модулей, M 3.5 / L 7 м), раскладка `layout()` в preview_cliffs.py,
правила — docs/CLIFFS.md. Старые cliff_module_* устарели.
Шаг 7 влит в twilka main (PR #6, 2026-12-20), хвосты — в TODO.md → шаг 7.
**Итерация 3б, шаг Б1 сделан (2026-12-20):** 9 биомов карты в style.json (quarry, city, undercity, ash_heath, seep_marsh,
salt_coast, tar_lake, glacier, catacomb), 7 новых LUT (общий LUT строит первый биом с этим id; `COLOR_ONLY` в lut.py —
без тоновой кривой), лист `previews/biomes_world.png`. Цвета воды биомов — `water.py -- --meta`.
**Шаг Б2 сделан (2026-12-20):** `props_tar.py` — 17 моделей мотива смолы (трубы-модули 3.5 м с pivot в центре клетки,
вышки ×3, смоляные карманы, фонарь на могилу, штабель бочек, кран, вагонетка, рельсы), `decal_tar_stain` ×3,
наборы oil_field / tar_seeps / derrick_ruins / quarry_works / lantern_graves, сцены `preview_tar_scenes.py`.
Плоские лужи — `flat_up` (по площади), не `poly_dir`: у вогнутой лужи poly_dir переворачивает грань.
В превью-сценах при повороте импортированных glb ставить `rotation_mode = "XYZ"`.
Следующий — Б3 (ярус II).
Шаг 6 сделан: частицы биомов `raw/fx/effects/biome_*` (рой, мигание, взмах), docs/VFX.md → «Частицы биомов».
Шаг 5 сделан: входы в данжи `caves.py` (9, по стилю каждого данжа), docs/CAVES.md, raw/cave/cave_entrances.json.
Шаг 7 — добыча жижи (`props_oil.py`: вышка, качалка, хранилище). **Итерация 2 (P1 окружения) закрыта.**
Дальше по docs/ASSETS.md — только P2 (светящиеся грибы и мох, волшебное дерево, лианы, ручейная
каустика, `fx_dust_mote`) и персонажи/мобы (нужен отдельный запрос). Главный открытый пункт — сборка
в игре: шейдер воды, деформация, система частиц эффектов.
- Эффекты: `fx_sim.py` (флипбуки из симуляции, ~10 мин все) → `vfx_cine.py`/`vfx_p1.py` (слои) →
  `raw/fx/effects/<id>.json` → `preview_fx.py -- <id>` (листы; `--mp4` — ролик, пользователю не нужен).
  В игре повторить `lib/fx.py` и рецепты шейдеров из docs/VFX.md; искажение — пост-эффект, в превью нет.
- Стены замка: модуль 8 м, снаружи −Y; поворот +90° — снаружи +X, 180° — +Y. Башни ставятся на
  точки сетки поверх стыков (перекрытие кладки прячет шов). Расстановка — `preview_castle.py`.
- Листвы теперь два атласа: `veg_foliage_atlas` и `veg_flora_atlas` (дуб, клевер, цветы) — в игре
  два материала листвы. Цветы: белые лепестки × baseColorFactor, tint биома на них не действует.
- Превью-листы снимаются издалека; масштаб мелочи (цветы) проверять на крупном кадре ~12 м
  (`forest_closeup_*.png`) — это ширина кадра игровой камеры.
- Льдины и прибрежные камни (`raw/ice`, `rock_shore_*`) — pivot на уровне воды, не на основании
  (`budgets.*.waterline`, docs/ASSETS.md). Сугробы (`raw/snow`) ставить на снег по сплату.
- `rock.canonical_order(bm)` — звать после `chunk_bmesh` в новых генераторах, иначе порядок граней
  иногда плавает между запусками. Старые генераторы (rocks, cliffs, ruins, props) не трогал.
- Лёд озера в сцене — `ground_ice_cracked` тайлом ~10 м + пятна `ground_frost` по шуму: так же в игре.
- Деформация: в игре не собрана. Порядок — чек-лист в конце docs/DEFORM.md.
- Новая приминаемая растительность (камыш, цветы, клевер) — с `veg.bend_weights`, иначе validate упадёт.
- `export.py` теперь пишет атрибуты с «_» (`export_attributes`); остальные glb не пересобирались,
  при пересборке они не меняются (у них нет таких атрибутов).
- Превью с листвой, кроме veg и deform (village, water и др.), рисовались до `bend_foliage_material`:
  при пересборке трава и папоротники в них станут светлее.

## Итерация 1 (2026-12-18)
Итерация 1 (P0 окружения, шаги 0–8) закрыта, все пункты PROGRESS.md отмечены.
`python3 tools/validate.py raw` и `style_check.py -- textures raw` — 0 ошибок.

Последнее (шаг 8):
- вода `tools/blender/water.py` → `raw/water/` (FFT-рябь, пена, каустика, дождь, водопады S/M/L);
  превью `tools/blender/preview_water.py` (+ `-- --anim village`, `-- --biomes ...`);
  шейдер превью — `lib/style.py` (`water_material`, `waterfall_material`, `flipbook_material`,
  `splat_material`); рецепт для игры — `docs/WATER.md`, числа — `raw/water/water.json`;
- декали `decals.py` → `raw/decal/`, VFX `vfx.py` → `raw/fx/`, LUT `lut.py` → `raw/lut/`;
- листы текстур `preview_sheet.py -- --all`; общий 2D-код `lib/img.py`.

## Отложено / открыто
- Шейдер воды в игре (репо twilka) не собран и на телефоне не проверен — главный следующий шаг.
- LUT подогнаны по тестовой сцене: медиана L = цель, p95 ниже (на рефах лёд/свечение).
  Перепроверить на скриншотах игры: `style_check.py -- frame shot.png --biome X`, при нужде `lut.py`.
- Глубина воды в превью запечена в сетку; в игре — буфер глубины (см. docs/WATER.md).
- VFX и декали P1 сделаны в итерации 2 (шаг 6). Система частиц и шейдеры эффектов в игре не собраны.
- Мелочи: часть пропов/рун/надгробий легче минимального бюджета (только warn);
  bld_house_M_02 1539 tris (warn < 2000); цвет обрыва — серый скан, можно сменить.
- Живой Blender (MCP) упал при сборке сцены — перезапустить для интерактивных проверок.
