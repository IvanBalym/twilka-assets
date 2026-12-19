# TODO — план дальше

Итерации 1 (P0) и 2 (P1 окружения) закрыты, см. `PROGRESS.md`. Сделанный пункт переносить в `PROGRESS.md`.
Источники плана: карта мира основного репо (`twilka/docs/WORLD_EDITOR.md`, `twilka/world/*.jsonc`,
`world/previews/REPORT.md`) и решения пользователя от 2026-12-19.

## Решения пользователя (2026-12-19)
- **KayKit в окружении больше не используем.** Весь декор мира (22 модели `catalog.jsonc`) и все
  13 процедурных материалов земли заменяем нашими. Чего нет — делаем. Персонажи и оружие KayKit
  остаются до итерации персонажей: это отдельный скоуп.
- **Утёсы:** нужны модули под шаг мира 3.5 м, удобные для конструктора.
- **Бюджет деревьев** (окно 2×2 чанка ≈ 288 тыс. треугольников при лимите 250 тыс.) пока не трогаем.
- **Частицы биомов:** светлячки, бабочки, стрекозы, только спрайты, летают «тучками».
- **Биомы:** свести имена с игрой, у каждой локации карты свой биом.
- **Вход в пещеру:** у каждой пещеры свой, нужно семейство разных входов.
- **Каталог и наборы** (`catalog.jsonc`, `sets.jsonc`) для наших моделей описываем мы.

---

## Итерация 3 — наши ассеты в мире (вместо KayKit)

Граница репо: здесь делаем ассеты и готовые к копированию описания для мира в `export/world/`.
Правки в репо `twilka` (сборщик, jsonc мира) идут отдельным шагом 7, перед ним спросить «да».

### Шаг 0. Биомы: одни имена с игрой
Ключ в `style.json → biomes` = id биома игры. Старые ключи переименовываем, а рефы остаются при своих.

| Локация карты (регион) | Биом игры | Вид (`style.json`) | Откуда |
|---|---|---|---|
| Деревня выживших | `village` | `village` | реф village_overview, как есть |
| (родитель деревни) | `meadow` | `meadow`, новый | от `village`, но днём: светлее, тёплое солнце |
| Опушка ельника | `forest` | `forest` ← `deep_forest` | реф deep_forest |
| Проклятый лес | `cursed_forest` | `cursed_forest` ← `enchanted_glade` | реф enchanted_glade: бирюза, светлячки, туман |
| Берег озера (в проклятом лесу) | `lakeside` | `lakeside`, новый | от `forest`, вода и бирюза от enchanted_glade |
| Подход к склепу | `crypt_approach` | `crypt_approach` | как есть |
| `wild` (абстрактный) | — | — | вида нет, только наследование |

- Сезонные и погодные варианты, на будущее (этап 7 мира): `autumn_frost` → `forest_autumn`,
  `storm_forest` → `forest_storm` (ливень поверх биома). `neutral` остаётся для проверок.
- [ ] переименовать ключи в `style.json`, LUT (`raw/lut/`) и `lib/style.py`; поправить вызовы `preview_scene(...)`
- [ ] биомы с рефами для превью: `cursed_forest` и `forest_autumn`. Поправить шаг 5 в CLAUDE.md
- [ ] предложение пользователю: `cursed_forest` = вид enchanted_glade. Если нужен более мрачный, то от `forest_storm`

### Шаг 1. Земля: 17 материалов игры → наши текстуры
13 материалов игры и 4 новых (`snow`, `frost`, `ice`, `cobble`). Результат — `export/world/materials.jsonc`:
поле `texture` (albedo/normal/orm), `tint`, размер тайла в метрах, `priority`, `footstep`.

| Материал игры | Набор | Примечание |
|---|---|---|
| grass_lush / grass_dark | `ground_grass_short` | два tint |
| grass_dead | `ground_grass_dry` | |
| moss | `ground_moss` | |
| leaves (опавшая хвоя) | `ground_forest_floor` | осенью `ground_leaves_autumn` |
| dirt | `ground_dirt_path` | |
| dirt_road | **`ground_dirt_road`**, новый | колея и утоптанная середина, чтобы дорога не повторяла тропу |
| mud | `ground_mud_wet` | |
| sand | `ground_sand_shore` | |
| gravel | `ground_pebbles` | |
| rock | `rock_cliff_01` | сначала сменить на тёплый (отложенная доводка) |
| rock_dark | `rock_cliff_01` + tint | если с tint грязно, отдельный **`rock_cliff_dark`** (базальт склепа) |
| crypt_tiles | `ground_crypt_tiles` | |
| *snow, frost, ice, cobble* | `ground_snow`, `ground_frost`, `ground_ice_cracked`, `ground_cobble` | новые материалы игры; `cobble` — площадь деревни |

