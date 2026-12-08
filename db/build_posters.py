# -*- coding: utf-8 -*-
"""
Постеры-шаржи «тип вагона × завод» из сырых фото docs/Photo/ -> docs/Posters/.

Один постер на каждую пару (тип вагона, завод), а не на каждую модель: у
заводов общая ливрея (цвет кузова, фирменные полосы), у типов — общий силуэт.
Формат по заданию: 3:4, верхняя половина — исходное фото с мягкой
«журнальной» цветокоррекцией (фон достраивается до формата), нижняя —
минималистичная «рисованная» иллюстрация-шарж на бумаге, палитра до 4 цветов
из самого фото.

Иллюстрация рисуется процедурно (PIL + numpy): силуэт по типу вагона,
цвета — из фото (k-means по кадру, см. extract_palette), «рукотворность» —
дрожание линий, рваные края заливок, мазки кисти, зерно бумаги.

Запуск: python build_posters.py
Результат:
  docs/Posters/{тип}_{завод}.jpg                 постер целиком (1200x1600)
  docs/Posters/illustration/{тип}_{завод}.jpg    только нижняя половина (1200x800)
  docs/Posters/manifest.json                     какой постер из какого фото
"""
import json
import math
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).parent
PHOTO_DIR = BASE.parent / "docs" / "Photo"
OUT_DIR = BASE.parent / "docs" / "Posters"
MATCH_FILE = BASE / "photo_match_results.json"
CATALOG = BASE.parent / "docs" / "data" / "catalog_data.json"
FONTS = Path("C:/Windows/Fonts")

W, H = 1200, 1600          # 3:4
HALF = H // 2              # верх и низ ровно 1:1
SS = 2                     # суперсэмплинг рисунка

PAPER = (244, 239, 229)    # тёплая бумага
INK = (38, 36, 40)         # графит для линий

TYPES = {
    "T001": ("Полувагон", "poluvagon", "gondola"),
    "T002": ("Цистерна", "tsisterna", "tank"),
    "T003": ("Хоппер", "khopper", "hopper"),
    "T004": ("Платформа", "platforma", "platform"),
    "T005": ("Крытый вагон", "krytyi", "boxcar"),
    "T006": ("Изотермический", "izotermicheskii", "reefer"),
    "T007": ("Думпкар", "dumpkar", "dump"),
    "T008": ("Особый вагон", "prochie", None),
}
# «прочие» — силуэт по конкретной модели
SHAPE_BY_MODEL = {"15-289-03": "tank", "19-597": "bunker", "11-1291-01": "autorack"}

# ручные поправки после просмотра: какое фото группы брать (по умолчанию —
# самое «вытянутое», т.е. ближе к виду сбоку) и где автоматический выбор
# цветов промахнулся. Цвета взяты из кластеров k-means того же фото.
# body_rgb/accent_rgb — цвет кузова/акцента, band — крупная полоса ливреи
# (иначе акцент идёт мелкой деталью).
REP_OVERRIDE = {
    "poluvagon_altaivagon-bvsz": "Полувагоны БВРЗ 12-9780-01.jpg",
    "poluvagon_npk-ovk": "Полувагоны ОВК 12-6745.jpg",
}
PALETTE_OVERRIDE = {
    "poluvagon_zmk": {"accent_rgb": (30, 86, 70), "band": False},
    "poluvagon_zsk-kuban": {"accent_rgb": (67, 56, 70), "band": False},
    "poluvagon_rvrz": {"accent_rgb": (214, 178, 52), "band": False},
    "poluvagon_npk-uvz": {"band": True},
    "tsisterna_altaivagon": {"body_rgb": (218, 224, 224), "accent_rgb": (206, 53, 64), "band": True},
    "tsisterna_npk-ovk": {"body_rgb": (222, 219, 214), "accent_rgb": (190, 60, 52), "band": True},
    "tsisterna_npk-uvz": {"body_rgb": (40, 42, 38), "accent_rgb": (223, 217, 3), "band": True},
    "tsisterna_ntr": {"band": True},
    "khopper_altaivagon": {"band": True},
    "khopper_npk-uvz": {"band": True},
    "krytyi_altaivagon": {"body_rgb": (149, 154, 146), "accent_rgb": (205, 176, 60), "band": True},
    "izotermicheskii_zsk-kuban": {"body_rgb": (213, 220, 234), "accent_rgb": (52, 72, 170), "band": False},
    "dumpkar_npk-ovk": {"body_rgb": (202, 211, 220), "accent_rgb": (57, 105, 138), "band": True},
    "dumpkar_zmk": {"body_rgb": (54, 53, 56), "accent_rgb": (226, 198, 9), "band": True},
    "platforma_npk-uvz": {"body_rgb": (77, 139, 128), "accent_rgb": (65, 107, 99)},
    "prochie_npk-uvz": {"band": True},
    "tsisterna_zmk": {"accent_rgb": (70, 78, 86), "band": False},
    "khopper_zmk": {"accent_rgb": (24, 92, 58), "band": False},
    "dumpkar_rm-reil": {"body_rgb": (62, 64, 68), "accent_rgb": (30, 92, 170), "band": False},
}

TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p",
                     "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "iu", "ia"]))


