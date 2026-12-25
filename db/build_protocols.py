"""python db/build_protocols.py [папка с PDF] [HTML с решениями КВХ]"""
import hashlib
import os
import json
import re
import shutil
import sys
from pathlib import Path
import pymupdf

out = Path(__file__).resolve().parents[1] / "docs/protocols"
out.mkdir(exist_ok=True)
# Рукопись, сверена со страницей 50. Подпись не индексируем.
manual = {"kvh65.pdf": {50: "Особое мнение делегации Республики Узбекистан. Пункт 32 п.п. 32.2.1. — Не участвуем в работе шифр 2.2.20. Пункт 37 не согласовываем п.пункт 37.3. Руководитель делегации Э. Ахмедов. 29.03.2018"}}
if len(sys.argv) > 2:
    html = Path(sys.argv[2]).read_text(encoding="utf-8-sig")
    data = json.loads(html.split('id="data">', 1)[1].split('</script>', 1)[0])
    decisions = [[r["n"], r["page"], r["u"] or r["p"], r["title"], r["text"], r.get("ctx")] for r in data["records"]]
    (out/"decisions.json").write_text(json.dumps(decisions, ensure_ascii=False), encoding="utf8")
docs = []
for p in sorted((Path(sys.argv[1]) if len(sys.argv)>1 else out).rglob("*.pdf")):
    kind = "КВХ" if "квх" in p.name.lower() else "СЖД"
    n = int(re.search(r'\d+', p.name)[0])
    file = ("kvh" if kind=="КВХ" else "sjd") + str(n) + ".pdf"
    if p.resolve() != out/file:
        shutil.copyfile(p, out/file)
    with pymupdf.open(p) as pdf:
        pages, ocr = [], []
        for page in pdf:
            text = page.get_text().strip()
            if len(text)<15 or any(pymupdf.Rect(img["bbox"]).get_area()>page.rect.get_area()*.45 for img in page.get_image_info()):
                layer = page.get_textpage_ocr(language="rus", full=True, dpi=180,
                                              tessdata=os.environ["TESSDATA_PREFIX"])
                scanned = page.get_text(textpage=layer).strip()
                if len(scanned)>len(text):
                    text = scanned
                    ocr.append(page.number+1)
            pages.append(manual.get(file, {}).get(page.number+1, text))
    if len(sys.argv)>2 and kind=="КВХ":
        ref = next(x for x in data["protocols"] if x["n"]==n)
        if ref["sha256"] != hashlib.sha256(p.read_bytes()).hexdigest():
            print("Check", n)
        year = ref["year"]
    else:
        match = re.search(r'20[012]\d', pages[0])
        year = int(match[0]) if match else None
    if not year or any(len(x)<15 for x in pages):
        print(file,year,[i+1 for i,x in enumerate(pages) if len(x)<15])
    docs.append(dict(kind=kind,n=n,year=year,file=file,pages=pages,ocr=ocr))
assert len({d["file"] for d in docs}) == len(docs)
(out/"pages.json").write_text(json.dumps(docs,ensure_ascii=False), encoding="utf8")
index = [dict(kind=d["kind"], n=d["n"], year=d["year"], file=d["file"], count=len(d["pages"])) for d in docs]
(out/"index.json").write_text(json.dumps(index,ensure_ascii=False), encoding="utf8")
print(len(docs),sum(len(d["pages"]) for d in docs))