- [ ] `ground_dirt_road`; тёплый `rock_cliff_01`; при нужде `rock_cliff_dark`
- [ ] сплат-превью: 8 материалов в одном чанке рядом, переходы по height из ORM (`preview_sheet.py`)
- [ ] `export/world/materials.jsonc`, генерирует скрипт, а не рука

### Шаг 2. Декор: замена каждой модели KayKit
| KayKit (catalog) | Наше | Новое? |
|---|---|---|
| `spruce` (OBJ) | `veg_spruce_S/M/L/XL_01` | — |
| Tree_1/2/4_A (лиственные) | `veg_oak_M_01`, `veg_oak_L_01/02` | **`veg_oak_S_01`** — молодой дуб для луга |
| Tree_Bare_1/2_A | `veg_spruce_dead_M/L_01` | **`veg_tree_dead_M/L_01`** — сухое лиственное, корявое (проклятый лес) |
| Bush_1_A, Bush_2_C (цветущие) | `veg_bush_*` + `veg_flower_*` | **`veg_bush_flower_01/02`** — куст с цветами |
| Bush_2_A, Bush_4_A | `veg_bush_S/M/L` | — |
| Grass_1/2_A | `veg_grass_clump_01..04` | — |
| Rock_1_A / 2_B / 3_C | `rock_boulder_S/M/L`, `rock_pebbles_*` | — |
| rubble_large | `ruin_wall_*` | **`ruin_rubble_01/02`** — груда обломков, если `ruin_wall` не подходит |
| pillar | `ruin_column_01..04` | — |
| barrel_large / small | `prop_barrel_01/02` | — |
| crates_stacked | `prop_crate_01/02` | — |
| banner_red | — | **`prop_banner_01/02`** — знамя на шесте и настенное, ткань с tint |
| candle_lit | — | **`prop_candles_01/02`** — свечи на камне и одна свеча, emissive |

Ещё заменяем то, что игра рисует не из каталога:
- коробки `building` в деревне → `bld_house_*`, `bld_tavern_L_01`, `bld_shed_*` (нужно поле `model` у шага `building`);
- интерактивы: костёр → `prop_campfire_01`, торговец → `bld_market_stall_01`, сундук → `prop_chest_01`,
  дверь склепа → `crypt_entrance_01`; **`ruin_altar_01`** — Алтарь Отражений, новый (или `ruin_shrine_01`, если подходит).
- [ ] новые модели из таблицы (бюджеты по `docs/ASSETS.md`, LOD у деревьев), превью, validate, style_check

### Шаг 3. Каталог и наборы
- [ ] `tools/world_catalog.py` (обычный python): читает glb из `raw/` и пишет `export/world/catalog.jsonc`.
      Треугольники LOD0/LOD1, `radius` по основанию, высота, `solid`, `tags`, `scale`, `align` (slope для камней),
      `color` для превью карты. Ручные поля (теги, scale, solid) — из таблицы в самом скрипте.
- [ ] `export/world/sets.jsonc`: **те же id наборов**, что в игре (spruce_wall, spruce_deep, leafy_trees, dead_trees,
      path_bushes, flower_bushes, grass_tufts, rocks, cliff_edge_rocks, crypt_ruins, village_clutter), только с нашими
      моделями, поэтому `biomes.jsonc` менять не нужно. Новые наборы: `graves`, `ferns`, `forest_floor_clutter`
      (брёвна, пни, корни, грибы), `lakeside_reeds` (камыш, кувшинки), `shore_rocks`, `ice_floes`, `snowdrifts`, `oil_field`.
- [ ] сцена-проверка: по наборам и биому раскладка 32×32 м, как сделает мир → `previews/sets_<биом>.png`

