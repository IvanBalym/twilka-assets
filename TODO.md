# TODO — что дальше и что отложено

Итерации 1 (P0) и 2 (P1 окружения) закрыты, см. `PROGRESS.md`. Этот файл — очередь на будущее:
следующие шаги, отложенные мелочи и то, что вытекает из карты мира основного репо
(`twilka/docs/WORLD_EDITOR.md`, `twilka/world/`). Сделанный пункт переносить в `PROGRESS.md`.

## Следующие шаги

### Итерация 3 — P2 окружения (`docs/ASSETS.md`)
- [ ] `ground_clover` — клевер, мелкая зелень (зелёный лес)
- [ ] `ground_glow_moss` — мох со светящимися точками, + emissive (волшебный)
- [ ] `veg_enchanted_tree` ×2 — бирюзовое дерево с лианами и светящимися каплями, LOD0/LOD1
- [ ] `veg_mushroom_glow` ×3 — большой, кластер, маленький
- [ ] `veg_vines_hanging` ×2 — свисающие лианы
- [ ] `fx_dust_mote` 64² — пылинки
- [x] `water_caustics` — уже есть (`raw/water/water_caustics.png`), только отметить в ASSETS.md

### Итерация 4 — персонажи и мобы (нужно отдельное «да»: по CLAUDE.md вне скоупа без запроса)
Сначала решить вопрос рига: KayKit `rig_medium` или Mixamo-совместимый (ASSETS.md, раздел персонажей).
Анимации in-place, 30 fps, кадр удара помечен.
- [ ] P0: `hero_human_m/f`, гардероб героя, `weapon_*` 6–10, `entity_form_01`, `mob_skeleton_minion`,
      `mob_skeleton_mage`, `boss_satyr`
- [ ] P1: `mob_wraith` (есть `fx_wraith` и `fx_shadow_wisp_pack`), `mob_beast`, `mob_dark_knight`,
      `mob_horned_brute`, `spirit_wisp`, NPC деревни ×5
- [ ] P2: `mob_imp`
- [ ] общий набор анимаций гуманоида, ~26 клипов

## Из карты мира (WORLD_EDITOR.md) — что нужно ассетам
Игра пока берёт декор из KayKit (`world/catalog.jsonc`, 22 модели) и процедурную землю
(`world/materials.jsonc`, 13 материалов). Ассеты из `raw/` в мир ещё не подключены.
- [ ] **Утёсы.** Уровень в мире 3.5 м, а `cliff_module_straight` 3 м, `high` 5.5 м. Добавить модули
      под шаг 3.5 м (×1 и ×2 уровня) или перестроить: стену мир строит по произвольному контуру, а модульные
      куски там в этапе 7 «Расширение».
- [ ] **LOD и импостеры деревьев.** Окно 2×2 чанка даёт ~288 тыс. треугольников при бюджете 250 тыс.
      Нужны импостеры или билборды дальних деревьев (ель, дуб, мёртвые). Бюджеты кадра: draw calls ≤ 120,
      точечный свет ≤ 4, материалов на чанк ≤ 8.
- [ ] **Соответствие материалов земли.** Таблица `world/materials.jsonc → raw/ground/*` (поле `texture`):
      grass_lush/dark/dead, moss, leaves, dirt, dirt_road, mud, sand, gravel, rock, rock_dark, crypt_tiles.
      Черновик: grass_lush/dark → ground_grass_short (tint), grass_dead → ground_grass_dry, moss → ground_moss,
      leaves → ground_forest_floor / ground_leaves_autumn, dirt и dirt_road → ground_dirt_path,
      mud → ground_mud_wet, sand → ground_sand_shore, gravel → ground_pebbles, rock / rock_dark → rock_cliff_01
      (tint), crypt_tiles → ground_crypt_tiles. Наших snow, frost, ice, cobble в игре пока нет как материалов.
- [ ] **Каталог декора.** Описание наших glb для `world/catalog.jsonc`: радиус, solid, теги, треугольники,
      align. Наборы для `sets.jsonc`: стена елей, кусты у троп, камни у кромки утёса, кладбище, руины склепа.
- [ ] **Частицы биомов.** В `biomes.jsonc` используются butterflies, chimney_smoke, dragonflies, embers,
      fireflies, ground_fog. Есть `fx_firefly`, `fx_ember`, `fx_smoke_puff_pack`, `fx_fog_noise`. Нет бабочек
      и стрекоз (атлас крыльев) и описаний эмиттеров в формате `raw/fx/effects`.
- [ ] **Экотоны и биомы игры.** В игре биомы wild, meadow, village, forest, cursed_forest, crypt_approach,
      lakeside, а в `style.json` свои (autumn_frost, enchanted_glade, …). Свести имена; для `lakeside` нужны
      брызги на мелководье (есть `water_splash_flipbook`).
- [ ] **Маркеры.** Чекпоинт-алтарь (есть костёр `prop_campfire_01` и `ruin_shrine_01`), сундук (есть),
      вход в пещеру-инстанс — модели нет.
- [ ] Позже, по этапу 7 мира: сезонные варианты биомов (снег и осень уже есть), плавание.

## Сборка в игре (репо twilka)
- [ ] Шейдер воды по `docs/WATER.md` и проверка на телефоне; глубина — буфер глубины, а не запечённая сетка.
- [ ] Деформация: следы и приминание по чек-листу в конце `docs/DEFORM.md`.
- [ ] Система частиц по `lib/fx.py` и шейдеры эффектов по `docs/VFX.md`; bloom с порогом 1.0, ½ разрешения.
- [ ] Искажение воздуха (`fx_heat_normal`, `fx_shockwave_normal`) — пост-эффект, в превью его нет.
- [ ] LUT: перепроверить по скриншотам игры (`style_check.py -- frame shot.png --biome X`), при нужде `lut.py`.
- [ ] Два атласа листвы (`veg_foliage_atlas`, `veg_flora_atlas`) — учесть в сборщике.
- [ ] Лёд озера: `ground_ice_cracked` тайлом ~10 м + пятна `ground_frost` по шуму.

## Отложенные доводки ассетов
- [ ] `fx_ooze_drip` мелкий и тёмный — возможно, увеличить капли и лужу.
- [ ] `fx_shadow_wisp_pack` — клубящийся дым, а не тонкие ленты; переснять с вытянутым источником.
- [ ] Ниже минимального бюджета (warn): `bld_house_M_02` 1539 из 2000; `prop_bench_01` 144,
      `cliff_module_low_01` 190, `ruin_column_04` 182, ещё несколько факелов, рун и надгробий.
      Добрать деталей или снизить порог у мелочи.
- [ ] Цвет обрыва — серый скан `rock_cliff_01`; можно сменить на тёплый.
- [ ] Живой Blender (MCP) падал при сборке сцены — перезапустить для интерактивных проверок.
- [ ] Отзывы пользователя на эффекты шага 6 итерации 2 (ждём).
