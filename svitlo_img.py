"""Картинка графіка відключень: соковиті кольори, зелений = світло є, червоний = немає. 16:9 під Telegram."""
import io
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

TZ = ZoneInfo("Europe/Kyiv")
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", os.path.dirname(os.path.abspath(__file__))]
DAYS = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"]
MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня",
          "серпня", "вересня", "жовтня", "листопада", "грудня"]

S = 2
BG1, BG2 = (10, 12, 30), (22, 16, 48)
TEXT = (248, 248, 255)
MUTED = (150, 154, 190)
FAINT = (90, 94, 130)
COL = {"on": (0, 230, 118), "off": (255, 45, 85), "maybe": (255, 196, 0)}
LABEL = {"on": "є світло", "off": "немає світла", "maybe": "можливо"}


def _font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, int(size * S))
    return ImageFont.load_default(int(size * S))


def _slots(iv):
    s = ["on"] * 48
    for a, b, k in iv or []:
        for i in range(a // 30, b // 30):
            s[i] = k
    return s


def _t(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _runs(slots):
    res, i = [], 0
    while i < 48:
        j = i
        while j < 48 and slots[j] == slots[i]:
            j += 1
        res.append((i * 30, j * 30, slots[i]))
        i = j
    return res


def _status(slots, m):
    i = m // 30
    cur = slots[i]
    j = i + 1
    while j < 48 and slots[j] == cur:
        j += 1
    nxt = None if j == 48 else _t(j * 30)
    if cur == "on":
        return cur, "Світло є", (f"вимкнуть о {nxt}" if nxt else "до кінця доби")
    if cur == "off":
        return cur, "Світла немає", (f"увімкнуть о {nxt}" if nxt else "до кінця доби")
    return cur, "Можливе відключення", (f"до {nxt}" if nxt else "")


def _pill(d, x, y, text, font, bg, fg, right=False):
    tw = d.textlength(text, font=font)
    w = tw + 22 * S
    if right:
        x -= w
    d.rounded_rectangle((x, y, x + w, y + 24 * S), radius=12 * S, fill=bg)
    d.text((x + 11 * S, y + 4 * S), text, font=font, fill=fg)
    return w


def render(date_iso, groups, order, head=None, updated=None):
    W, pad = 640 * S, 30 * S
    top, row_h = 92 * S, 122 * S
    H = max(360 * S, top + row_h * len(order) + 30 * S)

    img = Image.composite(Image.new("RGB", (W, H), BG2), Image.new("RGB", (W, H), BG1),
                          Image.linear_gradient("L").rotate(90).resize((W, H)))
    glow = Image.new("RGB", (W, H))
    gd = ImageDraw.Draw(glow)
    bars = Image.new("RGB", (W, H))
    bd = ImageDraw.Draw(bars)
    bmask = Image.new("L", (W, H), 0)
    bmd = ImageDraw.Draw(bmask)
    rounds, markers = [], []
    d = ImageDraw.Draw(img)

    dt = datetime.fromisoformat(date_iso)
    now = datetime.now(TZ)
    is_today = now.date().isoformat() == date_iso
    m_now = now.hour * 60 + now.minute

    when = "Сьогодні" if is_today else "Завтра" if (dt.date() - now.date()).days == 1 else DAYS[dt.weekday()]
    d.text((pad, 24 * S), when, font=_font(26, True), fill=TEXT)
    d.text((pad, 58 * S), f"{DAYS[dt.weekday()].lower()}, {dt.day} {MONTHS[dt.month - 1]}", font=_font(12), fill=MUTED)
    x = W - pad
    ft = _font(11, True)
    if is_today:
        f = _font(26, True)
        t = f"{now:%H:%M}"
        d.text((W - pad - d.textlength(t, font=f), 24 * S), t, font=f, fill=TEXT)
    if head:
        bg = (255, 196, 0) if "змін" in head else (0, 200, 110)
        _pill(d, W - pad, 58 * S if is_today else 30 * S, head, ft, bg, (20, 16, 10), right=True)

    bx1, bx2 = pad, W - pad
    span = bx2 - bx1
    y = top
    for grp in order:
        iv = groups.get(grp)
        slots = _slots(iv)

        # заголовок рядка
        fg = _font(28, True)
        d.text((pad, y), grp, font=fg, fill=TEXT)
        gx = pad + d.textlength(grp, font=fg) + 16 * S
        if iv is None:
            d.text((gx, y + 10 * S), "немає даних", font=_font(14, True), fill=MUTED)
        elif is_today:
            k, big, small = _status(slots, m_now)
            w = _pill(d, gx, y + 6 * S, big, _font(13, True), COL[k], (12, 12, 20))
            d.text((gx + w + 10 * S, y + 10 * S), small, font=_font(13, True), fill=TEXT)
        off = sum(b - a for a, b, k in (iv or []) if k == "off") / 60
        t = (f"−{off:g} год" if off else "без відключень").replace(".", ",")
        fs = _font(14, True)
        d.text((W - pad - d.textlength(t, font=fs), y + 10 * S), t, font=fs, fill=COL["off"] if off else COL["on"])

        # смуга по годинах (малюємо в окремий шар, щоб світіння було під нею)
        ty1, ty2 = y + 44 * S, y + 72 * S
        cw = span / 48
        rm = Image.new("L", (W, H), 0)
        ImageDraw.Draw(rm).rounded_rectangle((bx1, ty1, bx2, ty2), radius=8 * S, fill=255)
        for i, k in enumerate(slots):
            x1 = bx1 + i * cw + (1.5 * S if i % 2 == 0 else 0)
            x2 = bx1 + (i + 1) * cw - (1.5 * S if i % 2 == 1 else 0)
            c = COL[k]
            past = is_today and (i + 1) * 30 <= m_now
            if past:
                c = tuple(int(v * 0.32) for v in c)
            bd.rectangle((x1, ty1, x2, ty2), fill=c)
            bmd.rectangle((x1, ty1, x2, ty2), fill=255)
            if not past:
                gd.rectangle((x1, ty1, x2, ty2), fill=tuple(int(v * 0.45) for v in c))
        rounds.append(rm)
        if is_today:
            markers.append((bx1 + span * m_now / 1440, ty1, ty2))

        fh = _font(10, True)
        for h in range(0, 25, 3):
            t = f"{h:02d}"
            tw = d.textlength(t, font=fh)
            xx = bx1 + span * h / 24
            d.text((xx if h == 0 else xx - tw if h == 24 else xx - tw / 2, ty2 + 7 * S), t, font=fh, fill=FAINT)

        # інтервали без світла
        fi = _font(13, True)
        tx = pad
        for a, b, k in iv or []:
            t = f"{_t(a)}–{_t(b)}"
            d.ellipse((tx, ty2 + 28 * S, tx + 9 * S, ty2 + 37 * S), fill=COL[k])
            d.text((tx + 14 * S, ty2 + 25 * S), t, font=fi, fill=TEXT)
            tx += d.textlength(t, font=fi) + 30 * S
        y += row_h

    img = ImageChops.add(img, glow.filter(ImageFilter.GaussianBlur(9 * S)))
    allr = Image.new("L", (W, H), 0)
    for rm in rounds:
        allr = ImageChops.lighter(allr, rm)
    img.paste(bars, (0, 0), ImageChops.multiply(bmask, allr))
    d = ImageDraw.Draw(img)
    for nx, ty1, ty2 in markers:
        d.rounded_rectangle((nx - 2 * S, ty1 - 7 * S, nx + 2 * S, ty2 + 7 * S), radius=2 * S, fill=TEXT)

    fl = _font(10, True)
    lx, ly = pad, H - 22 * S
    for k in ("on", "off", "maybe"):
        d.rounded_rectangle((lx, ly, lx + 14 * S, ly + 11 * S), radius=3 * S, fill=COL[k])
        d.text((lx + 19 * S, ly - 1 * S), LABEL[k], font=fl, fill=MUTED)
        lx += d.textlength(LABEL[k], font=fl) + 42 * S
    if updated:
        u = f"оновлено {updated}"
        d.text((W - pad - d.textlength(u, font=fl), ly - 1 * S), u, font=fl, fill=FAINT)

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
