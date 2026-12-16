#!/usr/bin/env python3
"""
Svitlo bot: шлёт в Telegram изменения графика отключений Прикарпаттяобленерго.

Источник данных: открытый JSON, который парсит svitlo.oe.if.ua
https://github.com/yaroslav2901/OE_OUTAGE_DATA

Без зависимостей, только стандартная библиотека Python 3.9+.

Запуск:
  export BOT_TOKEN=123:abc
  export CHAT_ID=123456789
  python3 svitlo_bot.py            # бесконечный цикл (VPS / малинка)
  python3 svitlo_bot.py --once     # одна проверка и выход (cron / GitHub Actions)

Команды боту в личке (только в режиме цикла): /graf — текущий график.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# ---------- настройки ----------
GROUPS = os.getenv("GROUPS", "2.2,4.2").split(",")
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
CHECK_EVERY = int(os.getenv("CHECK_EVERY", "120"))        # секунд между проверками
REMIND_BEFORE = int(os.getenv("REMIND_BEFORE", "20"))     # минут до отключения, 0 = выкл
STATE_FILE = os.getenv("STATE_FILE", "svitlo_state.json")
DATA_URL = os.getenv(
    "DATA_URL",
    "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/Prykarpattiaoblenerho.json",
)
TZ = ZoneInfo("Europe/Kyiv")
DAYS_UA = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]


# ---------- сеть ----------
def http_get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "svitlo-bot", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def tg(method, **params):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(url, data=data, timeout=40) as r:
        return json.loads(r.read().decode())


def send_photo(png, caption):
    boundary = "svitlo" + os.urandom(8).hex()
    parts = []
    for k, v in (("chat_id", str(CHAT_ID)), ("caption", caption), ("parse_mode", "HTML")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="graf.png"\r\n'
                 f'Content-Type: image/png\r\n\r\n'.encode() + png + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto", data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def send_day(head_img, head_txt, date_iso, groups):
    """Картинка + текст в подписи; если Pillow нет или упало — просто текст."""
    caption = head_txt + "\n" + "\n".join(
        f"<b>{g}</b>: " + (", ".join(f"{fmt_t(a)}–{fmt_t(b)}" for a, b, k in groups.get(g) or []) or "без відключень")
        for g in (x.strip() for x in GROUPS))
    try:
        import svitlo_img
        png = svitlo_img.render(date_iso, groups, [g.strip() for g in GROUPS], head=head_img,
                                updated=datetime.now(TZ).strftime("%H:%M"))
        send_photo(png, caption)
    except Exception as e:
        print("photo failed, fallback to text:", e, flush=True)
        send(caption)


def send(text):
    try:
        tg("sendMessage", chat_id=CHAT_ID, text=text, parse_mode="HTML", disable_web_page_preview="true")
    except Exception as e:
        print("send error:", e, flush=True)


# ---------- разбор графика ----------
def half_hours(hours: dict):
    """24 часовых слота -> 48 получасовых: True = света нет, None = возможно."""
    out = []
    for h in range(1, 25):
        v = hours.get(str(h), "yes")
        if v == "no":
            out += [True, True]
        elif v == "first":
            out += [True, False]
        elif v == "second":
            out += [False, True]
        elif v == "maybe":
            out += [None, None]
        else:
            out += [False, False]
    return out


def intervals(hh):
    """[(start_min, end_min, kind)] где kind 'off' или 'maybe'."""
    res, i = [], 0
    while i < 48:
        v = hh[i]
        if v is False:
            i += 1
            continue
        j = i
        while j < 48 and hh[j] is v:
            j += 1
        res.append((i * 30, j * 30, "off" if v else "maybe"))
        i = j
    return res


def fmt_t(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def parse(data):
    """-> {date_iso: {group: [intervals]}}"""
    days = {}
    for ts, groups in data.get("fact", {}).get("data", {}).items():
        d = datetime.fromtimestamp(int(ts), TZ).date().isoformat()
        days[d] = {}
        for g in GROUPS:
            key = f"GPV{g.strip()}"
            if key in groups:
                days[d][g.strip()] = intervals(half_hours(groups[key]))
    return days


def render_day(date_iso, groups):
    d = datetime.fromisoformat(date_iso)
    lines = [f"📅 <b>{DAYS_UA[d.weekday()]} {d:%d.%m}</b>"]
    for g in GROUPS:
        g = g.strip()
        iv = groups.get(g)
        if iv is None:
            lines.append(f"<b>{g}</b>: немає даних")
            continue
        if not iv:
            lines.append(f"<b>{g}</b>: 💡 без відключень")
            continue
        off_total = sum(e - s for s, e, k in iv if k == "off")
        parts = [f"{'🔴' if k == 'off' else '🟡'} {fmt_t(s)}–{fmt_t(e)}" for s, e, k in iv]
        lines.append(f"<b>{g}</b> (без світла {off_total / 60:g} год):\n" + "\n".join(parts))
    return "\n".join(lines)


# ---------- состояние ----------
def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"days": {}, "reminded": [], "tg_offset": 0}


def save_state(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


# ---------- логика ----------
def check(st):
    data = http_get_json(DATA_URL)
    new_days = parse(data)
    today = datetime.now(TZ).date().isoformat()
    old_days = st.get("days", {})
    first_run = not old_days

    for d in sorted(new_days):
        if d < today:
            continue
        new = json.dumps(new_days[d], sort_keys=True)
        old = json.dumps(old_days.get(d), sort_keys=True) if d in old_days else None
        if old == new:
            continue
        if first_run:
            head, tag = "🤖 Бот запущено. Поточний графік:", None
        elif old is None:
            head, tag = "🆕 <b>Опубліковано графік</b>", "Новий графік"
        else:
            head, tag = "⚠️ <b>Графік змінився</b>", "Графік змінився"
        send_day(tag, head, d, new_days[d])

    st["days"] = {d: v for d, v in new_days.items() if d >= today}
    st["reminded"] = [r for r in st.get("reminded", []) if r[:10] >= today]


def remind(st):
    if REMIND_BEFORE <= 0:
        return
    now = datetime.now(TZ)
    for d, groups in st.get("days", {}).items():
        base = datetime.fromisoformat(d).replace(tzinfo=TZ)
        for g, iv in groups.items():
            for s, e, k in iv:
                if k != "off":
                    continue
                start = base + timedelta(minutes=s)
                key = f"{d}|{g}|{s}"
                left = (start - now).total_seconds() / 60
                if 0 < left <= REMIND_BEFORE and key not in st["reminded"]:
                    st["reminded"].append(key)
                    send(f"⏰ <b>{g}</b>: відключення через {int(left)} хв ({fmt_t(s)}–{fmt_t(e)})")


def handle_commands(st):
    try:
        upd = tg("getUpdates", offset=st.get("tg_offset", 0), timeout=0)
    except Exception as e:
        print("getUpdates error:", e, flush=True)
        return
    for u in upd.get("result", []):
        st["tg_offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != str(CHAT_ID):
            continue  # бот только для тебя
        if (msg.get("text") or "").startswith("/graf"):
            days = st.get("days", {})
            if not days:
                send("Поки немає даних")
            for d in sorted(days):
                send_day(None, "📋 Поточний графік", d, days[d])


def main():
    once = "--once" in sys.argv
    st = load_state()
    while True:
        try:
            check(st)
        except Exception as e:
            print(datetime.now(TZ), "check error:", e, flush=True)
        remind(st)
        if not once:
            handle_commands(st)
        save_state(st)
        if once:
            break
        time.sleep(CHECK_EVERY)


if __name__ == "__main__":
    main()
