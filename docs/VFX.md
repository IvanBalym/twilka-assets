# VFX: кинематографичные эффекты

Цель: эффекты уровня AAA, даже простые (фаербол), но в бюджете телефона (Telegram Mini App).
Детализацию дают **слои**, а не количество частиц: каждый эффект собирается из 8–15 простых слоёв,
каждый слой делает одну вещь хорошо. Пик живых частиц на эффект ≤ 256 (`style.json → emissive.fx_peak_particles`).

Эталон — `raw/fx/effects/fx_fireball.json`. Превью: `previews/fx/fx_fireball_*.mp4` и листы ключевых кадров.

## Пайплайн

| Шаг | Скрипт | Результат |
|---|---|---|
| Объёмная симуляция огня/дыма | `tools/blender/fx_sim.py` (`lib/fluid.py`) | `raw/fx/fx_*_pack.png`, `raw/fx/fx_flipbooks.json` |
| Процедурные слои | `tools/blender/vfx_cine.py` | `fx_ember`, `fx_flare`, `fx_shockwave(_normal)`, `fx_heat_normal`, `fx_trail_fire` |
| Текстуры P1 | `tools/blender/vfx_p1.py` | молнии, дуги, снег, листья, godray, круг портала, воронка, луч, шлейф призрака, капли жижи |
| Простые спрайты (итерация 1) | `tools/blender/vfx.py` | `fx_spark`, `fx_glow_dot`, `fx_smoke_soft`, `fx_dissolve_noise`, … |
| Декали | `tools/blender/decals.py` | `raw/decal/decal_scorch_01_{albedo,emissive}.png` |
| Описание эффекта | вручную, данные | `raw/fx/effects/<id>.json` |
| Поведение (эталон для игры) | `tools/blender/lib/fx.py` | чистый Python, без bpy |
| Превью | `tools/blender/preview_fx.py` | `previews/fx/<id>_{game,cine}.mp4`, `<id>_<cam>_<биом>.png` |

```bash
"$BLENDER" -b --python-exit-code 1 -P tools/blender/fx_sim.py            # ~8 мин, все флипбуки
"$BLENDER" -b --python-exit-code 1 -P tools/blender/vfx_cine.py
"$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_fx.py -- fx_fireball              # лист кадров (блок preview эффекта)
"$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_fx.py -- fx_fireball --mp4 --dim 0.3   # + ролики
"$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_fx.py -- fx_fireball --cams game --biome neutral
```

### Почему своя симуляция, а не Mantaflow

`lib/fluid.py` — сеточный решатель дыма и огня на numpy: горение топлива с расширением газа,
плавучесть, удержание вихрей, дрейфующий curl-шум, проекция давления. Рендер объёмный, с
самозатенением от света сверху-слева. Детерминирован: seed фиксирован, повторный запуск даёт тот
же PNG (правило репо). Mantaflow в фоне этого не гарантирует. Сетка 96–128 клеток, детали мельче
сетки добавляет шум, переносимый вместе с дымом.

## Упакованные флипбуки (`*_pack.png`)

8×8 кадров по 128 px (1024²); кадр 0 — левый верхний, по строкам. Каналы — **данные**, не цвет:

| Канал | Что | Как используется |
|---|---|---|
| R | освещённость дыма | `mix(smoke.shadow, smoke.light, R)` + свет эффекта |
| G | свечение (температура × плотность) | градиент-карта `emissive.ramps.fire` × HDR |
| B | толщина (оптическая глубина) | порог эрозии: клуб тает с тонких краёв |
| A | покрытие | альфа |

`fx_flipbooks.json` для каждого флипбука хранит `frame_m` (сторону кадра в метрах при естественном
масштабе), `pivot` (точку источника в кадре: квадрат ставится так, чтобы она попала в позицию
частицы, поэтому взрыв растёт вверх от точки удара), `fps` и `emit_norm`.

- `fx_fire_explosion_pack`: очаги топлива вспыхивают, шар раздувается и переходит в клубящийся дым.
- `fx_fire_puff_pack`: короткий огненный клуб, остывает в дым. Из него собирается тело снаряда, шлейф, горение земли.
- `fx_smoke_puff_pack`: дымовой клуб без огня.

