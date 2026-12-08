# Депо локомотивов (клейма из «Депо_Локомотивы.xlsx» и «Депо_от СТМ-Сервис.xlsx») -> данные свидетельств РС ФЖТ
# + «Область применения» по пунктам.
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

sys.stdout.reconfigure(encoding="utf-8")
SRC_XLSX = Path(r"C:/Users/absolute/Downloads/Депо_Локомотивы.xlsx")       # Клеймо | Холдинг | Наименование
STM_XLSX = Path(r"C:/Users/absolute/Downloads/Депо_от СТМ-Сервис.xlsx")      # Клеймо | Наименование
STM_HOLDING = "Общество с ограниченной ответственностью «СТМ-Сервис»"
REGISTRY = Path(r"D:/Projects/claude/RZD/exports/rsfgt/registry_2026-10-29.json")
OUT = Path(sys.argv[1])

reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
by_stamp = defaultdict(list)
for r in reg["rows"]:
    by_stamp[r["stamp"].lstrip("0")].append(r)

ws = openpyxl.load_workbook(SRC_XLSX).worksheets[0]
depots, holding = [], None
for stamp, hold, name in ws.iter_rows(min_row=2, max_col=3, values_only=True):
    if stamp is None:
        continue
    holding = hold or holding  # холдинг указан у первого депо группы
    depots.append((str(stamp), holding, (name or "").strip(), "Депо_Локомотивы"))
seen = {d[0]: i for i, d in enumerate(depots)}
for stamp, name in openpyxl.load_workbook(STM_XLSX).worksheets[0].iter_rows(min_row=2, max_col=2, values_only=True):
    if stamp is None:
        continue
    stamp = str(stamp).strip()
    if stamp in seen:  # уже есть в первом списке — отмечаем, что оно и в списке СТМ-Сервис
        d = depots[seen[stamp]]
        depots[seen[stamp]] = (d[0], d[1], d[2], d[3] + ", СТМ-Сервис")
        continue
    seen[stamp] = len(depots)
    depots.append((stamp, STM_HOLDING, (name or "").strip(), "СТМ-Сервис"))

one = lambda s: re.sub(r"\s+", " ", s or "").strip()
VEHICLE = r"(Тепловоз\w*|Электровоз\w*|Электропоезд\w*|Дизель-поезд\w*|Дизель-электропоезд\w*|Автомотрис\w*|Рельсов\w+ автобус\w*|Мотовоз\w*|Газотурбовоз\w*|Паровоз\w*|Моторвагонн\w+ подвижн\w+ соста\w*|Вагон\w* электропоезд\w*)"
WORK_RE = re.compile(r"(?<![А-ЯЁA-Z])(ТО|ТР|СР|КР|КРП|СР)(?:\s*-?\s*(\d+))?(?![А-ЯЁA-Z])")
SUBCONTRACT_RE = re.compile(r"\(\s*Следующие работы выполня\w+ подрядн.*", re.S | re.I)


LAT = str.maketrans("TPOCK", "ТРОСК")


def split_usage(text):
    """«Область применения» -> [(№, текст пункта)], список подрядных работ."""
    text = (text or "").replace("\r", "")
    # обозначения работ латиницей («TP-50», «TO-2») -> кириллица
    text = re.sub(r"\b(?:TP|TO|CP|KP)(?:\s*-?\s*\d+)?\b", lambda m: m.group(0).translate(LAT), text)
    sub = []
    m = SUBCONTRACT_RE.search(text)
    if m:
        body = m.group(0).strip().strip("()").strip()
        body = re.sub(r"^Следующие работы выполня\w+ подрядн\w+ организаци\w+[^:]*:?", "", body, flags=re.I)
        sub = [one(x).strip(" .;") for x in re.split(r";", body) if one(x).strip(" .;")]
        text = text[:m.start()]
    # пункт начинается с «N.» в начале строки (бывает «5.Тепловозы» без пробела и «2 Тепловозы» без точки)
    parts = re.split(r"(?:^|\n)\s*(\d{1,2})(?:\s*\.(?!\d)|\s+(?=[А-ЯЁ]))", "\n" + text)
    items = []
    if one(parts[0]).strip(". "):
        items.append(("", one(parts[0]).strip(". ")))  # первый пункт без номера («. Тепловозы …»)
    for i in range(1, len(parts), 2):
        body = parts[i + 1]
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        # подпункты «- кран машиниста;» — в одну строку через «; »
        head, subs = [], []
        for l in lines:
            (subs if l.startswith(("-", "–", "•")) else head).append(l.lstrip("-–• ").rstrip(";,. "))
        txt = one(" ".join(head)).rstrip(":")
        if subs:
            txt = f"{txt}: {'; '.join(subs)}"
        items.append((parts[i], txt.strip(". ")))
    return items, sub


