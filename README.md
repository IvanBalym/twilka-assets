# twilka-assets

Сырые паки 3D-моделей для [twilka](https://github.com/IvanBalym/twilka). Все паки KayKit распространяются по лицензии CC0, см. `License.txt` внутри каждого пака.

- `packs/` — паки KayKit только в форматах glTF/GLB плюс текстуры. FBX и OBJ не включены: их можно скачать с kaylousberg.com.
- `sources/` — собственные модели (ель в стиле WC3).

Игра этот репозиторий напрямую не использует. Нужные модели собираются в компактные GLB скриптом из основного репо:

```bash
git clone https://github.com/IvanBalym/twilka-assets
python3 twilka/tools/assets/build_assets.py twilka-assets/packs
```
