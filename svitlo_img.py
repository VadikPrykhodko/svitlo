"""Картинка графика отключений: 24-часовой циферблат (Pillow)."""
import io
import math
import os
import random
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TZ = ZoneInfo("Europe/Kyiv")
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", os.path.dirname(os.path.abspath(__file__))]
DAYS = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"]
MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня",
          "серпня", "вересня", "жовтня", "листопада", "грудня"]
JOKES = [
    "Павербанк на зарядку, чайник на газ.",
    "Інтернет зникне першим. Як завжди.",
    "Свічки — це теж атмосфера.",
    "Холодильник не відкривати без потреби.",
    "Генератори Франківська вже хвилюються.",
    "Встигни помити голову.",
    "Ноутбук у 100%? Ото й воно.",
]

BG1, BG2 = (14, 16, 30), (34, 22, 54)
TEXT = (240, 242, 248)
MUTED = (150, 156, 182)
ON = (52, 199, 120)
OFF = (255, 69, 96)
MAYBE = (255, 190, 50)
ACCENT = (255, 214, 90)
RING_COLORS = [(120, 170, 255), (200, 130, 255), (90, 220, 220)]


def _font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def _slots(iv):
    s = ["on"] * 48
    for a, b, k in iv or []:
        for i in range(a // 30, b // 30):
            s[i] = k
    return s


def _ctext(d, xy, t, font, fill):
    w = d.textlength(t, font=font)
    d.text((xy[0] - w / 2, xy[1]), t, font=font, fill=fill)


def render(date_iso, groups, order, head=None, updated=None):
    S = 2
    W = 600 * S
    pad = 30 * S
    cx = W // 2
    dial_top = 150 * S
    R = 205 * S                       # внешний радиус колец
    ring_w = 34 * S
    ring_gap = 12 * S
    cards_top = dial_top + 2 * R + 70 * S
    card_h = 92 * S
    H = cards_top + len(order) * (card_h + 14 * S) + 70 * S

    # фон: вертикальный градиент + мягкое свечение
    img = Image.new("RGB", (W, H), BG1)
    g = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), BG2), img, g)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((cx - R - 40 * S, dial_top - 40 * S, cx + R + 40 * S, dial_top + 2 * R + 40 * S), fill=(60, 40, 110))
    glow = glow.filter(ImageFilter.GaussianBlur(70 * S))
    img = Image.blend(img, Image.eval(Image.merge("RGB", [a.point(lambda v: min(255, v)) for a in img.split()]), lambda v: v), 0)
    img = Image.composite(img, img, Image.new("L", (W, H), 255))
    img = Image.fromarray if False else img
    img = ImageChops_add(img, glow)
    d = ImageDraw.Draw(img)

    dt = datetime.fromisoformat(date_iso)
    # шапка
    d.text((pad, 30 * S), f"{dt.day} {MONTHS[dt.month - 1]}", font=_font(34 * S, True), fill=TEXT)
    d.text((pad, 76 * S), f"{DAYS[dt.weekday()]} · графік світла", font=_font(15 * S), fill=MUTED)
    if head:
        f = _font(13 * S, True)
        tw = d.textlength(head, font=f)
        changed = "змін" in head
        bg = (90, 60, 10) if changed else (20, 80, 55)
        fg = ACCENT if changed else (120, 240, 170)
        d.rounded_rectangle((W - pad - tw - 28 * S, 38 * S, W - pad, 68 * S), radius=15 * S, fill=bg)
        d.text((W - pad - tw - 14 * S, 44 * S), head, font=f, fill=fg)

    # циферблат
    ccy = dial_top + R
    f_h = _font(12 * S, True)
    for h in range(24):
        a = math.radians(h * 15 - 90)
        r1, r2 = R + 6 * S, R + (14 if h % 3 == 0 else 10) * S
        d.line((cx + r1 * math.cos(a), ccy + r1 * math.sin(a), cx + r2 * math.cos(a), ccy + r2 * math.sin(a)),
               fill=MUTED if h % 3 == 0 else (80, 84, 110), width=2 * S)
        if h % 3 == 0:
            rl = R + 30 * S
            t = f"{h:02d}"
            tw = d.textlength(t, font=f_h)
            d.text((cx + rl * math.cos(a) - tw / 2, ccy + rl * math.sin(a) - 8 * S), t, font=f_h, fill=MUTED)

    for gi, grp in enumerate(order):
        ro = R - gi * (ring_w + ring_gap)
        ri = ro - ring_w
        box = (cx - ro, ccy - ro, cx + ro, ccy + ro)
        slots = _slots(groups.get(grp))
        for i, k in enumerate(slots):
            col = {"on": ON, "off": OFF, "maybe": MAYBE}[k]
            if k == "on":
                col = tuple(int(c * 0.55) for c in col)  # «свет есть» приглушённо, отключения ярко
            a1 = i * 7.5 - 90 + 0.6
            a2 = (i + 1) * 7.5 - 90 - 0.6
            d.pieslice(box, a1, a2, fill=col)
        # вырезаем внутренность
        d.ellipse((cx - ri, ccy - ri, cx + ri, ccy + ri), fill=_bg_at(img, cx, ccy))
        # подпись кольца
        lab = grp
        fl = _font(11 * S, True)
        lw = d.textlength(lab, font=fl)
        ly = ccy - ro + (ring_w - 14 * S) / 2
        d.rounded_rectangle((cx - lw / 2 - 6 * S, ly - 2 * S, cx + lw / 2 + 6 * S, ly + 15 * S), radius=7 * S,
                            fill=(20, 20, 36))
        d.text((cx - lw / 2, ly - 1 * S), lab, font=fl, fill=RING_COLORS[gi % 3])

    # центр: стрелка «зараз» или итог
    now = datetime.now(TZ)
    inner = R - len(order) * (ring_w + ring_gap)
    if now.date().isoformat() == date_iso:
        m = now.hour * 60 + now.minute
        a = math.radians(m / 4 - 90)
        x2, y2 = cx + (R + 4 * S) * math.cos(a), ccy + (R + 4 * S) * math.sin(a)
        d.line((cx, ccy, x2, y2), fill=ACCENT, width=4 * S)
        d.ellipse((x2 - 7 * S, y2 - 7 * S, x2 + 7 * S, y2 + 7 * S), fill=ACCENT)
        d.ellipse((cx - inner + 8 * S, ccy - inner + 8 * S, cx + inner - 8 * S, ccy + inner - 8 * S),
                  fill=(22, 20, 40), outline=(70, 60, 110), width=2 * S)
        d.ellipse((cx - 6 * S, ccy - 6 * S, cx + 6 * S, ccy + 6 * S), fill=ACCENT)
        _ctext(d, (cx, ccy - 52 * S), "зараз", _font(13 * S), MUTED)
        _ctext(d, (cx, ccy - 34 * S), f"{now:%H:%M}", _font(30 * S, True), TEXT)
        st = [_slots(groups.get(gname))[m // 30] for gname in order]
        y = ccy + 10 * S
        for gname, k in zip(order, st):
            t = f"{gname}  " + ("💡 є" if k == "on" else "немає" if k == "off" else "можливо")
            t = f"{gname} · " + ("є світло" if k == "on" else "без світла" if k == "off" else "можливо")
            _ctext(d, (cx, y), t, _font(13 * S, True), ON if k == "on" else OFF if k == "off" else MAYBE)
            y += 20 * S
    else:
        d.ellipse((cx - inner + 8 * S, ccy - inner + 8 * S, cx + inner - 8 * S, ccy + inner - 8 * S),
                  fill=(22, 20, 40), outline=(70, 60, 110), width=2 * S)
        _ctext(d, (cx, ccy - 40 * S), "⚡", _font(40 * S), ACCENT)
        _ctext(d, (cx, ccy + 14 * S), f"{dt:%d.%m}", _font(22 * S, True), TEXT)

    # карточки
    y = cards_top
    for gi, grp in enumerate(order):
        iv = groups.get(grp)
        d.rounded_rectangle((pad, y, W - pad, y + card_h), radius=20 * S, fill=(26, 24, 46),
                            outline=(55, 50, 90), width=1 * S)
        col = RING_COLORS[gi % 3]
        d.rounded_rectangle((pad + 18 * S, y + 18 * S, pad + 24 * S, y + card_h - 18 * S), radius=3 * S, fill=col)
        d.text((pad + 38 * S, y + 14 * S), grp, font=_font(26 * S, True), fill=TEXT)
        if iv is None:
            summ, sc = "немає даних", MUTED
        elif not iv:
            summ, sc = "світло весь день 🎉".replace(" 🎉", ""), ON
        else:
            off = sum(b - a for a, b, k in iv if k == "off") / 60
            summ, sc = f"−{off:g} год".replace(".", ","), OFF
        fs = _font(18 * S, True)
        d.text((W - pad - 20 * S - d.textlength(summ, font=fs), y + 20 * S), summ, font=fs, fill=sc)
        tx = pad + 38 * S
        fi = _font(15 * S, True)
        for a, b, k in iv or []:
            t = f"{a // 60:02d}:{a % 60:02d}–{b // 60:02d}:{b % 60:02d}"
            tw = d.textlength(t, font=fi)
            c = OFF if k == "off" else MAYBE
            d.rounded_rectangle((tx, y + 54 * S, tx + tw + 20 * S, y + 78 * S), radius=12 * S,
                                fill=tuple(int(v * 0.25) for v in c))
            d.text((tx + 10 * S, y + 57 * S), t, font=fi, fill=c)
            tx += tw + 30 * S
        y += card_h + 14 * S

    # подвал
    joke = random.Random(date_iso + str(head)).choice(JOKES)
    fj = _font(13 * S)
    d.text((pad, y + 10 * S), joke, font=fj, fill=MUTED)
    if updated:
        u = f"оновлено {updated}"
        d.text((W - pad - d.textlength(u, font=fj), y + 10 * S), u, font=fj, fill=(110, 114, 140))

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def ImageChops_add(a, b):
    from PIL import ImageChops
    return ImageChops.add(a, b)


def _bg_at(img, x, y):
    return img.getpixel((int(x), int(y)))