def direction(txt):
    t = txt.lower().replace("ё", "е")
    # «Тепловозы …, прошедшие ТО-2» или «Техническое обслуживание ТО-2 тепловозов …» — сами локомотивы;
    # «Тяговые двигатели тепловозов …», «Колёсные пары электровозов …» — их узлы (ниже)
    if re.match(VEHICLE, txt, re.I) or (re.match(r"(техническ\w+ обслуживани|текущ\w+ ремонт|средн\w+ ремонт|капитальн\w+ ремонт)", t)
                                         and re.search(VEHICLE, txt, re.I)):
        return "Локомотивы / МВПС: ТО и ремонт"
    if re.search(r"вагон\w* пассажир|пассажирск\w* вагон", t):
        return "Пассажирские вагоны"
    if "колесн" in t:
        return "Колёсные пары"
    if re.search(r"тормозн|автотормоз|пневматич|компрессор|кран машиниста|воздухораспредел", t):
        return "Тормозное и пневматическое оборудование"
    if "автосцеп" in t:
        return "Автосцепное устройство"
    if re.search(r"электрическ\w* машин|двигател|генератор|возбудител|агрегат|якор|электрооборуд", t):
        return "Электрические машины и электрооборудование"
    if re.search(r"дизел|топливн|турбокомпрессор|форсунк", t):
        return "Дизели и топливная аппаратура"
    if re.search(r"тележ|буксов|рам\w* тележ|рессор|гасител", t):
        return "Тележки, буксы, рессорное подвешивание"
    if re.search(r"кузов|механическ\w* оборуд|демпфер|редуктор|кожух|моторно-осев", t):
        return "Механическое оборудование и кузов"
    if re.search(r"вновь изготовл|изготовлен", t):
        return "Изготовление деталей"
    if re.search(r"деталь|узл|составн", t):
        return "Детали и узлы"
    return "Прочее"


PLURAL = {"тепловоз": "Тепловозы", "электровоз": "Электровозы", "электропоезд": "Электропоезда", "дизель-поезд": "Дизель-поезда",
          "автомотрис": "Автомотрисы", "мотовоз": "Мотовозы", "газотурбовоз": "Газотурбовозы", "паровоз": "Паровозы"}


def norm_kind(word):
    w = word.lower()
    return next((v for k, v in PLURAL.items() if w.startswith(k)), word[0].upper() + word[1:])


def expand(x):
    """«2(3)ЭС5К» -> 2ЭС5К, 3ЭС5К; «(2)М62» -> М62, 2М62; «2ЭС5К (3, 4 ЭС5К)» -> 2ЭС5К, 3ЭС5К, 4ЭС5К."""
    m = re.match(r"^(\d)\(([\d,\s]+)\)(\S+)$", x)  # «2(3)ЭС5К», «2(3,4)ЭС5К»
    if m:
        return [m.group(1) + m.group(3)] + [d + m.group(3) for d in re.findall(r"\d", m.group(2))]
    m = re.match(r"^\((\d)\)(\S+)$", x)
    if m:
        return [m.group(2), m.group(1) + m.group(2)]
    m = re.match(r"^(\d)(\S+?)\s*\(([\d,\s]+)\s*\S*\)$", x)
    if m:
        return [m.group(1) + m.group(2)] + [d + m.group(2) for d in re.findall(r"\d", m.group(3))]
    return [x]


