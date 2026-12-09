# Вагонотека

*Всё о вагоне — в одном месте.*

Справочник по грузовым вагонам: характеристики, тележки и запчасти, сроки
ремонта, сертификаты, допустимые грузы (поиск по 1 870 видам груза),
вагоностроительные заводы и ремонтные депо. Собран из внутренней
Excel-выгрузки, чтобы сотрудникам не приходилось искать всё это вручную по
справочникам.

Сайт статический — весь код в [`docs/`](docs/), данные читаются из
[`docs/data/catalog_data.json`](docs/data/catalog_data.json) через
`fetch()`. Обновление раз в год (или чаще, пока идёт наполнение) не требует
сервера — только пересборку и коммит.

## Структура

```
RZD.md               текстовое зеркало Excel-основы (пишется build_db.py, для git diff)
НЕДОСТАЮЩИЕ_ДАННЫЕ.md  что ещё не заполнено в источнике
РЕЕСТР_КЛЕЙМЕНИЯ.md  отчёт сверки депо с реестром РС ФЖТ (пишется build_db.py)
db/
  sources/osnova_bd.xlsx  основа БД «Интеллектуальный поиск вагонов» (первоисточник)
  sources/prilozhenie_e_telezhki.md  Прил.Е РД 32 ЦВ 052-2009 (чертежи тележек)
  sources/rsfgt_registry.json  слепок реестра клеймения rsfgt.ru (клейма депо из справочника + три холдинга)
  sources/rsfgt_synonyms.xlsx  словарь синонимов для связки с РС ФЖТ (формулировки свидетельств -> тип/род)
  sources/railmap_stations.xlsx  станции ДВЖД с координатами и стыки дорог («Соединения ЖД») для карты
  sources/depots_legacy.json   из основы 18.10.2026: станции депо и 4 депо, удалённых из основы 11.2026
  rsfgt.py             реестр клеймения -> дополняет компетенции, авторизации и реквизиты депо (из build_db.py)
  rsfgt_receiver.py    приёмник выгрузки реестра из браузера -> sources/rsfgt_registry.json
  sources/logos/       исходные логотипы заводов {ID}.svg|png|webp|jpg
  build_logos.py       sources/logos -> docs/logos (+ manifest.json: файл и подложка)
  schema.sql          DDL — таблицы SQLite
  build_db.py          osnova_bd.xlsx (+ Прил.Е) -> rzd.db, заодно перезаписывает RZD.md
  export_catalog.py    rzd.db + docs/photos/ -> docs/data/catalog_data.json
  match_photos.py       docs/Photo/ -> photo_match_results.json (сопоставление файла с id вагона)
  build_photos.py       photo_match_results.json + docs/Photo/ -> docs/photos/
  export_poster_refs.py  каталог + фото -> exports/posters_refs/ (один вагон на «тип × предприятие» для нейросети)
  cutout_posters.py     сгенерированные постеры (exports/editorial_posters) -> вагоны без фона (cutout/)
  build_kvh.py         sources/kvh_decisions.xlsx (решения КВХ по моделям) + sources/min_tare.xlsx (мин. масса тары по коду СМГР)
                       -> docs/data/kvh.json (карточка вагона, «История модели»)
  build_illustrations.py  cutout + список.csv -> docs/illustrations/ (рисунки вагонов на сайте вместо фото;
                        фото/рисунок — переключатель WAGON_PICS в docs/js/core.js, проверка: ?pics=photo)
  rzd.db               собранная база (пересоздаётся build_db.py)
  fetch_railmap_osm.py  OSM (пути, станции) + Natural Earth (границы) -> db/osm_cache/ (в git не попадает, ~200 МБ)
  build_railmap.py      osm_cache + catalog_data.json -> docs/railmap/*.geojson (карта сети: 16 дорог РЖД + БЧ, КЗХ)
docs/
  index.html            каркас страницы: шапка, разделы, подвал (без сборки)
  app.css               стили всех страниц, темы светлая/тёмная
  js/core.js            данные, утилиты, маршрутизация (#/catalog, #/vagon/W002…), поиск, главная
  js/catalog.js         каталог: тип -> род, груз, сортировка и фильтры
  js/vagon.js           карточка вагона
  js/mfrs.js            вагоностроительные предприятия: список и карточка
  js/cargo.js           перечень грузов
  js/depots.js          ремонтные депо: карта, фильтры, карточка депо
  js/parts.js           запасные части и комплектующие
  js/compare.js         сравнение
  js/misc.js            ближайшее депо, новинки, «О ресурсе», «Контакты», запуск
  data/catalog_data.json  выгрузка для сайта (генерируется export_catalog.py)
  railmap/              карта ж/д сети (MapLibre): index.html + слои GeoJSON (генерирует build_railmap.py)
  vendor/               сторонние файлы без CDN: MapLibre GL JS 4.7.1, глифы шрифта подписей карты (см. vendor/README.md)
  Photo/                 сырые фото вагонов "как есть" (источник, в git не трогаем руками)
  photos/                фото под сайт: {id вагона}.jpg + thumb/{id}.jpg (генерируется build_photos.py)
```

