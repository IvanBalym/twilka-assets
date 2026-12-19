# Следы и приминание: как собрать в игре

Превью — `previews/deform_*.png` и крупный план `previews/deform_closeup_forest_autumn.png`.
Сцену собирает `tools/blender/preview_deform.py`: он делает на CPU то же, что должна делать игра
на GPU (штампы → карта следов → вершины снега и травы). Все числа лежат в `style.json → deformation`,
для игры они продублированы одним файлом `raw/trail/trail.json`. Параметры каждой поверхности
дополнительно лежат в `raw/ground/<id>/<id>.json → deform`.

Что получаем:
- **снег**: вмятины от сапог, лап и копыт с бортиком выдавленного снега, на дне утоптанный снег;
  следы затягиваются за `recover_s`;
- **иней, грязь, мокрый песок, тропа**: отпечаток только в шейдере (normal, затемнение, блеск),
  без смещения вершин;
- **трава, папоротник, кусты**: по краям тропы раздвигаются, посередине ложатся «причёсанными»
  по ходу и темнеют, через `recover_s` выпрямляются.

Почему так, а не «настоящая» деформация:
- **Одна карта следов** RGBA8 вокруг игрока (render target, вид сверху). Её пишут все персонажи,
  а читают террейн и трава. Это один маленький проход в кадре, без физики и без CPU→GPU на каждый
  стебель. 1024² RGBA8 — 4 МБ; на low-качестве 512², следы при этом грубее.
- **Мелкая форма — в пикселе, крупная — в вершинах.** При 3 см/пиксель сапог занимает 5 × 10
  текселей: подошву рисует normal из карты, вершины снега (сетка 0.125 м) дают только общую вмятину.
- **Трава гнётся в vertex shader** по атрибуту `_BEND`, который уже лежит в моделях.

## Файлы

| Файл | Что |
|---|---|
| `raw/trail/trail_stamps.png` 512² | атлас штампов 2 × 2, данные (linear): R вдавливание, G бортик, B примятость |
| `raw/trail/trail.json` | `style.json → deformation` + раскладка атласа |
| `raw/ground/ground_snow_trampled/` | утоптанный снег (ambientCG Snow006): дно следов на `ground_snow` |
| `raw/ground/<id>/<id>.json → deform` | режим и числа поверхности (см. ниже) |
| `raw/veg/veg_{grass_clump,fern,bush}_*.glb` | атрибут вершин `_BEND` (float): 0 у корня, 1 на кончике |

Ячейки атласа (кадр 0 — левый верхний): `boot` (сапог, левый; правый — зеркально U → 1 − U),
`hoof` (копыто), `paw` (лапа), `body` (мягкий круг тела). Размеры квада в метрах — `stamps.<id>.size_m`.

## Карта следов

Оси: u вдоль +X мира, v вдоль −Z (glTF Y-up). Покрывает `world_m` = 32 м.

**Адресация — тороидальная, по миру:** `uv = fract(worldXZ / world_m)` (v — по −Z). Так карту не
нужно сдвигать при движении игрока: когда игрок перешёл в новую клетку текселей, очищается только
полоса, которая заехала с противоположного края (`scissor` + `clear`). Шейдеры читают точку мира
так же, через `fract`, а за пределами ±world_m/2 от игрока считают карту нулём.

| Канал | Что | Как пишется | Как гаснет |
|---|---|---|---|
| R | вдавливание 0..1 (× `depth_m` поверхности) | MAX | −dt / `recover_s` поверхности |
| G | бортик 0..1 (× `rim_m`) | MAX | как R |
| B | примятость травы 0..1 | MAX | −dt / `bend.models.*.recover_s` (≈ 6 с) |
| A | направление движения по примятому, угол / 2π | замена, где B штампа > 0.3 | не гаснет |

**Затухание без ping-pong:** полноэкранный квад с blending `ReverseSubtract` (dst − src),
src = `(dt / recover_rg, dt / recover_rg, dt / recover_b, 0)`, `colorMask(true, true, true, false)`.
На v1 хватит двух констант: R/G — по снегу (120 с), B — по траве (6 с). Точнее — брать `recover_s`
поверхности из сплат-карты террейна в этом же квадe (тогда квад рисуется шейдером без blending,
через копию карты).

**Штампы** — квады `size_m`, повёрнутые на heading персонажа (угол от −Z против часовой, если
смотреть сверху). Пишутся двумя вызовами:

```glsl
// 1) RGB: blendEquation = MaxEquation (three.js: THREE.MaxEquation), colorMask RGB
vec3 s = texture(uStamps, cellUv(uCell, uMirror ? vec2(1.0 - vUv.x, vUv.y) : vUv)).rgb;
gl_FragColor = vec4(s * uStrength * uMask, 0.0);   // uMask: (1,1,0) — ноги, (0,0,1) — тело
// 2) только у body, A: без blending, colorMask(false, false, false, true)
if (s.b < 0.3) discard;
gl_FragColor = vec4(0.0, 0.0, 0.0, fract(uHeading / 6.2831853));
```

Когда штамповать:
- **ноги** — по пройденной дистанции: каждые `stride_m / 2`, ноги по очереди, смещение вбок
  ±0.09 м (лапы ±0.11, копыта ±0.1). Маркеров контакта в анимациях пока нет; когда появятся, штамп
  лучше ставить по ним. `uStrength` = 1, у бега можно 0.8 (носок, а не вся подошва);
