# Передача между сессиями

Новая сессия: «git pull, прочитай CLAUDE.md, HANDOFF.md и PROGRESS.md, продолжаем».
Правило: после каждого шага — коммит и push в main.

## Состояние на 2026-12-19
Итерация 2 (P1) начата, план — в конце PROGRESS.md. Готовы шаг 1 (текстуры земли P1, 7 наборов +
маска трещин льда), шаг 2 (следы и приминание, `docs/DEFORM.md`), шаг 3 (модели осеннего биома,
сцена берега `previews/shore_scene_*.png`) и шаг 4 (зелёный лес: дубы, цветы, клевер, кувшинки,
корни, блоки уступов; сцена `previews/forest_scene_*.png`) и шаг 5 (замок: стены-модули 8 м,
башни, донжон; сцена `previews/castle_scene_*.png`). Следующий — шаг 6, VFX и декали P1.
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
- VFX P1 не сделаны: fx_lightning, fx_leaf_falling, fx_snowflake, fx_godray, fx_circle_portal,
  fx_vortex, fx_beam, fx_electric_arc, fx_shadow_wisp, fx_ghost_trail, fx_ooze_drip.
  Декали P1: decal_cracks, decal_roots, decal_blood_ooze. Вода P1/P2: ice_cracks_mask — сделана в итерации 2 (`ground_ice_cracked_cracks.png`).
- Замок на возвышении (P1, кроме ворот) — docs/ASSETS.md.
- Мелочи: часть пропов/рун/надгробий легче минимального бюджета (только warn);
  bld_house_M_02 1539 tris (warn < 2000); цвет обрыва — серый скан, можно сменить.
- Живой Blender (MCP) упал при сборке сцены — перезапустить для интерактивных проверок.
