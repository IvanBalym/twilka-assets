# twilka-assets — ассеты для Blackwick

3D isometric ORPG (Vite + React Three Fiber). Здесь только ассеты и инструменты для их генерации.
Полный список ассетов и приоритеты: `docs/ASSETS.md`. Это источник правды по ID, количеству вариантов и бюджетам.
Стиль: `docs/STYLE.md` (почему) и `style/style.json` (числа и цвета). Прочитай оба перед любой генерацией.

Игра этот репо напрямую не использует: модели собираются в компактные GLB скриптом
`twilka/tools/assets/build_assets.py` из основного репо (github.com/IvanBalym/twilka).
Новые ассеты кладём в `raw/`, их формат должен подходить этому скрипту.

## Главное правило

Всё, что создаётся в Blender, делается **Python-скриптом** из `tools/blender/`, который можно перезапустить.
Никакой ручной правки сцен без скрипта. Seed фиксирован, повторный запуск даёт тот же результат.

Материалы, градиент листвы и превью-сцена — **только через `tools/blender/lib/style.py`**.
Цвета и roughness не хардкодить в генераторах: если значения не хватает, добавь его в `style/style.json`.

## Запуск Blender

```bash
# $BLENDER задан в ~/.bashrc (Blender из Steam на Steam Deck)
"$BLENDER" -b -P tools/blender/<script>.py -- <args>     # фоновый режим, для пакетной работы
```

MCP-сервер `blender` (Blender с аддоном BlenderMCP) нужен только для интерактива: скриншот вьюпорта и быстрые проверки.
Генерацию и экспорт делай в фоновом режиме.

## Технические требования

- Формат: glTF 2.0 `.glb`, Y-up, 1 юнит = 1 м, pivot по центру основания, transforms applied.
- Материалы: PBR metal/rough. Текстуры `albedo`, `normal` (OpenGL), `orm` (R = AO, G = roughness, B = metal или height).
- Тайлящиеся текстуры 1024², PNG. KTX2 здесь не делаем.
- Атласы пропов: 1024² на группу.
- Бюджеты треугольников: дерево 1.5–4k (крона из карточек с alpha cutout), камень/проп 200–1500, постройка 2–6k.
- LOD: для деревьев и построек `_LOD0` и `_LOD1` (≈40% треугольников) в одном `.glb`.
- Имена: `категория_тип_размер_вариант`, например `veg_spruce_L_02`, `rock_boulder_M_01`.
- Цветовые варианты делаются tint-ом в шейдере игры, отдельных моделей под них нет.

## Структура

```
packs/                   паки KayKit (CC0), уже есть — не менять
sources/                 собственные исходники (ель в стиле WC3) — не менять без запроса
docs/ASSETS.md           спецификация
tools/blender/           генераторы (по одному на семейство ассетов) + lib/ (общий код)
tools/blender/lib/export.py    общий экспортёр: apply transforms, pivot, LOD, glb
tools/validate.py        валидатор raw/ (обычный python, без Blender, если можно)
tools/style_check.py     проверка albedo/VFX и кадров против style.json
tools/blender/lib/style.py  материалы по пресетам, листва, превью-сцена
style/style.json         палитры, пресеты, биомы, фракции
docs/STYLE.md            стиль-гайд
docs/refs/               референсы биомов
raw/<категория>/         результат: .glb, текстуры, LICENSE.txt
previews/<категория>.png превью-лист (contact sheet) каждой категории
PROGRESS.md              чек-лист: что сделано, что осталось
```

## Порядок работы над любым ассетом

1. Генератор в `tools/blender/`.
2. Экспорт через `lib/export.py`.
3. `python tools/validate.py raw/<категория>` без ошибок.
4. `"$BLENDER" -b --python-exit-code 1 -P tools/style_check.py -- textures raw/<категория>` без FAIL.
5. Превью-лист в `previews/`: `style.preview_scene(биом)` + `style.frame_objects(...)`.
   Рендерить в `neutral` и в двух биомах с рефами (`enchanted_glade`, `autumn_frost`), файлы `previews/<категория>_<биом>.png`.
6. Отметить в `PROGRESS.md`, коммит с понятным сообщением.

## Внешние ресурсы

- Скачивать только CC0: Poly Haven (api.polyhaven.com), ambientCG.
- Рядом с каждым скачанным набором кладём `LICENSE.txt` со ссылкой на источник.
- Платные паки, генерацию через Hunyuan/Meshy и персонажей без запроса не трогаем.

## Чего не делать

- Персонажи, риги, анимации: вне скоупа первой итерации.
- Не превышай бюджеты «на всякий случай»: лес из сотен деревьев должен влезть в Telegram Mini App на телефоне.
- Не удаляй файлы в `raw/`, которые не создавал сам.
