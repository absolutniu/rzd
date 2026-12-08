# Реестр клеймения rsfgt.ru (выгрузка registry_all.json) -> сравнение с depots / depot_competencies нашей базы.
# Результат: exports/rsfgt_сверка_депо.xlsx (ничего в базе не меняет).
import json, re, sqlite3, sys
from collections import defaultdict
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent
DB = Path("D:/Projects/claude/RZD/db/rzd.db")
OUT = Path("D:/Projects/claude/RZD/exports/rsfgt_сверка_депо.xlsx")
reg = json.loads((HERE / "registry_2026-10-29.json").read_text(encoding="utf-8"))
rows = reg["rows"]
norm = lambda s: str(s or "").lstrip("0")
by_stamp = defaultdict(list)
for r in rows:
    by_stamp[norm(r["stamp"])].append(r)

c = sqlite3.connect(DB)
depots = [dict(zip([d[0] for d in c.execute("select * from depots").description], r)) for r in c.execute("select * from depots")]
hold = dict(c.execute("select id, short_name from repair_holdings"))
rail = dict(c.execute("select id, name from railways"))
tname = dict(c.execute("select id, name from vagon_types"))
kname = dict(c.execute("select id, name from vagon_kinds"))
rname = dict(c.execute("select id, name from repair_types"))
have = defaultdict(set)
for d, rt, t, k in c.execute("select depot_id, repair_type_id, vagon_type_id, vagon_kind_id from depot_competencies"):
    have[d].add((rt, t, k))
HOLD_INN = {"RH001": "7705845722", "RH002": "7708737490", "RH003": "7708737500"}

# ---- разбор «Области применения» ----
# (шаблон по пункту перечня) -> (тип, род); None-род = «весь тип»; строковый род не из справочника = нет такого рода
KIND_RULES = [
    (r"хоппер\w*[- ]?дозатор|дозатор", ("T003", "ST011")),
    (r"хоппер.*(углерод|сажи)", ("T008", "ST018")),
    (r"хоппер.*зерн", ("T003", "ST008")),
    (r"хоппер.*(минеральн|удобрен|апатит)", ("T003", "ST009")),
    (r"хоппер.*цемент", ("T003", "ST010")),
    (r"хоппер.*(окатыш|агломерат)", ("T003", "ST012")),
    (r"хоппер", ("T003", "(другой хоппер)")),
    (r"(шести|6-?ти)\s*осн\w*.*(думпкар|самосвал)|(думпкар|самосвал).*(33-5170|шести)", ("T007", "ST020")),
    (r"думпкар|самосвал", ("T007", "ST019")),
    (r"полувагон.*щеп", ("T001", "ST003")),
    (r"полувагон.*(рулон|кокс|технологическ)", ("T001", "(спец. полувагон)")),
    (r"полувагон", ("T001", None)),
    (r"цистерн.*(сжиж|углевод|углерод\w* газ|пропан|аммиак|бутан)", ("T002", "ST005")),
    (r"цистерн.*(пищев|молок|вин|масл|спирт|паток|сок)", ("T002", "ST007")),
    (r"цистерн.*(кислот|химич|меланж|метанол|азотн|сод|пек|бензол|щелоч|серн|фосфорн|каустик|коксохим)", ("T002", "ST006")),
    (r"цистерн.*(нефт|бензин|мазут|вязк|светл|темн)|нефтебензин", ("T002", "ST004")),
    (r"цистерн", ("T002", "(другая цистерна)")),
    (r"платформ.*(фитинг|контейнер)|фитингов", ("T004", "ST013")),
    (r"платформ.*(лес|хлыст)", ("T004", "ST014")),
    (r"платформ.*(лист|рулон|стал|прокат|металл)", ("T004", "ST016")),
    (r"платформ.*труб", ("T004", "ST017")),
    (r"платформ.*(автомоб|двухъярус)", ("T004", "(для автомобилей)")),
    (r"универсальн\w* платформ|платформ\w* универсальн", ("T004", "ST015")),
    (r"платформ", ("T004", "(другая платформа)")),
    (r"(термос|изотерм|рефрижератор)", ("T006", None)),
    (r"крыт.*(автомоб)", ("T005", "(для автомобилей)")),
    (r"(легковесн|цмгв|цельнометалл)", ("T005", "(для легковесных грузов)")),
    (r"крыт.*(глинозем|алюмин)", ("T005", "(для глинозёма)")),
    (r"крыт", ("T005", None)),
    (r"транспортер", ("T008", "(транспортер)")),
    (r"весоповер", ("T008", "(весоповерочный)")),
]
MODEL_RE = re.compile(r"\b\d{2}-\d{3,4}(?:-\d{2})?[а-яa-z]?\b", re.I)


def repair_types(head):
    h = head.lower()
    out = []
    if "текущ" in h and "отцеп" in h:
        out += [f"RT00{2 + int(n)}" for n in sorted(set(re.findall(r"тр[\s-]*([123])", h)))]
    else:
        if "деповск" in h: out.append("RT001")
        if "капитальн" in h: out.append("RT002")
    return out