def clean_series(raw):
    raw = re.sub(r"\s+и\s+их\s+(модификаци\w*|составн\w+ част\w*)\b.*$", "", raw.strip(" ,;."))
    raw = re.sub(r"\s*в/и\b", "", raw)
    raw = re.sub(r"\b(серии|серий|тепловоз\w*|электровоз\w*)\s+", "", raw, flags=re.I)
    raw = re.sub(r"\s+с\s+дизел\w+\s+\S+", "", raw)
    # запятые внутри скобок — не разделители («2ЭС5К (3, 4 ЭС5К)»)
    chunks, depth, cur = [], 0, ""
    for ch in raw:
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and ch in ",;":
            chunks.append(cur)
            cur = ""
        else:
            cur += ch
    chunks.append(cur)
    out = []
    for c in chunks:
        c = re.sub(r"^(ТЭМ\d+)\s+(ДМ|Д|М)\b", r"\1\2", one(c))  # «ТЭМ18 ДМ» -> «ТЭМ18ДМ»
        whole = expand(c)
        # «2ТЭ10МК 2ТЭ25КМ» без запятой — две серии
        for x in (whole if len(whole) > 1 else re.split(r"\s+и\s+|\s+(?=\d?[А-ЯЁ]{2,}\d)", c)):
            x = re.sub(r"^(ВЛ|ЧС|ЭП|ТЭ|АЧ)\s+(\d)", r"\1\2", one(x).strip(" ,;."))  # «ВЛ 15» -> «ВЛ15»
            for y in expand(x):
                if y and len(y) <= 25 and re.search(r"\d|[А-ЯЁA-Z]{2}", y) and y not in out:
                    out.append(y)
    return out


def vehicle_and_series(txt):
    """«Тепловозы 2ТЭ116, ТЭМ7А, прошедшие …» или «ТО-2 тепловозов ТЭП70» -> ("Тепловозы", ["2ТЭ116", "ТЭМ7А"])."""
    m = re.match(rf"^\s*{VEHICLE}\s+(.*?)(?:,?\s+(?:прошедш|отремонтир|модернизир|с продлени|освидетельств))", txt, re.I)
    if m:
        return norm_kind(m.group(1)), clean_series(m.group(2))
    # серии после вида ПС в родительном падеже: «… ТР-1 тепловозов 2ТЭ116У, ЧМЭ3» (берём последнее упоминание)
    ms = list(re.finditer(VEHICLE, txt, re.I))
    if ms and re.search(r"обслуживани|ремонт", txt[:ms[-1].start()], re.I):
        tail = re.split(r";|\.\s", txt[ms[-1].end():])[0]
        series = clean_series(tail)
        if series:
            return norm_kind(ms[-1].group(1)), series
    return None, []


WORDS = [(r"технич\w+ обслуживани", "ТО"), (r"текущ\w+ ремонт", "ТР"), (r"средн\w+ ремонт|средним и капитальн", "СР"),
         (r"капитальн\w+ ремонт|средним и капитальн", "КР")]


def works(txt):
    out = []
    for kind, num in WORK_RE.findall(txt):
        w = f"{kind}-{num}" if num else kind
        if w not in out:
            out.append(w)
    # объём словами без обозначения («отремонтированные средним и капитальным ремонтом»)
    for pat, w in WORDS:
        if re.search(pat, txt, re.I) and not any(x == w or x.startswith(w + "-") for x in out):
            out.append(w)
    return out