## Рецепты шейдеров (игра повторяет превью)

Всё unlit, премультиплицированная альфа: `rgb_out = color × a`, свечение добавляется поверх.

**1. Огонь/дым из pack** (`shader: fire | smoke`)
```glsl
// frame blending: два соседних кадра
float f = clamp(frame, 0., frames - 1.);
vec4 p = mix(tex(uv(floor(f))), tex(uv(min(floor(f) + 1., frames - 1.))), fract(f));
// эрозия по толщине: при erosion = 0 клуб целый, при 1 исчез с краёв к центру
float a = p.a * clamp((p.b + 0.2 - erosion * 1.2) / 0.2, 0., 1.) * alpha;
vec3 smoke = mix(smokeShadow, smokeLight, p.r) + fxLight * (0.3 + 0.7 * p.r) * lit;
float g = clamp(p.g * temp, 0., 1.);
vec3 fire = rampColor(g) * rampHDR(g) * intensity;    // emissive.ramps.fire
vec3 col = mix(smoke, vec3(0), clamp(g * 2.5, 0., 1.)) + fire;   // горячее место светится, не серое
out = vec4(col * a, a);
```
`temp_curve` за жизнь частицы остужает огонь: белый → жёлтый → оранжевый → красный → дым.
`fxLight` — сумма света эффекта в точке частицы (те же лампы, что светят на землю), считается
на CPU раз на частицу: дым возле взрыва подсвечен огнём снизу.

**2. Аддитивные спрайты** (`shader: add`): `out = vec4(color × intensity × tex.r × alpha, 0)`.
Искры (`fx_ember`) растягиваются по экранной скорости: ось Y квадрата идёт вдоль `v`, длина
`4·size + |v|·stretch / 4`. Цвет искр берётся из того же градиента огня по `temp_curve`: летят белыми,
остывают до красного.

**3. Лента шлейфа** (`type: ribbon`): полоса из истории позиций снаряда за `length_s`,
развёрнута к камере (`side = normalize(cross(tangent, view))`), сужается к хвосту, `Fade = (1 − age/len)^1.5`.
UV по U скроллится (`scroll`), текстура `fx_trail_fire` тайлится по U.

**4. Искажение** (`shader: distort`): `fx_heat_normal` (дрожание над огнём, скролл вверх) и
`fx_shockwave_normal` (кольцо ударной волны). В игре это пост-эффект: отдельный буфер смещений, где
RG нормали × `strength` смещают UV кадра. В превью не рисуется.

**5. Декаль ожога**: albedo с освещением, A — покрытие; `_emissive^1.6 × fire_orange × emissive`
гаснет за `emissive_fade` секунд (тлеющие трещины), сама декаль держится `life` и растворяется
по `fx_dissolve_noise`.

**6. Soft particles**: у огня и дыма альфа × `clamp((sceneDepth − fragDepth) / 0.4, 0, 1)`,
иначе плоскость режет землю резким швом. На телефоне без depth-текстуры можно отказаться, если
клубы стоят выше земли (`offset_y`).

**7. HDR и bloom**: цвета выше 1.0 (ядро 16×, искры 6–11×) обязательны, иначе bloom нечему светить.
Bloom в игре — порог 1.0, ½-разрешение, 4–5 mip. В превью — Glare/Bloom в композиторе.

**8. Луч** (`type: beam`): квадрат от частицы до конца (`path.to` или `length` вдоль `dir`),
развёрнут к камере вокруг своей оси. `uv_along: u` — текстура тайлится по длине
(`U × длина / (ширина × 4) + t × scroll`), торцы гаснут на 1/12 длины; `uv_along: v` — текстура
целиком (молния: v = 1 у начала, в небе). Варианты из атласа (`grid`, `flipbook: random`) мерцают
сменой кадра на каждый короткий удар.

**9. Освещённые спрайты** (`shader: lit` — листья, снег): albedo = серая текстура × цвет
(`tint:<vegetation_tints>` или `#hex`), вырез по A > 0.5, обычный свет сцены, как у листвы.
`flutter` — лист переворачивается: ширина × (0.2 + 0.8·|cos(flutter·age + seed)|).