def parse_usage(text):
    """-> (competencies, services, other) из текста «Область применения»."""
    text = text.replace("\r", "")
    # склеиваем строки-продолжения («модели\n19-9870») в предыдущую
    lines = []
    for ln in [x.strip() for x in text.split("\n") if x.strip()]:
        if lines and not re.match(r"^(\d+\s*\.|-|–|\.)", ln) and not re.match(r"^(Колесн|Вагон)", ln):
            lines[-1] += " " + ln
        else:
            lines.append(ln)
    comps, services, other = [], [], []
    head, rts, axle, mode = "", [], None, None
    for ln in lines:
        m = re.match(r"^(?:(\d+)\s*\.|\.)\s*(.*)$", ln)
        if m or re.match(r"^(Колесн|Вагон)", ln):
            body = m.group(2) if m else ln
            head = body
            low = body.lower()
            ax = re.search(r"осев\w* нагрузк\w*\s*([\d,\.]+)", low)
            axle = ax.group(1).replace(".", ",") if ax else None
            if re.search(r"колесн\w* пар|подшипник|буксов", low):
                mode = "service"; services.append(body.rstrip(":;.")); continue
            if re.search(r"вновь изготовл|модерниз|продлени|установка|датчик", low) or "отремонтир" not in low:
                mode = "other"; other.append(body.rstrip(":;.")); continue
            rts = repair_types(body)
            mode = "comp"
            if ":" not in body or not body.split(":", 1)[1].strip(" ;.") == "" and "отцеп" in low:
                # пункт без перечня («...текущим отцепочным ремонтом в объёме ТР-2») = все грузовые
                if ":" not in body.rstrip(":"):
                    for rt in rts:
                        comps.append(dict(rt=rt, t="ALL", k=None, axle=axle, models="", text=body.rstrip(";.")))
                    mode = None
            continue
        item = ln.lstrip("-– ").strip(" ;.,")
        if mode == "service":
            services[-1] += " / " + item; continue
        if mode == "other":
            other[-1] += " / " + item; continue
        if mode != "comp" or not item:
            continue
        low = item.lower()
        hit = next((tk for pat, tk in KIND_RULES if re.search(pat, low)), None)
        models = ", ".join(sorted(set(MODEL_RE.findall(item))))
        for rt in rts:
            comps.append(dict(rt=rt, t=hit[0] if hit else None, k=hit[1] if hit else None, axle=axle, models=models, text=item))
    return comps, services, other


def label(t, k):
    if t == "ALL": return "все грузовые вагоны"
    if not t: return "?"
    if k is None: return f"{tname[t]} / весь тип"
    return f"{tname[t]} / {kname.get(k, k)}"


# ---- сверка ----
summary, new_rows, missing_rows, odd_rows, svc_rows, req_rows = [], [], [], [], [], []
for d in depots:
    stamp = d["stamp_code"] or ("1082" if d["name"] == "ВРЗ Тюмень" else None)
    cands = by_stamp.get(norm(stamp), []) if stamp else []
    city = re.sub(r"^(ВРД|ВРЗ|ВЧДр|РВД|ВРП|ВКМ)\s+", "", d["name"]).split("-")[0].split()[0][:5].lower()
    lat = str.maketrans("apeocxyk", "арeосхук"); rec = next((r for r in cands if city in r["org"].lower().translate(lat) or city in r["place"].lower().translate(lat)), None)
    note = ""
    if not stamp:
        note = "клейма нет в базе"
    elif not cands:
        note = "клеймо не найдено в реестре"
    elif not rec:
        rec = cands[0]
        note = f"под клеймом {stamp} в реестре другое предприятие: {rec['org'][:80]}"
        alt = [r for r in rows if r["inn"] == HOLD_INN.get(d["holding_id"]) and city in (r["org"] + r["place"]).lower() and r["status"] == "Действует"]
        if alt:
            note += f"; возможно, клеймо {norm(alt[0]['stamp'])} ({alt[0]['org'][:60]})"
        rec = None
    if d["name"] == "ВРЗ Тюмень" and rec:
        note = "клейма нет в базе; в реестре найдено 1082"
    comps, services, other = parse_usage(rec["usage"]) if rec else ([], [], [])
    certset = set()
    n_new = n_conf = n_tr = n_odd = 0
    seen = set()
    for x in comps:
        key = (x["rt"], x["t"], x["k"])
        if key in seen: continue
        seen.add(key)
        if x["t"] == "ALL":
            n_tr += 1
            new_rows.append([d["id"], d["name"], rname[x["rt"]], "все грузовые вагоны", "", x["axle"] or "", "", "ТР в базе нет ни у одного депо", x["text"]])
            continue
        if x["t"] is None or (x["k"] and x["k"] not in kname):
            n_odd += 1
            odd_rows.append([d["id"], d["name"], rname[x["rt"]], tname.get(x["t"], "?"), x["k"] or "", x["axle"] or "", x["models"], x["text"]])
            continue
        certset.add(key)
        if key in have[d["id"]]:
            n_conf += 1
        else:
            n_new += 1
            hint = "только модели (25 тс)" if x["axle"] == "25,0" and x["models"] else ""
            new_rows.append([d["id"], d["name"], rname[x["rt"]], tname[x["t"]], kname.get(x["k"], "весь тип") if x["k"] else "весь тип", x["axle"] or "", x["models"], hint, x["text"]])
    n_miss = 0
    if rec:
        for key in sorted(have[d["id"]] - certset, key=str):
            n_miss += 1
            missing_rows.append([d["id"], d["name"], rname[key[0]], label(key[1], key[2])])
        for s in services:
            svc_rows.append([d["id"], d["name"], s])
        for s in other:
            svc_rows.append([d["id"], d["name"], "[не ремонт] " + s])
        # реквизиты
        for fld, base, regv in [("ИНН", d["inn"], rec["inn"]), ("Адрес производства", d["address"], rec["place"]), ("Дата регистрации", d["registration_date"], rec["reg"])]:
            if (base or "") != (regv or ""):
                req_rows.append([d["id"], d["name"], fld, base or "", regv or ""])
    summary.append([d["id"], hold.get(d["holding_id"], d["holding_id"]), d["name"], rail.get(d["railway_id"], ""), stamp or "",
                    rec["status"] if rec else "", rec["cert"] if rec else "", rec["reg"] if rec else "", rec["valid"] if rec else "",
                    rec["inn"] if rec else "", len(have[d["id"]]), n_conf, n_new, n_miss, n_tr, n_odd, len(services), note,
                    f"https://rsfgt.ru/Stamps/IssuedCerts/{rec['id']}" if rec and rec["id"] != "0" else ""])