### Шаг 4. Утёсы-конструктор под шаг 3.5 м
Сейчас модули 3 м и 5.5 м, мир — уровни по 3.5 м. Новый комплект `cliff_*` v2:
- высоты **3.5 м (×1)** и **7 м (×2)**; длина модуля 4 м, торцы с одинаковым профилем, поэтому любой стык без шва;
- состав: прямой ×3 варианта, угол внешний и внутренний (90° и 45°), торец, боковина пандуса, кромка-накладка
  сверху (рваный край, трава по шейдеру), осыпь у подножия, выступ;
- pivot — низ лицевой линии контура, снаружи −Y (как у стен замка); у прямых запас перекрытия 0.3 м,
  чтобы кривой контур мира собирался поворотом без щелей;
- материал `rock_cliff_01` (triplanar, тёплый) и `rock_cliff_mossy`, мох сверху шейдером;
- [ ] генератор, превью «кольцо утёса по кривому контуру с пандусом» в 3 биомах, `docs/CLIFFS.md` (правила расстановки
      для мира: шаг, углы, когда ставить 45°). Старые модули 3/5.5 м не удаляем, помечаем устаревшими в ASSETS.md

### Шаг 5. Входы в пещеры (разные)
Семейство `cave_entrance_*`, каждое врезается в утёс 3.5 м (некоторые — 7 м). Внутри темнота: плоскость-градиент в чёрное.
Метаданные: точка интерактива и радиус. LOD0/LOD1, бюджет как у постройки.
- [ ] `cave_entrance_grotto_01` — каменная арка-грот (лес)
- [ ] `cave_entrance_mine_01` — штольня с деревянной крепью, рельсы, фонарь (рядом с добычей жижи)
- [ ] `cave_entrance_roots_01` — нора в корнях и мхе (проклятый лес)
- [ ] `cave_entrance_ice_01` — ледяной грот с сосульками (осень/зима)
- [ ] `cave_entrance_cursed_01` — рунная арка со свечением ooze/arcane (вход в инстанс)
- `crypt_entrance_01` уже есть, это шестой вариант

### Шаг 6. Частицы биомов — тучки спрайтов
Все частицы — billboard-спрайты, без мешей. Тучка — это рой из 6–20 особей вокруг блуждающего центра.
Центров по биому мало, особи летают вокруг центра по шуму, поэтому видно отдельные «облачка», а не равномерную сыпь.
- [ ] `fx_butterfly` — атлас: 4 окраски × флипбук взмаха 4–6 кадров (белая основа + tint: окраски через цвет частицы)
- [ ] `fx_dragonfly` — атлас: тело + прозрачные крылья, 2–4 кадра, сине-зелёный отлив
- [ ] эмиттеры в `raw/fx/effects/` (формат `lib/fx.py`): `biome_fireflies` (`fx_firefly`, мигание, ночь/туман),
      `biome_butterflies` (днём над цветами, луг/деревня), `biome_dragonflies` (над водой, lakeside, низко, рывками),
      плюс `biome_ground_fog` (`fx_fog_noise`), `biome_embers` (`fx_ember`), `biome_chimney_smoke` (`fx_smoke_puff_pack`);
      поля тучи: число центров на 1000 м², особей в туче, радиус, скорость, высота, время суток
- [ ] листы `previews/fx/biome_*_<биом>.png`; validate проверяет эффекты

### Шаг 7. Подключение в игре (репо twilka, только после «да»)
- [ ] `tools/assets/build_assets.py`: читать `twilka-assets/raw/`, собирать окружение в glb по группам (veg, rock, props,
      cliff, bld), LOD0/LOD1, атласы листвы (два материала), текстуры земли; KayKit-декор убрать из `PROPS`
- [ ] заменить `world/catalog.jsonc`, `sets.jsonc`, `materials.jsonc` файлами из `export/world/`; `biomes.jsonc` — частицы
      и `cliffMaterial` по новым именам
- [ ] `npm run world -- build`, `validate`, `stats`; сравнить треугольники и draw calls с отчётом до замены
- [ ] скриншоты игры по биомам → `style_check.py -- frame shot.png --biome X`, при нужде `lut.py`

---

