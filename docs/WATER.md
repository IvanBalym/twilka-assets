# Вода: как собрать в игре

Превью — `previews/water_*.png` и `previews/water_village.mp4`. Сцену собирает
`tools/blender/preview_water.py`, шейдер превью лежит в `tools/blender/lib/style.py`
(`water_material`, `waterfall_material`, `flipbook_material`). В игре нужно сделать
то же самое: числа лежат в `raw/water/water.json`, цвета воды по биомам — в `style.json → biomes.<id>.water`.

Почему так, а не «настоящая» вода:
- **Отражение** — только небо из HDRI биома, без планарного отражения и SSR. На телефоне в
  Telegram Mini App лишний проход сцены не по карману, а при камере 58° сверху френель и так
  маленький: отражение неба даёт 90% впечатления.
- **Глубина** считается по буферу глубины. От неё зависят цвет толщи, прозрачность, пена у
  берега и мягкий край. Отдельной разметки берегов не нужно: любая модель в воде (камень, свая)
  сама получает пенный ободок.
- **Рябь** — две тайлящиеся normal-карты со скроллом, их считает FFT по спектру Филлипса
  (как в океанах Tessendorf), поэтому волны не повторяются заметно.

## Файлы `raw/water/`

| Файл | Что | Каналы |
|---|---|---|
| `water_normal_01.png` 1024² | мелкая рябь, тайл 4 м | RGB normal OpenGL, A высота |
| `water_normal_02.png` 1024² | зыбь, тайл 12 м | RGB normal OpenGL, A высота |
| `water_foam.png` 512² | пена: пузыри и пятна | A маска, RGB серый |
| `water_caustics.png` 512² | каустика на дне, тайл 1.6 м | серый (свет) |
| `water_ripple_flipbook.png` 1024² | кольцо от капли, 4×4 кадра | RGB normal, A маска |
| `waterfall_strip.png` 512×1024 | струи водопада, тайл по V | серый, A покрытие |
| `waterfall_foam.png` 1024² | бурлящая пена у подножия, 4×4, зациклена | серый, A |
| `water_splash_flipbook.png` 1024² | всплеск, 4×4 | серый, A |
| `water_waterfall_{S,M,L}_01.glb` | ленты водопада под `cliff_module_low/straight/high` | COLOR_0.a — края, UV.v — длина |
| `water.json` | все числа ниже | |

Флипбуки: кадр 0 — левый верхний, дальше по строкам. Все PNG — данные (linear),
не sRGB, кроме цветов из `style.json`.

## Поверхность (меш — плоскость сеткой ~1 м, UV = метры, V по течению)

```glsl
// uniforms: uTime, uNormal1, uNormal2, uFoam, uSkyEquirect (HDRI биома, LDR 512×256 после clamp),
//           uSceneDepth (depth texture непрозрачного прохода), uShallow, uDeep, uFoamColor,
//           uSunDir, uSunColor, uSkyColor; числа из water.json → surface
vec3 n1 = texture(uNormal1, vUv / 4.0  + uTime * vec2( 0.021, 0.013)).xyz * 2.0 - 1.0;
vec3 n2 = texture(uNormal2, vUv / 12.0 + uTime * vec2(-0.008, 0.011)).xyz * 2.0 - 1.0;
vec3 nT = normalize(vec3((n1.xy + n2.xy) * normal_strength, n1.z * n2.z)); // whiteout
vec3 N  = normalize(TBN * nT);   // для плоскости: N = normalize(vec3(nT.x, nT.z, -nT.y)) в Y-up

// глубина воды под пикселем: из буфера глубины (линейная, вдоль луча) → по вертикали
float sceneZ = linearizeDepth(texture(uSceneDepth, screenUv).r);
float waterZ = linearizeDepth(gl_FragCoord.z);
float depth  = max(sceneZ - waterZ, 0.0) * abs(viewDir.y);   // метры по вертикали, примерно

float F = f0 + (1.0 - f0) * pow(1.0 - max(dot(N, V), 0.0), fresnel_power);          // f0 = 0.035
vec3  R = reflect(-V, N);
vec3  refl = min(texture(uSkyEquirect, dirToEquirect(R)).rgb, vec3(reflection_max * skyMedian))
             * reflection_gain * uSkyTint;                  // см. style.water_material: тон к небу биома

vec3  body  = mix(uDeep, uShallow, exp(-depth / depth_color_m));        // толща
float alpha = 1.0 - exp(-depth / clarity_m);                             // дно видно на мелководье
vec3  lit   = body * (uAmbient + uSunColor * max(dot(N, uSunDir), 0.0));
vec3  col   = mix(lit, refl, F) + uSunColor * pow(max(dot(R, uSunDir), 0.0), 400.0) * 0.6; // блик

// пена: берег (по глубине) + маска (атрибут вершин: водопад, перекаты)
float shore = pow(clamp(1.0 - depth / foam_shore_m, 0.0, 1.0), 2.0) * foam_shore_strength;
float mask  = max(shore, vFoam);
float fa    = texture(uFoam, vUv / foam_tile_m + uTime * foam_scroll).a;
float foam  = clamp((fa - (1.0 - mask)) * foam_sharpness, 0.0, 1.0) * mask * foam_opacity;
col   = mix(col, uFoamColor * (uAmbient + uSunColor * 0.8), foam);
alpha = max(alpha, foam) * smoothstep(0.0, edge_fade_m * 0.2, depth);
```

- Рисовать после непрозрачной геометрии, `transparent`, без записи глубины, без теней.
- Без буфера глубины (самые слабые телефоны) запеките глубину в атрибут вершин меша воды,
  как это делает превью (`Depth`); пена у камней тогда задаётся маской `Foam`.
- Каустика — в шейдере **дна** (террейна), не воды: `albedo += caustics(worldXZ / 1.6 + uTime·(0.03, −0.05))
  × sunColor × 0.9·sun_intensity × exp(−depth/1.2) × saturate(depth·8)`,
  где depth = уровень воды − высота точки. Там же мокрая полоса: albedo × (1 − 0.45·wet),
  wet = saturate(1 + (высота − уровень)/0.3).
- **Дождь**: в биомах с дождём добавьте к nT нормаль из `water_ripple_flipbook`. Сетка ячеек
  `cell_m` = 0.5 м, в каждой ячейке случайный сдвиг фазы (hash ячейки), кадр =
  floor((uTime + phase) · 24) mod 16.

## Водопад

- Меш `water_waterfall_*`: pivot — точка сетки модуля обрыва той же высоты, кромка на y = −0.25
  (в игре Y-up: ручей на плато по +Z, падение к −Z). Две ленты: основная и передняя тоньше.
- Материал: `strip = texture(waterfall_strip, vUv + vec2(0, uTime · strip_scroll_v))`;
  цвет = mix(shallow, foamColor, strip.r) с освещением; alpha = strip.a × COLOR_0.a.
  `transparent`, двусторонний, без записи глубины.
- У подножия 3–4 частицы-билборда с `waterfall_foam` (12 fps, разные фазы), на поверхности
  воды вокруг падения — маска пены `vFoam` ≈ 1 в радиусе ~2.5 м (в превью — `FOAM_SPOTS`).
- Всплески по краям — `water_splash_flipbook` (20 fps), по желанию; брызги-туман — `fx_smoke_soft`.

## Цвета по биомам

`style.json → biomes.<id>.water.shallow / deep`, пена — `albedo_colors.water_foam`.
HDRI для отражений — `raw/hdri/<id>.json → biomes`.