# ---- Excel ----
wb = Workbook()
HDR = PatternFill("solid", fgColor="1F3A5F")


def sheet(ws, title, head, data, widths):
    ws.title = title
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = HDR; cell.alignment = Alignment(wrap_text=True, vertical="top")
    for r in data:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


sheet(wb.active, "Сводка", ["ID", "Холдинг", "Депо", "Дорога", "Клеймо", "Статус клейма", "№ свид.", "Дата рег.", "Срок подтв.", "ИНН (реестр)",
      "Компетенций в базе", "Подтверждено", "Новых", "Нет в свидетельстве", "ТР (новое)", "Нераспознано / нет рода", "Пунктов по КП и др.", "Замечание", "Ссылка"],
      summary, [6, 18, 30, 18, 8, 12, 10, 11, 11, 12, 10, 10, 8, 10, 8, 10, 10, 60, 45])
sheet(wb.create_sheet(), "Новые компетенции", ["ID", "Депо", "Ремонт", "Тип", "Род", "Ось, тс", "Модели", "Примечание", "Строка свидетельства"], new_rows, [6, 30, 18, 24, 28, 7, 30, 22, 90])
sheet(wb.create_sheet(), "Нет в свидетельстве", ["ID", "Депо", "Ремонт", "Тип / род в базе"], missing_rows, [6, 30, 18, 60])
sheet(wb.create_sheet(), "Нет рода в справочнике", ["ID", "Депо", "Ремонт", "Тип", "Что в свидетельстве", "Ось, тс", "Модели", "Строка свидетельства"], odd_rows, [6, 30, 18, 24, 26, 7, 30, 90])
sheet(wb.create_sheet(), "КП и прочее", ["ID", "Депо", "Пункт свидетельства"], svc_rows, [6, 30, 150])
sheet(wb.create_sheet(), "Реквизиты", ["ID", "Депо", "Поле", "В базе", "В реестре"], req_rows, [6, 30, 20, 60, 60])
OUT.parent.mkdir(exist_ok=True)
wb.save(OUT)

# ---- консольная сводка ----
print("депо:", len(summary), "| с записью в реестре:", sum(1 for s in summary if s[5]))
print("статусы:", {k: sum(1 for s in summary if s[5] == k) for k in {s[5] for s in summary}})
print("подтверждено:", sum(s[11] for s in summary), "| новых:", len(new_rows) - sum(s[14] for s in summary), "| ТР:", sum(s[14] for s in summary),
      "| нет в свид.:", len(missing_rows), "| нет рода:", len(odd_rows), "| КП/прочее:", len(svc_rows))
for h in sorted({s[1] for s in summary}):
    ss = [s for s in summary if s[1] == h]
    print(f"  {h}: в базе {sum(s[10] for s in ss)}, подтв. {sum(s[11] for s in ss)}, новых {sum(s[12] for s in ss)}, нет в свид. {sum(s[13] for s in ss)}")
print("замечания:")
for s in summary:
    if s[17]: print("  ", s[0], s[2], "—", s[17])
from collections import Counter
print("нет рода:", Counter(r[4] or r[3] for r in odd_rows).most_common())
print("неразобрано (тип ?):", [r[7][:70] for r in odd_rows if r[3] == "?"][:15])