## Итерация 3б — мир Blackwick: биомы карты и мотив смолы
Источник: `docs/BIOMES.md` (облик биомов, раздел «Ассеты окружения»), карта — `docs/WORLD_MAP.md`.
Решения пользователя (2026-12-19): у каждого региона карты свой облик; новый биом — это запись в `style.json`
и LUT, а не новые модели; рефы пользователь делает сам в Nano Banana по промптам из BIOMES.md.

**Порядок с итерацией 3.** Шаг Б1 — сразу после шага 0 (те же правки `style.json`, имена уже новые).
Шаги Б2–Б3 — после шага 3 (каталог и наборы), до шага 7. Если пользователь скажет — раньше.
Связь регионов карты с биомами игры (`village` → Tarwell, `cursed_forest` → Pitchwood и т.д.) решает
основной репо; здесь id биомов = имена из таблицы ниже.

### Шаг Б1. Биомы карты в `style.json` и LUT
| Биом | Регион карты | Основа (после шага 0) | LUT |
|---|---|---|---|
| `quarry` | The Shelves | `village`, туман пыльный, листва `dead` | `village_dusk` |
| `city` | столица Blackwick | `village`, туман гуще, жёлто-серый | **`city_smog`**, новый |
| `undercity` | Underways | `crypt_approach` | `crypt` |
| `ash_heath` | The Scorch | `forest_autumn` теплее, дымный туман, листва `dead` | **`scorch`**, новый |
| `seep_marsh` | Sumpmire | `forest_storm` без ливня, туман гуще | **`marsh`**, новый |
| `salt_coast` | Drowned Coast | `forest_autumn` без инея, морской туман | `forest_storm` светлее |
| `tar_lake` | Pitch Lake, Mothercut | `village` теплее, марево | **`tar_lake`**, новый |
| `glacier` | Greyteeth Pass | `forest_autumn` ярче и холоднее | `forest_autumn` |
| `catacomb` | Deep Archive | `crypt_approach` | `crypt` |
Плюс LUT **`highcroft_noon`** для Highcroft Vale (биом `village` днём или `meadow` из шага 0).
- [ ] 9 записей в `style.json → biomes` (свет, туман, rim, tint листвы, вода, акценты — по BIOMES.md, «Свет», «Палитра»)
- [ ] 5 новых LUT через `lut.py`
- [ ] когда пользователь положит рефы в `docs/refs/biomes/<biome>_game.jpg` / `_mood.jpg` — снять `frame_target`
      (`style_check.py -- frame`) и подогнать LUT
- [ ] превью: одна тестовая сцена в каждом новом биоме → `previews/biomes_world.png`

### Шаг Б2. Минимум 1 — мотив смолы и ярус I (ID и основа — BIOMES.md, таблица «Минимум 1»)
- [ ] `prop_pipe` ×6 — модули трубы: прямая, колено, тройник, вентиль, опора, прорыв (iron + сажа, клёпка)
- [ ] `prop_derrick` ×3 — деревянная вышка с воротом и бадьёй; сломанная; утонувшая по пояс (от `prop_oil_rig_01`)
- [ ] `prop_seep_pocket` ×2 — смоляной карман: чёрная лужа с пузырями и кромкой (пресет `ooze`, `glow_ooze`)
- [ ] `decal_tar_stain` ×3 — потёки и пятна смолы на земле и стенах
- [ ] `prop_grave_lantern` (от `prop_lantern_01`), `prop_barrel_stack` (от `prop_barrel_01/02`)
- [ ] `ground_gravel` (CC0, ambientCG), `prop_crane`, `prop_minecart` + `prop_rail` ×2
- [ ] набор `oil_field` из шага 3 собрать уже из этих моделей
- [ ] сцены-превью Tarwell и Pitchwood в своих биомах → `previews/world_tarwell_*.png`, `world_pitchwood_*.png`
      (сравнить с рефами пользователя)

### Шаг Б3. Минимум 2 — ярус II (BIOMES.md, таблица «Минимум 2»)
- [ ] `bld_satyr_hollow` ×2, `bld_tent` ×2, `prop_trophy_rack`, `prop_chalice`
- [ ] `prop_husk_shell` ×2 (крупный), `prop_bell_spire` (от `bld_tower_01`), `bld_chapel_S`
- [ ] `ground_ash` (+ маска углей emissive), `veg_tree_charred` ×2 (от `veg_spruce_dead`), `bld_still_ruin` (от `prop_oil_rig_03`)

