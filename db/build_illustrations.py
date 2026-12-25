"""Рисунки вагонов для сайта: вырезанные «журнальные» иллюстрации -> docs/illustrations/.

Рисунок — только у той модели, с которой он нарисован (и у явно названных двойников ниже): рисунок группы
«тип × предприятие» другим моделям не подходит — другой род, число осей, кузов (замечания 08.12.2026).
У модели без своего рисунка на сайте её фото.

Вход: exports/editorial_posters/cutout/NN_Тип_Предприятие_модель.png (cutout_posters.py),
exports/posters_refs/список.csv (постеры 01–54: «Модель на фото») и
exports/photos_without_poster/список.csv (постеры 055…: id вагона), оба — export_poster_refs.py.
Выход: docs/illustrations/{NN}.webp (до 1000px), thumb/{NN}.webp (420px), manifest.json {id вагона: файлы}.
export_catalog.py добавляет вагонам поля illustration / illustrationThumb; что показывать на сайте —
рисунок или фото — переключатель WAGON_PICS в docs/js/core.js.

Запуск: python build_illustrations.py, затем python export_catalog.py
"""
import csv
import json
import sys
from pathlib import Path

from PIL import Image

BASE = Path(__file__).parent
ROOT = BASE.parent
CUT = ROOT / "exports" / "editorial_posters" / "cutout"
LIST = ROOT / "exports" / "posters_refs" / "список.csv"
REST_LIST = ROOT / "exports" / "photos_without_poster" / "список.csv"
OUT = ROOT / "docs" / "illustrations"
TYPE_ID = {"Полувагон": "T001", "Цистерна": "T002", "Хоппер": "T003", "Платформа": "T004", "Крытый": "T005",
           "Изотермический": "T006", "Думпкар": "T007", "Особый": "T008"}

cat = json.loads((ROOT / "docs" / "data" / "catalog_data.json").read_text(encoding="utf-8"))
mfr = {m["id"]: m for m in cat["manufacturers"]}


def head(mid):
    m = mfr[mid]
    while m.get("parent_id") and m["parent_id"] in mfr:
        m = mfr[m["parent_id"]]
    return m


def name(m):  # как в export_poster_refs.py
    return m.get("short_name") or m.get("name") or m["full_name"]


cut = {int(p.name.split("_")[0]): p for p in CUT.glob("*.png") if p.name.split("_")[0].isdigit()}
# С №055 генератор выдаёт прозрачные PNG напрямую.
for path in CUT.parent.glob("poster_???.png"):
    cut[int(path.stem.split("_")[1])] = path
(OUT / "thumb").mkdir(parents=True, exist_ok=True)
incremental = "--incremental" in sys.argv
manifest, used = {}, 0


def put(n, vids):
    global used
    num = f"{n:02d}"
    paths = [(1000, OUT / f"{num}.webp"), (420, OUT / "thumb" / f"{num}.webp")]
    if not incremental or any(not p.exists() or p.stat().st_mtime < cut[n].stat().st_mtime for _,p in paths):
        convert(n, paths)
    for vid in vids:
        manifest[vid] = {"src": f"illustrations/{num}.webp", "thumb": f"illustrations/thumb/{num}.webp"}
    used += 1


def convert(n, paths):
    im = Image.open(cut[n]).convert("RGBA")
    if n >= 55:
        bounds = im.getchannel("A").point(lambda x: 255 if x > 96 else 0).getbbox()
        if not bounds:
            raise ValueError(cut[n])
        x, y, w, h = bounds
        im = im.crop((max(x-8,0), max(y-8,0), min(w+8,im.width), min(h+8,im.height)))
    for size, path in paths:
        k = min(1, size / im.width)
        im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS).save(path, "WEBP", quality=86, method=6)


# постеры 01–54: рисунок только у модели, с фото которой он нарисован («Модель на фото»)
with open(LIST, encoding="utf-8-sig") as f:
    for row in csv.DictReader(f, delimiter=";"):
        if not row["№"] or int(row["№"]) not in cut:
            continue
        tid = TYPE_ID[row["Тип"]]
        hits = [v["id"] for v in cat["vagons"] if v["typeId"] == tid and v["model"] == row["Модель на фото"]
                and name(head(v["mfrId"])) == row["Предприятие"]]
        if len(hits) != 1:
            print(f"{row['№']}: вагонов с моделью {row['Модель на фото']} — {len(hits)}")
        put(int(row["№"]), hits)
# постеры 055…: по одному на модель (пачки exports/photos_without_poster)
for source in (REST_LIST, ROOT / "exports/web_refs/список.csv"):
    with open(source, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            if row["№"] and int(row["№"]) in cut:
                put(int(row["№"]), [row["id вагона"]])
# вручную: модели без фото — рисунок с постера номер N (модель -> номер постера)
LIKE = {"25-1236": 26}  # вагон для техуглерода РМ Рейл -> постер хоппера для цемента РМ Рейл (замечание 16.11.2026)
for v in cat["vagons"]:
    n = LIKE.get(v["model"])
    if v["id"] not in manifest and n in cut:
        manifest[v["id"]] = {"src": f"illustrations/{n:02d}.webp", "thumb": f"illustrations/thumb/{n:02d}.webp"}
        print(f"{v['model']} ({v['id']}): рисунок с постера {n:02d}")
# своего рисунка нет, но та же модель того же типа есть у другого завода — берём её рисунок
# (хоппер ВПМ-770 Трансмаша = ВПМ-770 Синара-ТМ, замечание 16.11.2026)
for v in cat["vagons"]:
    if v["id"] not in manifest:
        twin = next((x for x in cat["vagons"] if x["id"] in manifest and x["typeId"] == v["typeId"] and x["model"] == v["model"]), None)
        if twin:
            manifest[v["id"]] = manifest[twin["id"]]
            print(f"{v['model']} ({v['id']}): рисунок как у {twin['id']}")
(OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=0), encoding="utf-8")
print(f"рисунков {used}, вагонов с рисунком {len(manifest)} из {len(cat['vagons'])} -> {OUT}")
