"""История моделей вагонов: решения Комиссии вагонного хозяйства (КВХ) -> docs/data/kvh.json.

Вход: sources/kvh_decisions.xlsx («6-1_Связка_Вагоны - ТУ, ИИ КВХ»), лист «Вагон - ТУ - реш КВХ»: решение КВХ
(заседание, даты, пункт протокола, документ, суть, мин. масса тары, код СМГР, годы выпуска, статус, пояснения).

На вагон:
  codes  — коды модели в СМГР: изготовитель, год начала и снятия с производства (из решений с этим кодом);
  events — решения, по заседанию от новых к старым. Строки одного пункта протокола с одинаковой сутью
           (без скобок) — одно событие со списком изготовителей и кодов: КВХ часто одним пунктом вносит
           параметр сразу для 7 изготовителей модели.
Мин. масса тары в эксплуатации по коду СМГР (codes[].tare): из sources/min_tare.xlsx, для кодов, которых
там нет, — из последнего решения КВХ с этим кодом.
Разработчик и изготовитель берутся из скобок в тексте решения: «(разработчик X, изготовитель Y)»,
«(разработчик и изготовитель X)».

Сайт подгружает файл лениво — в карточке вагона, блок «История модели». Запуск: python build_kvh.py
"""
import json
import re
from collections import OrderedDict, defaultdict
from pathlib import Path

import openpyxl

BASE = Path(__file__).parent
SRC = BASE / "sources" / "kvh_decisions.xlsx"
# «Вагон - ТУ - СМГР»: ID вагона, модель, ТУ, код модели СМГР, Min. масса тары в эксплуатации (т | «нет» | «нет в СМГР»)
TARE_SRC = BASE / "sources" / "min_tare.xlsx"
OUT = BASE.parent / "docs" / "data" / "kvh.json"
MONTHS = {m: i for i, m in enumerate(["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
                                      "сентября", "октября", "ноября", "декабря"], 1)}
PARTY_RE = re.compile(r"\(([^()]*(?:разработчик|изготовитель|производитель)[^()]*)\)")


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def parties(text):
    """(текст без скобок с участниками, разработчик, изготовитель)."""
    dev = maker = None
    for m in PARTY_RE.finditer(text):
        p = clean(m.group(1))
        both = re.match(r"разработчик\s+и\s+(?:изготовитель|производитель)\s+(.+)", p)
        if both:
            dev = maker = both.group(1).strip()
            continue
        d = re.search(r"разработчик\s+(.+?)(?:,\s*(?:изготовитель|производитель)|$)", p)
        mk = re.search(r"(?:изготовитель|производитель)\s+(.+)$", p)
        dev = d.group(1).strip() if d else dev
        maker = mk.group(1).strip() if mk else maker
    return clean(PARTY_RE.sub("", text)).rstrip(" .;:"), dev, maker


def kind_of(doc, text):
    d, t = doc.lower(), text.lower()
    if d.startswith("технические условия"):
        return "tu"                     # согласование ТУ
    if "извещени" in d:
        return "notice"                 # извещение об изменении ТУ
    if "цветограф" in d:
        return "paint"
    if "классификатор" in d:
        return "class"
    if "нового изготовителя" in t:
        return "maker"                  # новый изготовитель модели
    if "новых моделей" in d or t.startswith("внесение модели"):
        return "smgr_new"               # модель внесена в СМГР
    return "smgr"                       # изменение в СМГР


def num(v):
    if v in (None, "", "нет", 0, "0"):
        return None
    try:
        return round(float(str(v).replace(",", ".")), 2)
    except ValueError:
        return None