- **тело** — каждый кадр, пока персонаж движется: `body`, размер = 2 × радиус коллайдера, только B и A;
- **падение тела, волочение** — `body` с маской (1, 1, 0): вмятина-чаша с валиком.

Персонажи вне ~16 м от игрока не штампуют: карты там нет.

## Террейн

Режим поверхности — `deform.mode` в json набора (или `style.json → deformation.surfaces`):

| Набор | mode | depth_m | rim_m | recover_s | trampled | darken | rough_mul |
|---|---|---|---|---|---|---|---|
| ground_snow | displace | 0.10 | 0.025 | 120 | ground_snow_trampled | 0.12 | 0.9 |
| ground_frost | imprint | 0.01 | 0 | 25 | ground_forest_floor | 0.10 | 1.0 |
| ground_mud_wet | imprint | 0.03 | 0.01 | 60 | — | 0.25 | 0.6 |
| ground_sand_shore | imprint | 0.03 | 0.01 | 40 | — | 0.20 | 0.8 |
| ground_dirt_path | imprint | 0.01 | 0 | 15 | — | 0.08 | 1.0 |
| трава, мох, лесная подстилка, листья | press | — | — | 6–10 | — | 0.06–0.15 | — |

У сплат-террейна параметры смешиваются весами сплата, как и сами текстуры.

```glsl
// vertex (только displace; сетка ≤ 0.25 м около игрока, у нас в превью 0.125 м):
vec4 t = textureLod(uTrail, trailUv(worldPos), 1.0);          // mip 1 ~ сглаживание под сетку
worldPos.y += t.g * rim_m - t.r * depth_m;

// fragment (displace и imprint):
vec4 t = texture(uTrail, trailUv(vWorld));
float hC = t.g * rim_m - t.r * depth_m;
// normal карты: центральные разности через 1 тексель. Билинейная выборка даёт ступеньки
// по текселям, поэтому сдвиг ровно на тексель, а не производные dFdx (в превью — bicubic)
float hx = h(vWorld + vec3(texel, 0, 0)) - h(vWorld - vec3(texel, 0, 0));
float hz = h(vWorld + vec3(0, 0, texel)) - h(vWorld - vec3(0, 0, texel));
vec3 nTrail = normalize(vec3(-hx, 2.0 * texel, -hz));
N = normalize(N + (nTrail - vec3(0, 1, 0)));                  // поверх normal-карты земли

float w = clamp((t.r - 0.05) * 3.0, 0.0, 1.0);                // где дно — к trampled
albedo    = mix(albedo, albedoTrampled, w) * (1.0 - darken * t.r);
roughness = mix(roughness, roughTrampled, w) * mix(1.0, rough_mul, t.r);

// press: только albedo *= 1.0 - darken * t.b;
```

## Трава, папоротник, кусты

`_BEND` = ((z − z_низ) / высота)^1.5: корень неподвижен, кончик ходит сильнее всего. В three.js это
`geometry.attributes._bend`. Тот же вес годится и для ветра.

```glsl
// vertex, per instance: root = позиция инстанса (pivot — центр основания)
vec4  t   = texture(uTrail, trailUv(root));
float B   = t.b;
// наружу от тропы — минус градиент B у корня (2 выборки), по ходу — канал A (texelFetch, без фильтрации)
vec2  out = -vec2(dB_dx, dB_dz);  out = length(out) > 1e-4 ? normalize(out) : vec2(0.0);
float a   = texelFetch(uTrail, trailTexel(root), 0).a * 6.2831853;
vec2  along = vec2(-sin(a), -cos(a));                         // угол от −Z против часовой
vec2  dir = normalize(out * (1.0 - B) + along * B + 1e-5);
float bp  = smoothstep(push_curve.x, push_curve.y, B);        // края тропы раздвинуты уже при B 0.4
pos.xz += dir * push * height * _bend * bp;
pos.y  *= 1.0 - flatten * _bend * B;
vShade  = 1.0 - darken * B * sqrt(_bend);                     // множитель albedo
```

Числа на модель — `deformation.bend.models` (`push`, `flatten`, `darken`, `recover_s`).

Ещё два правила материала, без которых поле травы выглядит пятнистым:
- **Нормаль задней грани не разворачивать**: `faceDirection = 1.0` (в `onBeforeCompile` заменить
  `normal *= faceDirection` или задать константу). Нормали этой листвы почти вертикальные, и
  разворот уводит их в землю: карточка, видимая сзади, чернеет. У елей и других крон разворот
  остаётся, их нижние ярусы с ним как раз светлее. В превью это `style.bend_foliage_material`.
- **Трава не отбрасывает теней** (`castShadow = false`): густое поле само себя затеняет тёмными веерами.

## Чек-лист в игре

1. Сделать render target, штампы ног и тела, затухание; вывести карту отладочным квадом.
2. Шейдер снега: вершины + normal + trampled. Сравнить с `previews/deform_closeup_forest_autumn.png`.
3. imprint для инея, грязи и песка — тот же фрагментный код без вершин.
4. Шейдер травы: `_bend`, примятость, `faceDirection = 1`, без теней. Проверить, что тропа читается
   сверху, как в `previews/deform_neutral.png`.
5. Low-качество: 512² и без смещения вершин снега (только normal), трава как есть.