def slug(s):
    out = "".join(TRANSLIT.get(c, c) for c in s.lower())
    return "".join(c if c.isalnum() else "-" for c in out).strip("-").replace("--", "-")


# ---------------------------------------------------------------- палитра

def rgb_to_hsl(c):
    r, g, b = (x / 255 for x in c)
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2
    s = 0 if mx == mn else (mx - mn) / (1 - abs(2 * l - 1) + 1e-9)
    return s, l * 255


def kmeans(px, k, rng, iters=14):
    C = px[rng.choice(len(px), k, replace=False)].copy()
    for _ in range(iters):
        lab = ((px[:, None, :] - C[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                C[j] = px[m].mean(0)
    return C, lab


def extract_palette(img, seed, override=None):
    """Кластеры цвета по фото и выбор: кузов, акцент, тёмный (ходовая)."""
    sw = 260
    small = img.convert("RGB").resize((sw, max(8, round(img.height * sw / img.width))), Image.BILINEAR)
    a = np.asarray(small, dtype=np.float32)
    h, w, _ = a.shape
    px = a.reshape(-1, 3)
    yy = np.repeat(np.arange(h) / h, w)
    rng = np.random.default_rng(seed)
    C, lab = kmeans(px, 9, rng)

    border = np.zeros(h * w, bool)
    border[: w * 2] = True                  # верхний край — небо/фон
    border[-w * 2:] = True                  # нижний край — земля/фон
    clusters = []
    for j in range(len(C)):
        m = lab == j
        if not m.any():
            continue
        share = m.mean()
        center = (m & (yy > 0.18) & (yy < 0.82)).mean()
        bg = (m & border).sum() / max(1, border.sum())
        s, l = rgb_to_hsl(C[j])
        clusters.append({"i": j, "c": tuple(int(v) for v in C[j]), "share": share, "center": center,
                         "bg": bg, "sat": s, "l": l})

    def is_bg(cl):
        near_white = cl["l"] > 228 and cl["sat"] < 0.25
        return near_white or cl["bg"] > 0.35

    if override and "body" in override:
        body = next(c for c in clusters if c["i"] == override["body"])
    else:
        cand = [c for c in clusters if not is_bg(c)] or clusters
        body = max(cand, key=lambda c: c["center"] * (0.85 + 0.35 * c["sat"]) * (0.45 if c["l"] < 55 and c["center"] < 0.3 else 1))

    def dist(c1, c2):
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(c1, c2)))

    accent_share = 0.0
    if override and "accent" in override:
        acl = next(c for c in clusters if c["i"] == override["accent"])
        accent, accent_share = acl["c"], acl["share"]
    else:
        mx, mn = px.max(1) / 255, px.min(1) / 255
        lum = (mx + mn) / 2
        sat = (mx - mn) / (1 - np.abs(2 * lum - 1) + 1e-6)
        bg_cols = [np.array(c["c"]) for c in clusters if is_bg(c)]
        r_, g_, b_ = (px[:, i] / 255 for i in range(3))
        hue = (np.degrees(np.arctan2(np.sqrt(3) * (g_ - b_), 2 * r_ - g_ - b_)) + 360) % 360
        sky = (hue > 185) & (hue < 230) & (lum > 0.5) & (yy < 0.55)
        grass = (hue > 65) & (hue < 160) & (yy > 0.55)
        cand = (sat > 0.45) & (lum > 0.18) & (lum < 0.92) & (yy > 0.2) & (yy < 0.92) & ~sky & ~grass
        cand &= np.sqrt(((px - np.array(body["c"])) ** 2).sum(1)) > 75
        for bc in bg_cols:
            cand &= np.sqrt(((px - bc) ** 2).sum(1)) > 45
        if cand.sum() >= max(6, 0.0004 * len(px)):
            cp = px[cand]
            Ck, labk = kmeans(cp, min(3, len(cp)), rng)
            best = np.bincount(labk, minlength=len(Ck)).argmax()
            accent = tuple(int(v) for v in Ck[best])
            accent_share = (labk == best).sum() / len(px)
        else:
            # ливрея одноцветная — акцент тёмным тоном самого кузова
            accent = tuple(int(v * 0.62) for v in body["c"])
    if override and "accent_rgb" in override:
        accent = override["accent_rgb"]
    if override and "body_rgb" in override:
        body = dict(body, c=override["body_rgb"])

    darkest = min(clusters, key=lambda c: c["l"])["c"]
    dark = tuple(int(0.45 * d + 0.55 * k) for d, k in zip(darkest, INK))
    band = (override or {}).get("band", accent_share >= 0.03)    # крупная полоса ливреи или мелкая деталь
    return {"body": body["c"], "accent": accent, "dark": dark, "band": band, "clusters": clusters}


# ---------------------------------------------------------------- верх: фото

def blur_arr(a, r):
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(r)), np.float32)