def main():
    wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
    ws = wb["Вагон - ТУ - реш КВХ"]
    by_vagon = defaultdict(list)
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r[0]:
            continue
        vid, model, sess, dates, item, doc, text, tare, code, y0, y1, status, note = (list(r) + [None] * 13)[:13]
        text_raw = clean(text)
        body, dev, maker = parties(str(text or ""))
        new_maker = re.search(r"нового изготовителя:\s*(.+?)(?:\s*\(|$)", text_raw)
        if new_maker and not maker:
            maker = new_maker.group(1).strip()
        dates = clean(dates)
        year = int(re.findall(r"(\d{4})", dates)[-1]) if re.findall(r"(\d{4})", dates) else None
        month = next((i for m, i in MONTHS.items() if m in dates), 0)
        by_vagon[str(vid).strip()].append({
            "n": int(sess) if str(sess).strip().isdigit() else None, "date": dates, "year": year, "month": month,
            "item": clean(item).rstrip("."), "doc": clean(doc), "kind": kind_of(clean(doc), body),
            "text": body, "dev": dev, "maker": maker, "tare": num(tare),
            "code": str(code).strip() if num(code) else None,
            "from": int(y0) if num(y0) else None, "to": int(y1) if num(y1) else None,
            "status": "no" if status and "не" in str(status).lower() else ("ok" if status else None),
            "note": clean(note) or None,
        })

    # мин. масса тары по коду СМГР (файл «Вагон - ТУ - СМГР») и код самого вагона
    tare_by_code, own_code = {}, {}
    if TARE_SRC.exists():
        for r in openpyxl.load_workbook(TARE_SRC, read_only=True, data_only=True).worksheets[0].iter_rows(min_row=2, values_only=True):
            if not r[0] or not num(r[3]):
                continue
            own_code[str(r[0]).strip()] = str(r[3]).strip()
            if num(r[4]):
                tare_by_code[str(r[3]).strip()] = num(r[4])

    out = {}
    for vid, rows in by_vagon.items():
        # коды СМГР: изготовитель и годы выпуска
        codes = OrderedDict()
        for r in sorted(rows, key=lambda r: (r["n"] or 0)):
            if not r["code"]:
                continue
            c = codes.setdefault(r["code"], {"code": r["code"], "maker": None, "from": None, "to": None})
            c["maker"] = r["maker"] or c["maker"]
            c["from"] = r["from"] or c["from"]
            c["to"] = r["to"] or c["to"]
        # события: один пункт протокола с одной сутью — одно событие
        ev = OrderedDict()
        for r in rows:
            key = (r["n"], r["item"], r["doc"], r["text"], r["status"])
            e = ev.get(key)
            if not e:
                e = ev[key] = {k: r[k] for k in ("n", "date", "year", "month", "item", "doc", "kind", "text", "dev", "status", "note")}
                e["makers"] = []
                e["tare"] = r["tare"]
            if r["maker"] or r["code"] or r["from"] or r["to"]:
                m = {"name": r["maker"], "code": r["code"], "from": r["from"], "to": r["to"]}
                if m not in e["makers"]:
                    e["makers"].append(m)
            e["dev"] = e["dev"] or r["dev"]
            e["note"] = e["note"] or r["note"]
            if r["tare"] is not None and e["tare"] != r["tare"]:
                e["tare"] = e["tare"] if e["tare"] is not None else r["tare"]
        events = sorted(ev.values(), key=lambda e: (-(e["n"] or 0), [-int(x) for x in re.split(r"\D+", e["item"] or "") if x]))  # внутри заседания — пункты по убыванию
        for e in events:  # компактнее: пустые поля не пишем
            for k in [k for k, v in e.items() if v in (None, [], "")]:
                del e[k]
        if own_code.get(vid) and own_code[vid] not in codes:   # код вагона есть в СМГР, но в решениях КВХ не упомянут
            codes[own_code[vid]] = {"code": own_code[vid], "maker": None, "from": None, "to": None}
        for c in codes.values():
            c["tare"] = tare_by_code.get(c["code"]) or next(
                (e["tare"] for e in events if e.get("tare") and any(m.get("code") == c["code"] for m in e.get("makers", []))), None)
        out[vid] = {"codes": sorted(codes.values(), key=lambda c: (c["from"] or 9999, int(c["code"]))), "events": events}

    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n_ev = sum(len(v["events"]) for v in out.values())
    print(f"моделей {len(out)}, событий {n_ev} (из {sum(len(r) for r in by_vagon.values())} строк), "
          f"{OUT.stat().st_size // 1024} КБ -> {OUT}")


if __name__ == "__main__":
    main()
