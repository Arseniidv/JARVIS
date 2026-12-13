"""Веб: поиск (ddgr/Bing/Wikipedia), курсы ЦБ, погода, raw API."""
from __future__ import annotations

import base64
import json
import re
import urllib.parse
import urllib.request
from tgbot.config import DDGR
from tgbot.util import run, trunc

QUESTION_RE = re.compile(
    r"сколько|цен[аыу]|стоимост|купить|билет|погод|курс|новост|где |когда|"
    r"почему|как |кто |какой|какая|какое|можно ли|работает ли|price|cost|buy|"
    r"near me|рядом", re.I)


def cmd_raw(args):
    """Сырой запрос: GET к DuckDuckGo Instant Answer API."""
    if not args:
        return "Использование: /raw <запрос>"
    query = " ".join(args)
    url = ("https://api.duckduckgo.com/?q=" + urllib.parse.quote(query)
           + "&format=json&no_html=1&skip_disambig=1")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "tg-bot/1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=15).read())
    except Exception as e:
        return f"🌐 raw: {e}"
    lines = []
    if data.get("AbstractText"):
        lines.append(data["AbstractText"])
        if data.get("AbstractURL"):
            lines.append(data["AbstractURL"])
    for t in data.get("RelatedTopics", [])[:5]:
        if isinstance(t, dict) and t.get("Text"):
            lines.append(f"• {t['Text']}\n  {t.get('FirstURL','')}")
    return trunc("🌐 " + ("\n".join(lines) if lines else "пусто (Instant Answer API не знает ответ)"))


def ddgr_search(query, n=5):
    """Поиск по всему интернету через ddgr (DuckDuckGo), JSON-вывод."""
    cmd = [DDGR, "--json", "-n", str(n), "--colorize", "never"]
    if re.search(r"[а-яА-ЯёЁ]", query):
        cmd += ["-r", "ru-ru"]
    cmd.append(query)
    try:
        r = run(cmd, timeout=30)
        data = json.loads(r.stdout)
        lines = []
        for item in data[:n]:
            lines.append(f"• {item.get('title','')}\n  {item.get('url','')}\n  {(item.get('abstract') or '')[:200]}")
        return "\n\n".join(lines)
    except Exception as e:
        print(f"ddgr: {e}", flush=True)
        return ""


def wiki_search(query):
    try:
        url = ("https://ru.wikipedia.org/w/api.php?action=opensearch&limit=5"
               "&namespace=0&format=json&search=" + urllib.parse.quote(query))
        req = urllib.request.Request(url, headers={"User-Agent": "tg-bot/1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=10).read())
        lines = []
        for title, desc, link in zip(data[1], data[2], data[3]):
            lines.append(f"• {title}\n  {link}\n  {desc[:200]}")
        return "\n\n".join(lines)
    except Exception:
        return ""


def decode_bing(u):
    # /ck/a?...&u=a1<base64url> — достаём настоящий URL
    m = re.search(r"[?&]u=([^&]+)", u)
    if m:
        s = urllib.parse.unquote(m.group(1))
        if s.startswith("a1"):
            s = s[2:]
        s += "=" * (-len(s) % 4)
        try:
            return base64.urlsafe_b64decode(s).decode("utf-8", "replace")
        except Exception:
            pass
    return u


def cmd_search(args):
    if not args:
        return "Использование: /search <запрос>"
    query = " ".join(args)

    ddg = ddgr_search(query)
    if ddg:
        return trunc("🔍 Результаты:\n\n" + ddg)

    url = "https://www.bing.com/search?q=" + urllib.parse.quote(query) + "&setlang=en"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"})
    try:
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    except Exception as e:
        return f"🔍 Поиск недоступен: {e}"

    if re.search(r"[а-яА-ЯёЁ]", query) and not QUESTION_RE.search(query):
        wiki = wiki_search(query)
        if wiki:
            return trunc("🔍 Результаты (Wikipedia):\n\n" + wiki)

    results = []
    for block in re.split(r'<li class="b_algo"', html)[1:6]:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        href = decode_bing(m.group(1).replace("&amp;", "&"))
        title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        pm = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        snip = re.sub(r"<[^>]+>", "", pm.group(1)).strip() if pm else ""
        results.append(f"• {title}\n  {href}\n  {snip[:200]}")
    if not results:
        if not QUESTION_RE.search(query):
            wiki = wiki_search(query)
            if wiki:
                return trunc("🔍 Результаты (Wikipedia):\n\n" + wiki)
        return f"🔍 «{query}» — ничего не найдено"
    return trunc("🔍 Результаты:\n\n" + "\n\n".join(results))


def cmd_currency(args):
    """Курсы ЦБ РФ через cbr-xml-daily.ru."""
    wanted = {"usd": "USD", "доллар": "USD", "eur": "EUR", "евро": "EUR",
              "cny": "CNY", "юан": "CNY", "gbp": "GBP", "фунт": "GBP",
              "kzt": "KZT", "тенге": "KZT", "chf": "CHF", "франк": "CHF"}
    codes = []
    low = " ".join(args).lower()
    for k, code in wanted.items():
        if k in low and code not in codes:
            codes.append(code)
    if not codes:
        codes = ["USD", "EUR", "CNY"]
    try:
        req = urllib.request.Request("https://www.cbr-xml-daily.ru/daily_json.js",
                                     headers={"User-Agent": "tg-bot/1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=10).read())
        date = data.get("Date", "")[:10]
        lines = [f"💱 Курсы ЦБ РФ на {date}:"]
        for code in codes:
            v = data["Valute"].get(code)
            if v:
                lines.append(f"• {v['Name']}: {v['Value']:.2f} ₽ (за {v['Nominal']} {code})")
        return "\n".join(lines)
    except Exception as e:
        return f"💱 Курсы недоступны: {e}"


def _geo_ip():
    """Город и координаты по IP (ipwho.is, без ключа)."""
    try:
        req = urllib.request.Request("https://ipwho.is/",
                                     headers={"User-Agent": "tg-bot/1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=8).read())
        if data.get("success") and data.get("latitude") is not None:
            return (data.get("city") or "", data["latitude"], data["longitude"])
    except Exception:
        pass
    return None


def cmd_weather():
    try:
        geo = _geo_ip()
        if geo:
            city, lat, lon = geo
            from urllib.parse import quote
            fmt = quote("%t+(%f),+%C,+wind+%w,+humidity+%h", safe="%+,()")
            url = f"https://wttr.in/{lat},{lon}?format={fmt}&lang=ru"
        else:
            city = None
            url = "https://wttr.in/?format=%l:+%t,+%C,+%w&lang=ru"
        req = urllib.request.Request(url, headers={"User-Agent": "curl"})
        out = urllib.request.urlopen(req, timeout=10).read().decode().strip()
        return f"🌤 {city}: {out}" if city else f"🌤 {out}"
    except Exception as e:
        return f"🌤 Погода недоступна: {e}"


def fetch_url(url, limit=12000):
    """Скачивает страницу и возвращает очищенный текст (без тегов)."""
    import html as _html
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/126.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml"})
        raw = urllib.request.urlopen(req, timeout=20).read()
        # грубаяguess кодировки
        for enc in ("utf-8", "cp1251", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", "ignore")
        text = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", text)
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = _html.unescape(text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        return trunc(text, limit)
    except Exception as e:
        print(f"fetch_url: {e}", flush=True)
        return None
