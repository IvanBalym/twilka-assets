# PROGRESS — итерация 1

Объём итерации 1: окружение **P0** из `docs/ASSETS.md`, в порядке «Порядок сбора».
Персонажи, риги и анимации — вне скоупа (CLAUDE.md).
После каждого шага — коммит и push в `main`.

## Шаг 0. Инфраструктура стиля
- [x] `lib/style.py`: превью-сцена с полусферическим светом (небо/земля), туманом по глубине
      (композитор, FogExp как в игре, плотность приведена к игровой дистанции 22 м) и rim-светом
- [x] смоук-тест `previews/_style_test_*.png`
- [x] `.gitignore` для `__pycache__`

## Шаг 1. Текстуры земли P0 (CC0: Poly Haven / ambientCG → приведение к style.json)
- [ ] инструмент: скачивание + сборка albedo / normal (OpenGL) / ORM (B = height), 1024², `LICENSE.txt`
- [ ] `ground_mud_wet`
- [ ] `ground_pebbles`
- [ ] `ground_forest_floor`
- [ ] `ground_moss`
- [ ] `ground_grass_short`
- [ ] `ground_dirt_path`
- [ ] `ground_cobble`
- [ ] `ground_crypt_tiles`
- [ ] `rock_cliff_01`
- [ ] `style_check.py textures raw/ground` без FAIL, превью-лист

## Шаг 2. HDRI P0 (3 шт., 1–2K)
- [ ] ночь пасмурная, сумерки, лес днём

## Шаг 3. Общий экспорт и валидатор
- [ ] `tools/blender/lib/export.py` (apply transforms, pivot, Y-up, LOD0/LOD1, glb)
- [ ] `tools/validate.py`

## Шаг 4. Растительность P0
- [ ] `veg_spruce` ×4 (S, M, L, XL)
- [ ] `veg_spruce_dead` ×2
- [ ] `veg_bush` ×4
- [ ] `veg_fern` ×3
- [ ] `veg_grass_clump` ×4
- [ ] атлас карточек листвы

## Шаг 5. Камни P0
- [ ] `rock_boulder` ×6
- [ ] `rock_pebbles` (атлас + 4 меша)
- [ ] `cliff_module` ×8

## Шаг 6. Деревня P0
- [ ] стены, башня, ворота, дома ×3, забор, мост
- [ ] факелы, фонарь, бочка, ящик, мешок, телега, колодец, указатель, скамья, костёр

## Шаг 7. Руины и склеп P0
- [ ] `ruin_column` ×4, `ruin_wall` ×3, `crypt_entrance`, `grave_stone` ×4, `prop_chest`

## Шаг 8. Вода, декали, VFX, LUT (P0)
- [ ] вода: `water_normal_01/02`, `water_foam`, `water_ripple_flipbook`
- [ ] декали: `decal_puddle` ×3, `decal_leaves_scatter`
- [ ] VFX P0 (13 текстур)
- [ ] LUT: `storm_night`, `forest_green`, `autumn_frost`