## Как обновить данные

1. Положить новую версию Excel-основы в `db/sources/osnova_bd.xlsx` (имена
   листов и столбцов — как сейчас; номер-префикс листа «11. …» не важен)
2. Пересобрать базу и выгрузку (нужен `openpyxl`: `pip install openpyxl`):
   ```bash
   cd db
   python build_db.py        # osnova_bd.xlsx -> rzd.db (+ RZD.md)
   python export_catalog.py  # rzd.db -> ../docs/data/catalog_data.json
   ```
   `git diff RZD.md` покажет, что поменялось в источнике.
   Компетенции и авторизации депо из Excel сборка дополняет данными реестра клеймения
   `db/sources/rsfgt_registry.json` (см. `РЕЕСТР_КЛЕЙМЕНИЯ.md`).
   Слепок обновляется раз в месяц: `python rsfgt_receiver.py`, затем выгрузка реестра
   https://rsfgt.ru/Stamps/IssuedCerts из браузера (код — в начале `rsfgt_receiver.py`):
   сайт не отвечает на запросы скриптов.
   Если добавились логотипы — положить в `db/sources/logos/{ID}.svg|png` и перед
   экспортом запустить `python build_logos.py`.
3. Если добавились новые фото — сложить их в `docs/Photo/` (имя файла вида
   `<Категория> <Завод> <модель>.jpg`, как уже лежат) и пересобрать:
   ```bash
   cd db
   python match_photos.py    # docs/Photo/ -> photo_match_results.json (сопоставление файла с id вагона)
   python build_photos.py    # -> docs/photos/{id}.jpg + docs/photos/thumb/{id}.jpg
   python export_catalog.py  # подхватит наличие фото в catalog_data.json
   ```
   `match_photos.py` сопоставляет по модели и заводу из имени файла — стоит
   проверить `photo_match_results.json` (ключ `unmatched`) на случай, если
   что-то не нашлось в каталоге.
4. Проверить локально:
   ```bash
   cd ../docs
   python -m http.server 8000
   # открыть http://localhost:8000
   ```
5. Закоммитить и запушить — GitHub Pages обновится сам за пару минут

## Локальный запуск

Открывать `docs/index.html` напрямую (`file://`) не получится — браузер
блокирует `fetch()` для локальных файлов. Нужен любой веб-сервер:

```bash
cd docs
python -m http.server 8000
```

## Аналитика

В `docs/index.html` в `<head>` оставлено место под счётчик посещений (искать
комментарий «Аналитика»). Сайт статический — свой сервер для сбора
статистики не нужен, подключается сторонний счётчик. Варианты:

- **Яндекс.Метрика** — бесплатно, без ограничений, привычный интерфейс.
  Требует создать аккаунт на metrika.yandex.ru и вставить выданный код
  счётчика вместо комментария.
- **GoatCounter** — бесплатно, open-source, минималистичная статистика без
  профилирования пользователей.
- **Plausible** — приятный интерфейс, но бесплатно только self-hosted
  (нужен свой сервер) или платная подписка на облачную версию.

Заводить аккаунт нужно самостоятельно — это единственный шаг, который
нельзя сделать за вас.

## Ограничения текущих данных

Подробный список — в [`НЕДОСТАЮЩИЕ_ДАННЫЕ.md`](НЕДОСТАЮЩИЕ_ДАННЫЕ.md).
Главное: компетенции по ремонту внесены только для депо НВРК, прямая
авторизация на ремонт — только для двух моделей (для остальных сайт
показывает депо, компетентные по типу/роду вагона), логотипов заводов нет.

## Карта ж/д сети (`docs/railmap/`)

16 дорог РЖД + Белорусская и Казахстанская (дорога = страна). Те же слои использует карта на странице
«Ремонтные депо» (`docs/js/depots.js`, MapLibre из `docs/vendor/` подгружается только там).
Пути и станции — OpenStreetMap, границы — Natural Earth; под картой обязательна подпись «© участники OpenStreetMap».
Дорога станции — по первым двум цифрам кода ЕСР (таблица `ROADS` в `db/build_railmap.py`), станции без кода —
по ближайшим соседям; территория дороги — области ближайших станций. Переходы между дорогами (`junctions.geojson`) — места,
где пути пересекают границу территорий двух дорог; у выбранной дороги показываются по краям, клик — соседняя дорога.
Если стык пары дорог есть в `db/sources/railmap_stations.xlsx` (лист «Соединения ЖД»: станция А — станция Б),
переход ставится по стыковым станциям, а не вычисляется; станции подписаны второй строкой. Обновить (например, после новых депо):
```bash
cd db
python fetch_railmap_osm.py   # один раз / при обновлении OSM: ~30 запросов к Overpass, 15–40 минут
python build_railmap.py       # слои карты, депо берутся из docs/data/catalog_data.json
```