**10. Непрозрачная жидкость** (`shader: alpha` — жижа): unlit, `цвет × R` (R — тон с бликом),
альфа A. Цвет — `albedo:ooze_black`; капля и её шлепок попадают в одну точку через `seed_from`.

## Эффекты

| ID | Биом превью | Пик частиц | Суть |
|---|---|---|---|
| `fx_fireball` | forest_autumn (+ neutral, enchanted_glade) | 185 | эталон: каст, полёт, взрыв, дым, ожог |
| `fx_lightning_strike` | cursed_forest | 71 | лидер + 4 удара с мерцанием, вспышки, дуги по земле, пыль, ожог frost_blue |
| `fx_arcane_beam` | crypt_approach | 43 | канал-луч: ядро, оболочка, обвивающие разряды, вспышки на концах |
| `fx_electric_arc_burst` | crypt_approach | 35 | хаотичные дуги вокруг цели |
| `fx_portal` | enchanted_glade | 54 | золотой рунический круг (role marker), столб света, искры |
| `fx_void_vortex` | crypt_approach | 66 | две встречные спирали, клочья тени, искры |
| `fx_snowfall` | forest_autumn | 227 | хлопья с покачиванием, объём за камерой |
| `fx_leaves_falling` | forest_autumn | 61 | листья с переворотом, tint биома |
| `fx_godrays` | enchanted_glade | 76 | наклонные лучи сквозь кроны, пылинки |
| `fx_wraith` | crypt_approach | 41 | шлейф-лента, клочья тени, капли света |
| `fx_ooze_drip` | crypt_approach | 9 | капли жижи: набухание, падение, шлепок, лужа с прожилками |

Точные пики — `budget.peak_particles` в каждом JSON (пишет `preview_fx.py`).

## Формат эффекта

См. docstring `tools/blender/lib/fx.py`. Главное:
- `path` — траектория снаряда (`from`, `to`, `t0`, `t1`, `arc_m`), события `launch`, `impact` и свои из `events`;
- `attach` слоя: `world`, `projectile` (летит со снарядом) или событие (точка снаряда в этот момент, удар — на земле);
- цвета — только ключи `emissive.palette` (`fire_orange`, `fire_orange.edge`) или `#hex` для белого жара;
  `rune_gold` и `danger_red` зарезервированы: без `role` валидатор не пропустит;
- `ramp` и `smoke` — имена из `style.json → emissive.ramps / emissive.smoke`;
- `lights` (точечные лампы с кривой яркости и мерцанием), `shake` (тряска камеры), `decals`;
- `budget.peak_particles` заполняет `preview_fx.py`.

## Анатомия фаербола (3.4 с)

| Фаза | Время | Слои |
|---|---|---|
| Каст | 0–0.35 | `charge_core` (растущая вспышка), `charge_sparks` (искры к руке), свет 60 |
| Полёт | 0.35–1.05 | `core` (белое ядро-вспышка), `body_fire` (110 огненных клубов/с, вращение, остывание), `trail_smoke`, `trail_embers` (гравитация, растяжение), `ribbon`, `heat` (искажение), свет 70 с мерцанием |
| Удар | 1.05 | `impact_flash` (анаморфный луч), `explosion` (флипбук 6.4 м), `explosion_lobes` (4 боковых клуба), `shockwave` по земле и его искажение, `sparks_fast` (быстрые белые), `embers` (60 угольков с отскоком), тряска 0.14 |
| Догорание | 1.1–3.4 | `smoke_column` (поднимается, подсвечен огнём снизу), `ground_fire` (горение на земле 2 с), декаль ожога (тлеет 4 с, держится 12 с), свет 900 → 0 за 2.6 с |

## Мобильный бюджет

- Overdraw — главный враг: крупные слои (взрыв, дым) 1–6 штук, мелкие (искры) — сотни, но крошечные.
- Флипбуки 1024² на телефоне можно уменьшить до 512² (кадр 64 px) при сборке. Каналы данных переживают
  сжатие лучше цветных, потому что градиент-карта восстанавливает цвет.
- Свет эффекта: 1 активная лампа на эффект (без теней), `radius` ограничивает зону.
- Искажение и soft particles отключаются на слабых устройствах; эффект читается и без них.