rows_depot, rows_items, rows_matrix, rows_sub = [], [], [], []
for stamp, hold, name, src in depots:
    recs = by_stamp.get(stamp, [])
    rec = sorted(recs, key=lambda r: r["status"] != "Действует")[0] if recs else None
    if not rec:
        rows_depot.append([int(stamp), hold, name, src] + [""] * 10 + ["нет в реестре"])
        continue
    items, sub = split_usage(rec["usage"])
    url = f"https://rsfgt.ru/Stamps/IssuedCerts/{rec['id']}" if rec["id"] not in ("", "0") else ""
    rows_depot.append([int(stamp), hold, name, src, one(rec["org"]), rec["status"], rec["cert"], one(rec["place"]),
                       rec["reg"], rec["valid"], rec["inn"], one(rec["orgAddr"]), len(items), len(sub), url,
                       rec["usage"].replace("\r", "").strip()])
    for no, txt in items:
        kind, series = vehicle_and_series(txt)
        ws_ = works(txt) if kind else []
        rows_items.append([int(stamp), name, rec["cert"], no, direction(txt), kind or "", ", ".join(series), ", ".join(ws_), txt])
        for s in series:
            for w in ws_ or [""]:
                rows_matrix.append([int(stamp), name, no, kind, s, w])
    for i, w in enumerate(sub, 1):
        rows_sub.append([int(stamp), name, i, w])

wb = openpyxl.Workbook()
HDR = PatternFill("solid", fgColor="1F3A5F")


def sheet(ws, title, head, data, widths, wrap_cols=()):
    ws.title = title
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = HDR; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in data:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for col in wrap_cols:
        for cell in ws.iter_cols(min_col=col, max_col=col, min_row=2):
            for c in cell:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


sheet(wb.active, "Депо", ["Клеймо", "Холдинг (из файла)", "Наименование (из файла)", "Список", "Контрагент (реестр)", "Статус клейма",
      "№ свидетельства", "Адрес производства", "Дата регистрации", "Срок подтверждения", "ИНН контрагента", "Адрес контрагента",
      "Пунктов", "Подрядных работ", "Ссылка на свидетельство", "Область применения (полностью)"],
      rows_depot, [8, 26, 40, 18, 40, 12, 11, 40, 12, 12, 13, 40, 8, 9, 42, 100], wrap_cols=(16,))
sheet(wb.create_sheet(), "Пункты", ["Клеймо", "Депо", "№ свидетельства", "№ пункта", "Направление", "Вид подвижного состава",
      "Серии", "Виды работ", "Текст пункта"], rows_items, [8, 40, 11, 8, 30, 18, 45, 22, 110], wrap_cols=(7, 9))
sheet(wb.create_sheet(), "Серия × работа", ["Клеймо", "Депо", "№ пункта", "Вид подвижного состава", "Серия", "Вид работ"],
      rows_matrix, [8, 40, 8, 20, 14, 10])
sheet(wb.create_sheet(), "Подрядные работы", ["Клеймо", "Депо", "№", "Работа (выполняют подрядные организации)"],
      rows_sub, [8, 40, 5, 120], wrap_cols=(4,))
info = wb.create_sheet("Источник")
for r in [["Реестр условных номеров клеймения ФБУ «РС ФЖТ»", reg["source"]],
          ["Слепок реестра", reg["fetched"][:10]],
          ["Клейма", f"«Депо_Локомотивы.xlsx» и «Депо_от СТМ-Сервис.xlsx» (всего {len(depots)}; колонка «Список» — откуда)"],
          ["«Пункты»", "пункты 1., 2., … «Области применения»; подпункты «- …» — в той же строке через «;»"],
          ["«Направление», «Серии», «Виды работ»", "проставлены автоматически по тексту пункта — проверить выборочно"],
          ["«Серия × работа»", "одна строка на каждую пару серия + вид работ (для сводных таблиц и фильтров)"],
          ["«Подрядные работы»", "текст в скобках «Следующие работы выполняются подрядными организациями…», по «;»"]]:
    info.append(r)
info.column_dimensions["A"].width = 34; info.column_dimensions["B"].width = 100
wb.save(OUT)
print(f"депо {len(rows_depot)}, пунктов {len(rows_items)}, пар серия×работа {len(rows_matrix)}, подрядных {len(rows_sub)} -> {OUT}")
from collections import Counter
print(Counter(r[4] for r in rows_items).most_common())
print("пункты без вида ПС, но с «прошедш/отремонт»:", sum(1 for r in rows_items if not r[5] and re.search(r"прошедш|отремонт", r[8]) and r[4].startswith("Локомот")))