### Позже (ярусы III–IV, город) — список в BIOMES.md, «Позже»
Город, подземелья, The Hulk, `ground_tar_crust` и прочее — только по запросу пользователя.

---

## Итерация 4 — P2 окружения (`docs/ASSETS.md`)
- [ ] `ground_clover` — клевер, мелкая зелень (зелёный лес)
- [ ] `ground_glow_moss` — мох со светящимися точками, + emissive (волшебный)
- [ ] `veg_enchanted_tree` ×2 — бирюзовое дерево с лианами и светящимися каплями, LOD0/LOD1
- [ ] `veg_mushroom_glow` ×3 — большой, кластер, маленький
- [ ] `veg_vines_hanging` ×2 — свисающие лианы
- [ ] `fx_dust_mote` 64² — пылинки
- [ ] `water_caustics` — уже есть (`raw/water/water_caustics.png`), только отметить в ASSETS.md

## Итерация 5 — персонажи и мобы (нужно отдельное «да»: по CLAUDE.md вне скоупа без запроса)
Сначала решить вопрос рига: KayKit `rig_medium` или Mixamo-совместимый (ASSETS.md, раздел персонажей).
Анимации in-place, 30 fps, кадр удара помечен.
- [ ] P0: `hero_human_m/f`, гардероб героя, `weapon_*` 6–10, `entity_form_01`, `mob_skeleton_minion`,
      `mob_skeleton_mage`, `boss_satyr`
- [ ] P1: `mob_wraith` (есть `fx_wraith` и `fx_shadow_wisp_pack`), `mob_beast`, `mob_dark_knight`,
      `mob_horned_brute`, `spirit_wisp`, NPC деревни ×5
- [ ] P2: `mob_imp`
- [ ] общий набор анимаций гуманоида, ~26 клипов

---

## Отложено

### Сборка в игре (репо twilka)
- [ ] Шейдер воды по `docs/WATER.md` и проверка на телефоне; глубина — буфер глубины, а не запечённая сетка.
- [ ] Деформация: следы и приминание по чек-листу в конце `docs/DEFORM.md`.
- [ ] Система частиц по `lib/fx.py` и шейдеры эффектов по `docs/VFX.md`; bloom с порогом 1.0, ½ разрешения.
- [ ] Искажение воздуха (`fx_heat_normal`, `fx_shockwave_normal`) — пост-эффект, в превью его нет.
- [ ] LUT: перепроверить по скриншотам игры (`style_check.py -- frame shot.png --biome X`), при нужде `lut.py`.
- [ ] Два атласа листвы (`veg_foliage_atlas`, `veg_flora_atlas`) — учесть в сборщике.
- [ ] Лёд озера: `ground_ice_cracked` тайлом ~10 м + пятна `ground_frost` по шуму.
- [ ] `lakeside`: брызги на мелководье (`water_splash_flipbook`).

### Бюджет деревьев (пользователь: пока закрываем глаза)
- [ ] Окно 2×2 чанка ≈ 288 тыс. треугольников при лимите 250 тыс. Импостеры или билборды дальних деревьев
      (ель, дуб, мёртвые); бюджеты кадра: draw calls ≤ 120, точечный свет ≤ 4, материалов на чанк ≤ 8.
      Пересчитать после шага 7: у наших деревьев есть LOD1.

### Доводки ассетов
- [ ] `fx_ooze_drip` мелкий и тёмный — увеличить капли и лужу.
- [ ] `fx_shadow_wisp_pack` — вышел клубящийся дым, а не тонкие ленты; переснять с вытянутым источником.
- [ ] Ниже минимального бюджета (warn): `bld_house_M_02` 1539 из 2000; `prop_bench_01` 144,
      `cliff_module_low_01` 190 (уйдёт с утёсами v2), `ruin_column_04` 182, ещё несколько факелов, рун и надгробий.
      Добрать деталей или снизить порог у мелочи.
- [ ] Живой Blender (MCP) падал при сборке сцены — перезапустить для интерактивных проверок.
- [ ] Отзыв пользователя на эффекты шага 6 итерации 2 (ждём).

### Мир, этап 7
- [ ] Сезонные варианты биомов (снег и осень уже есть: `forest_autumn`), плавание.