def extend_rows(a, n, rng, direction, body=None, side=False):
    """Достраивает n строк фона за краем фото (небо вверх, земля вниз):
    короткое зеркало краевых строк у шва (как отражение/продолжение фактуры),
    дальше — размытый ровный тон фона у края, без повторов и «потёков»."""
    k = max(6, min(22, a.shape[0] // 10))
    edge = a[:k] if direction == "up" else a[-k:][::-1]          # строка 0 — у шва
    flat = np.median(edge[:3].reshape(-1, 3), 0)
    cut = False
    if body is not None:
        near = np.sqrt(((edge[:3].reshape(-1, 3) - np.array(body, np.float32)) ** 2).sum(1)) < 60
        cut = near.mean() > 0.12
    if cut:                                                      # край режет вагон — уводим в светлый фон
        flat = np.array([236, 234, 229], np.float32)
    if side:
        far = flat
    elif direction == "up":
        far = flat * 0.62 + np.array([238, 236, 231], np.float32) * 0.38
    else:
        far = flat * 0.9
    src = np.empty((n, a.shape[1], 3), np.float32)
    src[:] = flat
    m = min(n, k)
    if not cut:
        src[:m] = edge[:m]
    d = np.arange(n, dtype=np.float32)[:, None, None]
    w1 = np.exp(-d / 14)
    rows = w1 * blur_arr(src, 2) + (1 - w1) * blur_arr(src, 26)
    t = np.clip(d / max(1, n), 0, 1) ** 1.3
    rows = rows * (1 - t) + far * t
    rows = rows + rng.normal(0, 1.4, rows.shape)
    return rows[::-1] if direction == "up" else rows


def compose_top(photo, rng, body=None):
    ph = photo.convert("RGB")
    s = W / ph.width
    ph = ph.resize((W, round(ph.height * s)), Image.LANCZOS)
    if ph.height > HALF * 0.9:                  # кадр выше половины: срезаем только поля сверху/снизу
        excess = ph.height - int(HALF * 0.9)
        ph = ph.crop((0, excess // 2, W, ph.height - (excess - excess // 2)))
    a = np.asarray(ph, dtype=np.float32)
    pw, phh = ph.size

    canvas = np.zeros((HALF, W, 3), np.float32)
    x0 = (W - pw) // 2
    y0 = int(HALF * 0.56 - phh / 2)
    y0 = max(0, min(HALF - phh, y0))

    # бока (если фото уже кадра) — растягиваем крайние столбцы
    if pw < W:
        at = a.transpose(1, 0, 2)
        left = extend_rows(at, x0, rng, "up", side=True).transpose(1, 0, 2) if x0 > 0 else a[:, :0]
        right = extend_rows(at, W - pw - x0, rng, "down", side=True).transpose(1, 0, 2)
        a = np.concatenate([left, a, right], 1)
    canvas[y0:y0 + phh] = a
    if y0 > 0:
        canvas[:y0] = extend_rows(a, y0, rng, "up", body)
    if y0 + phh < HALF:
        canvas[y0 + phh:] = extend_rows(a, HALF - y0 - phh, rng, "down", body)

    # шов: мягкая растушёвка в несколько пикселей
    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
    blur = np.asarray(img.filter(ImageFilter.GaussianBlur(3)), np.float32)
    for edge in (y0, y0 + phh):
        lo, hi = max(0, edge - 5), min(HALF, edge + 5)
        canvas[lo:hi] = blur[lo:hi]
    return grade(canvas, rng)


def grade(a, rng):
    """Сдержанная «журнальная» цветокоррекция: приподнятые тени, мягкие света,
    чуть тепла и меньше насыщенности, лёгкое зерно и виньетка."""
    a = a / 255.0
    lum = (a * [0.299, 0.587, 0.114]).sum(-1, keepdims=True)
    a = lum + (a - lum) * 0.86
    a = a - 0.022 * np.sin(2 * np.pi * a)              # мягкая S-кривая
    a = 0.03 + a * 0.935                               # тени вверх, света вниз
    a = a * np.array([1.018, 1.0, 0.968])              # тепло
    h, w, _ = a.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r2 = ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2) / 0.5
    a = a * (1 - 0.07 * r2)[..., None]
    a = a + rng.normal(0, 0.011, a.shape)
    return Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- низ: бумага

def make_paper(w, h, rng):
    base = np.ones((h, w, 3), np.float32) * np.array(PAPER, np.float32)
    low = rng.normal(0, 1, (h // 60 + 2, w // 60 + 2, 1)).astype(np.float32)
    low = np.asarray(Image.fromarray(((low[..., 0] + 3) * 40).clip(0, 255).astype(np.uint8))
                     .resize((w, h), Image.BICUBIC), np.float32)[..., None] / 40 - 3
    base += low * 0.9
    base += rng.normal(0, 2.6, (h, w, 1))
    img = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(int(w * h / 9000)):                # волокна
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        ang, ln = rng.uniform(0, math.pi), rng.uniform(6, 26)
        tone = int(rng.uniform(150, 215))
        d.line([(x, y), (x + math.cos(ang) * ln, y + math.sin(ang) * ln)],
               fill=(tone, tone - 6, tone - 14, int(rng.uniform(14, 34))), width=1)
    return img.filter(ImageFilter.GaussianBlur(0.35))


# ---------------------------------------------------------------- «рука»

class Hand:
    """Рисование «от руки» на суперсэмплированном слое."""

    def __init__(self, img, ox, oy, unit, rng):
        self.img, self.ox, self.oy, self.u, self.rng = img, ox, oy, unit, rng
        self.size = img.size
        self.grain = np.asarray(img, np.float32) / np.array(PAPER, np.float32)   # фактура чистой бумаги

    def P(self, x, y):
        # шарж: вагон короче и выше реального — «игрушечные» пропорции
        return (self.ox + (x - 0.5) * self.u * 0.9 + self.u * 0.5, self.oy + y * self.u * 1.12)

    def wobble(self, pts, amp, step=10, closed=False):
        pts = [self.P(*p) for p in pts]
        if closed:
            pts = pts + [pts[0]]
        out = []
        ph1, ph2 = self.rng.uniform(0, 6.28, 2)
        f1, f2 = self.rng.uniform(0.004, 0.009), self.rng.uniform(0.015, 0.03)
        dist = 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            seg = math.hypot(x2 - x1, y2 - y1)
            n = max(1, int(seg / step))
            nx, ny = (-(y2 - y1) / (seg or 1), (x2 - x1) / (seg or 1))
            for i in range(n):
                t = i / n
                dd = dist + seg * t
                off = amp * (0.7 * math.sin(dd * f1 + ph1) + 0.3 * math.sin(dd * f2 + ph2))
                out.append((x1 + (x2 - x1) * t + nx * off, y1 + (y2 - y1) * t + ny * off))
            dist += seg
        out.append(pts[-1] if not closed else out[0])
        return out

    def line(self, pts, color, width=2.2, alpha=215, closed=False, amp=4.0):
        d = ImageDraw.Draw(self.img, "RGBA")
        for k in range(2):
            p = self.wobble(pts, amp * (1 + 0.6 * k), closed=closed)
            if k:
                dx, dy = self.rng.uniform(-1.6, 1.6, 2)
                p = [(x + dx, y + dy) for x, y in p]
            wdt = max(1, round(width * SS * (1.0 if k == 0 else 0.55)))
            d.line(p, fill=color + (alpha if k == 0 else alpha // 3,), width=wdt, joint="curve")

    def fill(self, pts, color, alpha=0.93, rough=1.0, streak_dir=0.0):
        """Плоская «акриловая» заливка: рваный край, мазки, бумага просвечивает."""
        wpts = self.wobble(pts, 4.5 * rough, step=14, closed=True)
        mx, my = self.rng.uniform(-4, 4, 2)                          # краска чуть мимо контура
        wpts = [(x + mx, y + my) for x, y in wpts]
        xs, ys = [p[0] for p in wpts], [p[1] for p in wpts]
        M = 16                                                      # работаем только в рамке фигуры
        bx0, by0 = max(0, int(min(xs)) - M), max(0, int(min(ys)) - M)
        bx1, by1 = min(self.size[0], int(max(xs)) + M), min(self.size[1], int(max(ys)) + M)
        if bx1 <= bx0 or by1 <= by0:
            return
        bw, bh = bx1 - bx0, by1 - by0
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).polygon([(x - bx0, y - by0) for x, y in wpts], fill=255)
        m = np.asarray(mask.filter(ImageFilter.GaussianBlur(3.5)), np.float32) / 255
        noise = self.rng.uniform(0, 1, (bh // 6 + 1, bw // 6 + 1))
        noise = np.asarray(Image.fromarray((noise * 255).astype(np.uint8)).resize((bw, bh), Image.BICUBIC),
                           np.float32) / 255
        m = np.clip((m - 0.5 + (noise - 0.5) * 0.30 * rough) * 9 + 0.5, 0, 1)

        layer = Image.new("RGB", (bw, bh), color)
        ld = ImageDraw.Draw(layer)
        for _ in range(int(bw * bh / 2600) + 6):                    # мазки кисти
            cx, cy = self.rng.uniform(0, bw), self.rng.uniform(0, bh)
            ln = self.rng.uniform(30, 140)
            ang = streak_dir + self.rng.normal(0, 0.12)
            k = self.rng.uniform(-0.045, 0.045)
            c = tuple(int(np.clip(v * (1 + k), 0, 255)) for v in color)
            ld.line([(cx - math.cos(ang) * ln, cy - math.sin(ang) * ln),
                     (cx + math.cos(ang) * ln, cy + math.sin(ang) * ln)],
                    fill=c, width=int(self.rng.uniform(3, 9)))
        layer = layer.filter(ImageFilter.GaussianBlur(1.2))

        crop = self.img.crop((bx0, by0, bx1, by1))
        base = np.asarray(crop, np.float32)
        lay = np.asarray(layer, np.float32)
        grain = self.grain[by0:by1, bx0:bx1]                         # зерно бумаги сквозь краску
        painted = lay * np.clip(0.55 + 0.45 * grain, 0, 1.05)
        a = (m * alpha)[..., None]
        out = base * (1 - a) + painted * a
        self.img.paste(Image.fromarray(out.clip(0, 255).astype(np.uint8)), (bx0, by0))


# ---------------------------------------------------------------- силуэты

def capsule(x0, x1, cy, r, n=14):
    pts = []
    for i in range(n + 1):                          # правый торец
        a = -math.pi / 2 + math.pi * i / n
        pts.append((x1 - r * 0.55 + math.cos(a) * r * 0.55, cy + math.sin(a) * r))
    for i in range(n + 1):                          # левый торец
        a = math.pi / 2 + math.pi * i / n
        pts.append((x0 + r * 0.55 + math.cos(a) * r * 0.55, cy + math.sin(a) * r))
    return pts


def arc_top(x0, x1, y, bulge, n=10):
    return [(x0 + (x1 - x0) * i / n, y - bulge * math.sin(math.pi * i / n)) for i in range(n + 1)]


def draw_bogie(hd, xc, pal, r=0.05):
    hd.fill([(xc - 0.088, -0.083), (xc + 0.088, -0.083), (xc + 0.075, -0.047), (xc - 0.075, -0.047)],
            pal["dark"], rough=0.6)
    for dx in (-0.058, 0.058):
        cx = xc + dx
        circ = [(cx + math.cos(t) * r, -r + math.sin(t) * r) for t in np.linspace(0, 2 * math.pi, 22)[:-1]]
        hd.fill(circ, pal["dark"], rough=0.5)
        hd.line(circ, INK, 1.8, closed=True, amp=1.2)
        hub = [(cx + math.cos(t) * r * 0.32, -r + math.sin(t) * r * 0.32) for t in np.linspace(0, 2 * math.pi, 12)[:-1]]
        hd.fill(hub, PAPER, alpha=0.85, rough=0.3)


def draw_rails(hd, pal):
    hd.line([(-0.14, 0.0), (1.14, 0.0)], INK, 2.0, alpha=200, amp=1.6)
    hd.line([(-0.12, 0.014), (1.12, 0.014)], INK, 1.2, alpha=120, amp=1.6)
    for x in np.arange(-0.10, 1.12, 0.075):
        hd.line([(x, 0.02), (x + 0.012, 0.034)], INK, 1.3, alpha=90, amp=0.6)


def draw_underframe(hd, pal, x0=0.03, x1=0.97, y=-0.103):
    hd.fill([(x0, y - 0.018), (x1, y - 0.018), (x1, y), (x0, y)], pal["dark"], rough=0.5)
    for xe, s in ((x0, -1), (x1, 1)):                 # автосцепки
        hd.fill([(xe, y - 0.014), (xe + s * 0.035, y - 0.014), (xe + s * 0.035, y - 0.002), (xe, y - 0.002)],
                pal["dark"], rough=0.4)


def ribs(hd, x0, x1, y0, y1, step, alpha=70):
    for x in np.arange(x0 + step, x1 - step / 2, step):
        hd.line([(x, y0), (x, y1)], INK, 1.4, alpha=alpha, amp=1.0)


def handwheel(hd, pal, x, y, r=0.022):
    """Мелкая деталь цвета акцента — штурвальчик ручного тормоза/вентиля."""
    circ = [(x + math.cos(t) * r, y + math.sin(t) * r) for t in np.linspace(0, 6.28, 16)[:-1]]
    hd.line(circ, pal["accent"], 3.0, alpha=245, closed=True, amp=0.8)
    for k in range(3):
        a = k * math.pi / 3
        hd.line([(x - math.cos(a) * r, y - math.sin(a) * r), (x + math.cos(a) * r, y + math.sin(a) * r)],
                pal["accent"], 1.6, alpha=230, amp=0.3)


def livery(hd, pal, x, y0, y1, detail_xy, wdt=0.13, slant=0.08):
    """Отличительная черта завода: широкая диагональ ливреи — или, если
    ливрея одноцветная, мелкая цветная деталь."""
    if pal["band"]:
        diagonal_band(hd, pal, x, y0, y1, wdt=wdt, slant=slant)
    else:
        handwheel(hd, pal, *detail_xy)


def diagonal_band(hd, pal, x, y0, y1, wdt=0.07, slant=0.06):
    hd.fill([(x, y1), (x + wdt, y1), (x + wdt + slant, y0), (x + slant, y0)], pal["accent"], rough=0.8,
            streak_dir=-1.1)


def heap(hd, x0, x1, y, hgt, color):
    pts = [(x0, y)]
    n = 7
    for i in range(1, n):
        t = i / n
        pts.append((x0 + (x1 - x0) * t, y - hgt * (0.55 + 0.45 * math.sin(math.pi * t)) * (0.85 + 0.15 * (i % 2))))
    pts.append((x1, y))
    hd.fill(pts, color, rough=1.1)


def shape_gondola(hd, pal, load_kind=None):
    top = -0.318
    body = [(0.02, -0.112), (0.98, -0.112)] + arc_top(0.985, 0.015, top, 0.008)[::1]
    heap(hd, 0.07, 0.93, top + 0.006, 0.05, pal["dark"])
    hd.fill(body, pal["body"])
    livery(hd, pal, 0.52, top + 0.012, -0.118, (0.075, -0.165))
    ribs(hd, 0.02, 0.98, top + 0.012, -0.118, 0.068)
    hd.line(arc_top(0.015, 0.985, top, 0.008), INK, 2.6)
    hd.line(body, INK, 2.0, closed=True)


def shape_tank(hd, pal, load_kind=None):
    cy, r = -0.228, 0.108
    hd.fill([(0.18, -0.122), (0.27, -0.122), (0.25, cy + r * 0.6), (0.2, cy + r * 0.6)], pal["dark"], rough=0.5)
    hd.fill([(0.73, -0.122), (0.82, -0.122), (0.8, cy + r * 0.6), (0.75, cy + r * 0.6)], pal["dark"], rough=0.5)
    barrel = capsule(0.03, 0.97, cy, r)
    hd.fill(barrel, pal["body"], streak_dir=0.0)
    if pal["band"]:
        hd.fill([(0.06, cy + 0.012), (0.94, cy + 0.012), (0.94, cy + 0.034), (0.06, cy + 0.034)], pal["accent"],
                rough=0.7)
    hd.line(barrel, INK, 2.2, closed=True)
    if not pal["band"]:
        handwheel(hd, pal, 0.5, cy + r + 0.012, r=0.019)                         # сливной прибор
    dome = [(0.465, cy - r + 0.01), (0.535, cy - r + 0.01), (0.53, cy - r - 0.035), (0.47, cy - r - 0.035)]
    hd.fill(dome, pal["body"], rough=0.5)
    hd.line(dome, INK, 1.8, closed=True)
    hd.line([(0.41, cy - r - 0.006), (0.59, cy - r - 0.006)], INK, 1.6)          # площадка
    for x in (0.555, 0.578):                                                       # лестница
        hd.line([(x, cy - r - 0.004), (x, -0.118)], INK, 1.3, alpha=160, amp=0.8)
    for y in np.arange(cy - r + 0.015, -0.12, 0.03):
        hd.line([(0.555, y), (0.578, y)], INK, 1.1, alpha=150, amp=0.4)


def shape_hopper(hd, pal, load_kind=None):
    top = -0.335
    body = [(0.03, top), (0.97, top), (0.97, -0.215), (0.885, -0.13), (0.115, -0.13), (0.03, -0.215)]
    for xc in (0.33, 0.5, 0.67):
        hd.fill([(xc - 0.065, -0.135), (xc + 0.065, -0.135), (xc + 0.024, -0.098), (xc - 0.024, -0.098)],
                pal["dark"], rough=0.6)
    hd.fill([(0.03, top)] + arc_top(0.03, 0.97, top, 0.012)[1:-1] + body[1:], pal["body"])
    if pal["band"]:
        diagonal_band(hd, pal, 0.56, top + 0.012, -0.2, wdt=0.13, slant=0.06)
    ribs(hd, 0.03, 0.97, top + 0.012, -0.215, 0.11, alpha=55)
    for x in (0.2, 0.4, 0.6, 0.8):                                                 # люки
        hd.fill([(x - 0.035, top - 0.004), (x + 0.035, top - 0.004), (x + 0.03, top - 0.026), (x - 0.03, top - 0.026)],
                pal["dark"], rough=0.4)
    hd.line([(0.03, top)] + arc_top(0.03, 0.97, top, 0.012)[1:-1] + body[1:], INK, 2.1, closed=True)
    if not pal["band"]:
        for xc in (0.33, 0.67):                                                    # штурвалы разгрузочных люков
            handwheel(hd, pal, xc, -0.152, r=0.02)


def shape_platform(hd, pal, load_kind=None):
    deck = [(0.0, -0.128), (1.0, -0.128), (1.0, -0.106), (0.82, -0.106), (0.5, -0.086), (0.18, -0.106), (0.0, -0.106)]
    if load_kind == "logs":
        for i, y in enumerate((-0.15, -0.186, -0.222, -0.258)):
            x0 = 0.05 + 0.012 * (i % 2)
            hd.fill(capsule(x0, 0.95 - 0.012 * (i % 2), y, 0.017, n=6), pal["accent"], rough=0.6)
        for x in (0.04, 0.33, 0.66, 0.955):
            hd.line([(x, -0.128), (x, -0.29)], pal["dark"], 3.2, alpha=230, amp=0.8)
    elif load_kind == "coils":
        for xc in (0.3, 0.5, 0.7):
            circ = [(xc + math.cos(t) * 0.062, -0.192 + math.sin(t) * 0.062) for t in np.linspace(0, 6.28, 24)[:-1]]
            hd.fill(circ, pal["accent"], rough=0.6)
            hd.line(circ, INK, 1.8, closed=True, amp=1.0)
            inner = [(xc + math.cos(t) * 0.024, -0.192 + math.sin(t) * 0.024) for t in np.linspace(0, 6.28, 14)[:-1]]
            hd.fill(inner, PAPER, rough=0.3)
    elif load_kind == "pipes":
        for i, y in enumerate((-0.15, -0.19, -0.23)):
            hd.fill(capsule(0.03, 0.97, y, 0.019, n=6), pal["accent"], rough=0.6)
            hd.line(capsule(0.03, 0.97, y, 0.019, n=6), INK, 1.2, closed=True, amp=0.8)
    else:
        box = [(0.06, -0.13), (0.94, -0.13), (0.94, -0.335), (0.06, -0.335)]
        hd.fill(box, pal["accent"], streak_dir=1.57)
        ribs(hd, 0.06, 0.94, -0.33, -0.135, 0.035, alpha=60)
        hd.line(box, INK, 2.0, closed=True)
    hd.fill(deck, pal["body"], rough=0.7)
    hd.line(deck, INK, 2.0, closed=True)


def shape_boxcar(hd, pal, load_kind=None, x0=0.02, x1=0.98, door=True):
    top = -0.33
    body = [(x0, -0.112), (x1, -0.112), (x1, top)] + arc_top(x1, x0, top, 0.02)[1:-1] + [(x0, top)]
    hd.fill(body, pal["body"])
    ribs(hd, x0, x1, top - 0.004, -0.118, 0.06, alpha=55)
    if door:
        xm = (x0 + x1) / 2
        dr = [(xm - 0.075, -0.118), (xm + 0.075, -0.118), (xm + 0.075, top - 0.002), (xm - 0.075, top - 0.002)]
        if pal["band"]:
            diagonal_band(hd, pal, x0 + (x1 - x0) * 0.66, top + 0.004, -0.118, wdt=0.12, slant=0.07)
        hd.fill(dr, pal["body"], rough=0.6, streak_dir=1.57)
        hd.line(dr, INK, 1.8, closed=True)
        if not pal["band"]:
            handwheel(hd, pal, x0 + 0.06, -0.16)
        hd.line([(xm - 0.16, top + 0.012), (xm + 0.16, top + 0.012)], INK, 1.6, alpha=170)
    hd.line(body, INK, 2.1, closed=True)


def shape_reefer(hd, pal, load_kind=None):
    shape_boxcar(hd, pal, door=False)
    hd.fill([(0.035, -0.135), (0.13, -0.135), (0.13, -0.3), (0.035, -0.3)], pal["dark"], rough=0.5)
    for y in np.arange(-0.285, -0.145, 0.02):                                      # решётка агрегата
        hd.line([(0.045, y), (0.12, y)], PAPER, 1.3, alpha=200, amp=0.4)
    cx, cy, rr = 0.56, -0.222, 0.06                                                # снежинка
    for k in range(3):
        a = k * math.pi / 3
        hd.line([(cx - math.cos(a) * rr, cy - math.sin(a) * rr), (cx + math.cos(a) * rr, cy + math.sin(a) * rr)],
                pal["accent"], 4.2, alpha=240, amp=0.7)


def shape_dump(hd, pal, load_kind=None):
    for xc in (0.32, 0.5, 0.68):                                                   # пневмоцилиндры
        hd.fill([(xc - 0.016, -0.17), (xc + 0.016, -0.17), (xc + 0.016, -0.118), (xc - 0.016, -0.118)],
                pal["dark"], rough=0.4)
    top = -0.29
    body = [(0.045, -0.17), (0.955, -0.17), (0.975, top), (0.025, top)]
    heap(hd, 0.06, 0.94, top + 0.006, 0.055, pal["dark"])
    hd.fill(body, pal["body"])
    if pal["band"]:
        hd.fill([(0.045, -0.17), (0.955, -0.17), (0.955, -0.19), (0.045, -0.19)], pal["accent"], rough=0.6)
    ribs(hd, 0.03, 0.97, top + 0.01, -0.19, 0.075, alpha=60)
    hd.line(body, INK, 2.1, closed=True)
    if not pal["band"]:
        handwheel(hd, pal, 0.08, -0.215)


def shape_bunker(hd, pal, load_kind=None):
    cy, r = -0.25, 0.095
    for xc in (0.3, 0.5, 0.7):
        hd.fill([(xc - 0.085, cy + r * 0.5), (xc + 0.085, cy + r * 0.5), (xc, -0.112)], pal["dark"], rough=0.6)
    barrel = capsule(0.04, 0.96, cy, r)
    hd.fill(barrel, pal["body"])
    if pal["band"]:
        diagonal_band(hd, pal, 0.16, cy - r + 0.01, cy + r - 0.01, wdt=0.13, slant=0.09)
    hd.line(barrel, INK, 2.2, closed=True)
    if not pal["band"]:
        handwheel(hd, pal, 0.08, -0.17)


def shape_autorack(hd, pal, load_kind=None):
    shape_boxcar(hd, pal, x0=0.01, x1=0.495, door=False)
    shape_boxcar(hd, pal, x0=0.505, x1=0.99, door=False)
    hd.fill([(0.02, -0.22), (0.98, -0.22), (0.98, -0.236), (0.02, -0.236)], pal["accent"], rough=0.6)


SHAPES = {"gondola": shape_gondola, "tank": shape_tank, "hopper": shape_hopper, "platform": shape_platform,
          "boxcar": shape_boxcar, "reefer": shape_reefer, "dump": shape_dump, "bunker": shape_bunker,
          "autorack": shape_autorack}


def load_kind_for(kind_name):
    k = (kind_name or "").lower()
    if "лес" in k:
        return "logs"
    if "прокат" in k:
        return "coils"
    if "труб" in k:
        return "pipes"
    return None


# ---------------------------------------------------------------- низ целиком

def text_spaced(d, xy, text, font, fill, spacing):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing
    return x


def compose_bottom(shape, pal, type_name, mfr_name, model, n_models, rng, load_kind):
    paper = make_paper(W * SS, HALF * SS, rng)
    unit = 650 * SS                                     # длина вагона ~54% ширины, ~15% площади половины
    ox = (W * SS - unit) / 2
    oy = HALF * SS * 0.56
    if shape in ("bunker", "autorack", "dump"):
        oy += 0.02 * unit
    hd = Hand(paper, ox, oy, unit, rng)

    # солнце — небольшой круг цвета акцента в пустом поле
    sx, sy, sr = 0.9, -0.47, 0.045
    hd.fill([(sx + math.cos(t) * sr, sy + math.sin(t) * sr) for t in np.linspace(0, 6.28, 26)[:-1]],
            pal["accent"], alpha=0.85, rough=0.8)
    draw_rails(hd, pal)
    if shape not in ("tank", "bunker", "platform"):
        draw_underframe(hd, pal)
    elif shape == "platform":
        draw_underframe(hd, pal, y=-0.1)
    else:
        draw_underframe(hd, pal, y=-0.105)
    if shape == "autorack":
        for xc in (0.1, 0.5, 0.9):
            draw_bogie(hd, xc, pal)
    else:
        for xc in (0.165, 0.835):
            draw_bogie(hd, xc, pal)
    SHAPES[shape](hd, pal, load_kind)

    img = paper.resize((W, HALF), Image.LANCZOS)
    d = ImageDraw.Draw(img, "RGBA")
    f_title = ImageFont.truetype(str(FONTS / "georgiai.ttf"), 46)
    f_caps = ImageFont.truetype(str(FONTS / "segoeuisl.ttf"), 15)
    f_small = ImageFont.truetype(str(FONTS / "georgia.ttf"), 15)
    left, base_y = 84, HALF - 92
    text_spaced(d, (left, base_y - 70), type_name.upper(), f_caps, INK + (190,), 4.2)
    d.text((left - 2, base_y - 48), mfr_name, font=f_title, fill=INK + (235,))
    note = f"№ {model}" + (f"  ·  ещё {n_models - 1}" if n_models > 1 else "")
    tw = d.textlength(note, font=f_small)
    d.text((W - 84 - tw, base_y - 2), note, font=f_small, fill=INK + (170,))
    d.line([(left, base_y + 22), (left + 46, base_y + 22)], fill=INK + (150,), width=1)
    return img


# ---------------------------------------------------------------- сборка

def main(only=()):
    data = json.load(open(MATCH_FILE, encoding="utf-8"))
    cat = json.load(open(CATALOG, encoding="utf-8"))
    vag = {v["id"]: v for v in cat["vagons"]}
    kinds = {k["id"]: k["name"] for k in cat["vagonKinds"]}

    groups = defaultdict(list)
    for r in data["matched"]:
        v = vag[r["vagonId"]]
        groups[(v["typeId"], r["mfr"])].append(r)

    (OUT_DIR / "illustration").mkdir(parents=True, exist_ok=True)
    manifest = []
    for (type_id, mfr), items in sorted(groups.items()):
        type_name, type_slug, shape = TYPES[type_id]
        name = f"{type_slug}_{slug(mfr)}"
        if only and not any(o in name for o in only):
            continue
        seed = zlib.crc32(name.encode())
        rng = np.random.default_rng(seed)

        def aspect(r):
            with Image.open(PHOTO_DIR / r["file"]) as im:
                return im.width / im.height
        rep = next((r for r in items if r["file"] == REP_OVERRIDE.get(name)), None) or max(items, key=aspect)
        v = vag[rep["vagonId"]]
        if shape is None:
            shape = SHAPE_BY_MODEL.get(v["model"], "boxcar")
        load_kind = load_kind_for(kinds.get(v["kindId"])) if shape == "platform" else None

        photo = Image.open(PHOTO_DIR / rep["file"]).convert("RGB")
        pal = extract_palette(photo, seed, PALETTE_OVERRIDE.get(name))

        top = compose_top(photo, rng, pal["body"])
        bottom = compose_bottom(shape, pal, type_name, mfr, v["model"], len(items), rng, load_kind)
        poster = Image.new("RGB", (W, H))
        poster.paste(top, (0, 0))
        poster.paste(bottom, (0, HALF))
        poster.save(OUT_DIR / f"{name}.jpg", quality=90, optimize=True)
        bottom.save(OUT_DIR / "illustration" / f"{name}.jpg", quality=90, optimize=True)

        manifest.append({
            "file": f"{name}.jpg", "illustration": f"illustration/{name}.jpg",
            "typeId": type_id, "type": type_name, "mfr": mfr, "shape": shape,
            "sourcePhoto": rep["file"], "sourceVagonId": rep["vagonId"],
            "vagonIds": sorted(r["vagonId"] for r in items),
            "palette": {k: "#%02x%02x%02x" % pal[k] for k in ("body", "accent", "dark")},
        })
        print(f"{name}: {rep['file']}")

    mpath = OUT_DIR / "manifest.json"
    if only and mpath.exists():                 # частичная пересборка — дописываем в общий манифест
        fresh = {m["file"] for m in manifest}
        manifest += [m for m in json.load(open(mpath, encoding="utf-8")) if m["file"] not in fresh]
        manifest.sort(key=lambda m: (m["typeId"], m["mfr"]))
    json.dump(manifest, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"-> {len(manifest)} постеров в {OUT_DIR}")


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])     # можно передать подстроки имён, чтобы пересобрать только часть
